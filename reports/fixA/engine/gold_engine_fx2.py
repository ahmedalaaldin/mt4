"""Independent tick-level backtester for the live gold EA: PortfolioBuilder v3.5x (S2 swing breakout, S3 Donchian scalper)
+ Red Eagle v2 slot with VPS_BP_RE management. Ported line by line from src/gold_v352 (MQL4). IC real ticks, server time.

Execution model (from the live IC demo fills, Nov 8-14: every live entry/exit filled exactly at its order level):
  - pending stop orders fill at their level when the trigger side crosses it (buy stop: Ask >= level; sell stop: Bid <= level)
  - SL / TP fill at their level (buy: Bid <= SL / Bid >= TP; sell: Ask >= SL / Ask <= TP), processed by the server on every tick
  - market orders (RE, rollover/max-hold closes) fill at the current Bid/Ask
  - the EA sees a tick only when it is not busy: every trade operation (send/modify/delete/close) blocks it for LAT_MS
"""
import numpy as np
from numba import njit

POINT = 0.01
CONTRACT = 100.0
LEVER = 500.0
COMM_PER_LOT = 7.0          # round trip, booked at open
LOT_MIN, LOT_MAX, LOT_STEP = 0.01, 100.0, 0.01

# inputs (pre03.set)
S2_RISK, S3_RISK = 3.0, 5.0
S2_DIST, S2_TP, S2_SL, S2_TSL, S2_TRIG, S2_N, S2_EXPH = 200, 300, 100, 85, 40, 12, 24
S3_DC, S3_TP, S3_SL, S3_TSL, S3_TRIG = 60, 300, 500, 15, 80
MAXLOTS = 25.0
RE_MAXSPREAD_PX = 5 * 10 * POINT     # 5 pips
RE_RISK, RE_SL_PIPS, RE_TP_PIPS, RE_WITHIN = 1.0, 52.0, 40.0, 12
RE_OB, RE_OS, RE_MACD_MIN_PCT, RE_MACD_MAXBARS = 80.0, 20.0, 15.0, 50
BP_TRIG, BP_DIST = 200, 411
BP_LOCKMIN, BP_MAXHOLD_MIN = 0.1264, 1200
BP_ROLL_MIN, BP_FLAT_BEFORE = 23 * 60 + 55, 10
SWAP_LONG_PTS, SWAP_SHORT_PTS = -52.657, 35.946   # per lot per night, points ($1 per point per lot); x3 Wednesday

# order record columns
(F_ACT, F_TYPE, F_MAG, F_LOTS, F_OPEN, F_SL, F_TP, F_OT, F_EXP, F_CT, F_CP, F_PROF, F_COMM, F_SWAP, F_REASON, F_PLACED, F_NSL, F_NSLT) = range(18)
NF = 18
OP_BUY, OP_SELL, OP_BUYSTOP, OP_SELLSTOP = 0, 1, 4, 5
M_S2, M_S3, M_RE = 0, 1, 2
R_SL, R_TP, R_EXP, R_DEL, R_ROLL, R_HOLD, R_END = 1, 2, 3, 4, 5, 6, 7


def build_bars(t_ms, bid, tf_s=300):
    """M5 bid bars keyed by server-time bucket; returns bar open time (s), first tick index, o/h/l/c."""
    b = (t_ms // 1000) // tf_s
    starts = np.flatnonzero(np.r_[True, b[1:] != b[:-1]])
    ends = np.r_[starts[1:], len(b)]
    o = bid[starts]
    h = np.maximum.reduceat(bid, starts)
    l = np.minimum.reduceat(bid, starts)
    c = bid[ends - 1]
    return (b[starts] * tf_s).astype(np.int64), starts.astype(np.int64), o, h, l, c


def ema(x, n):
    a = 2.0 / (n + 1); out = np.empty_like(x); out[0] = x[0]
    for i in range(1, len(x)): out[i] = a * x[i] + (1 - a) * out[i - 1]
    return out


def sma(x, n):
    out = np.full_like(x, np.nan); cs = np.cumsum(np.r_[0.0, x])
    out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


def rsi_mt4(c, n):
    out = np.full_like(c, np.nan); d = np.diff(c); up = np.where(d > 0, d, 0.0); dn = np.where(d < 0, -d, 0.0)
    if len(c) <= n: return out
    au, ad = up[:n].mean(), dn[:n].mean()
    out[n] = 100.0 if ad == 0 else 100 - 100 / (1 + au / ad)
    for i in range(n + 1, len(c)):
        au = (au * (n - 1) + up[i - 1]) / n; ad = (ad * (n - 1) + dn[i - 1]) / n
        out[i] = 100.0 if ad == 0 else 100 - 100 / (1 + au / ad)
    return out


def stoch_mt4(h, l, c, k, d, slow):
    n = len(c); hh = np.full(n, np.nan); ll = np.full(n, np.nan)
    for i in range(k - 1, n): hh[i] = h[i - k + 1:i + 1].max(); ll[i] = l[i - k + 1:i + 1].min()
    num = c - ll; den = hh - ll
    sn = sma(np.nan_to_num(num), slow); sd = sma(np.nan_to_num(den), slow)
    main = np.where(sd > 0, 100 * sn / np.where(sd > 0, sd, 1), 100.0)
    main[:k - 1 + slow - 1] = np.nan
    sig = sma(np.nan_to_num(main, nan=50.0), d)
    return main, sig


def re_indicators(o, h, l, c):
    sm, ss = stoch_mt4(h, l, c, 5, 3, 3)
    r = rsi_mt4(c, 14)
    mm = ema(c, 12) - ema(c, 26)
    ms = sma(mm, 9)
    am = np.abs(mm)
    # max |main| over shifts 2..49 relative to bar0=k  ->  bars k-49..k-2 ; plus shift1 itself (cur)
    mx = np.full_like(c, np.nan)
    for k in range(51, len(c)):
        mx[k] = max(am[k - 1], am[k - 49:k - 1].max())
    return sm, ss, r, mm, ms, mx


@njit(cache=True)
def norm_lots(x):
    x = np.floor(x / LOT_STEP + 1e-9) * LOT_STEP
    x = min(x, LOT_MAX); x = min(x, MAXLOTS)
    return np.round(x, 2)


@njit(cache=True)
def run(t_ms, bid, ask, bar_t, bar_first, bh, bl, re_sm, re_ss, re_r, re_mm, re_ms, re_mx,
        start_ms, end_ms, balance0, lat_ms, gap_ms, srv_gap_ms, warm, re_from_ms, init_ord, reload_ms, offline_from, offline_to, ext_ms, ext_amt, ord_out, eq_out, slip, fixa, lkf):
    n = len(t_ms); nb = len(bar_t)
    nord = 0
    balance = balance0
    used_margin = 0.0
    ea_free = 0
    bar_k = -1
    s2buy = -1; s2sell = -1
    s2bars = -1; s3bars = -1
    re_bartime = -1
    re_ls_dir = -1; re_lr_dir = -1; re_lm_dir = -1; re_le_dir = -1
    re_ls_t = 0; re_lr_t = 0; re_lm_t = 0; re_le_t = 0
    reload_i = 0; ext_i = 0
    last_day = -1
    neq = 0
    hi0 = 0.0; lo0 = 0.0
    last_ea = -10**15; last_srv = -10**15
    for j in range(init_ord.shape[0]):
        for c in range(init_ord.shape[1]): ord_out[nord, c] = init_ord[j, c]
        if ord_out[nord, F_MAG] == M_S2:
            if ord_out[nord, F_TYPE] == OP_BUYSTOP: s2buy = nord
            if ord_out[nord, F_TYPE] == OP_SELLSTOP: s2sell = nord
        nord += 1
    for i in range(n):
        tm = t_ms[i]
        if tm < start_ms:
            # keep bar index in sync
            while bar_k + 1 < nb and bar_first[bar_k + 1] <= i: bar_k += 1
            continue
        if tm >= end_ms: break
        B = bid[i]; A = ask[i]; ts = tm // 1000
        while bar_k + 1 < nb and bar_first[bar_k + 1] <= i:
            bar_k += 1; hi0 = B; lo0 = B
        if B > hi0: hi0 = B
        if B < lo0: lo0 = B
        # external (other EA) realized P&L into the shared balance
        while ext_i < len(ext_ms) and ext_ms[ext_i] <= tm:
            balance += ext_amt[ext_i]; ext_i += 1
        # swap at day rollover (00:00 server) for open positions
        day = ts // 86400
        if last_day >= 0 and day != last_day:
            dow = (day + 4) % 7          # 0=Sun
            mult = 3.0 if dow == 4 else 1.0   # charged at Wed->Thu rollover = triple (Wednesday)
            for j in range(nord):
                if ord_out[j, F_ACT] == 1.0 and ord_out[j, F_TYPE] <= 1:
                    sw = (SWAP_LONG_PTS if ord_out[j, F_TYPE] == 0 else SWAP_SHORT_PTS) * ord_out[j, F_LOTS] * mult
                    ord_out[j, F_SWAP] += sw
        last_day = day
        # ---------------- server side: pending triggers, expirations, SL/TP (on the MT4 server feed: >= srv_gap_ms apart)
        srv = tm - last_srv >= srv_gap_ms
        if srv: last_srv = tm
        for j in range(nord):
            if not srv: break
            if ord_out[j, F_ACT] != 1.0: continue
            if ord_out[j, F_PLACED] > tm: continue
            ty = ord_out[j, F_TYPE]
            if ty == OP_BUYSTOP or ty == OP_SELLSTOP:
                if ord_out[j, F_EXP] > 0 and ts >= ord_out[j, F_EXP]:
                    ord_out[j, F_ACT] = 0.0; ord_out[j, F_CT] = tm; ord_out[j, F_REASON] = R_EXP; continue
                if (ty == OP_BUYSTOP and A >= ord_out[j, F_OPEN]) or (ty == OP_SELLSTOP and B <= ord_out[j, F_OPEN]):
                    ord_out[j, F_OPEN] = np.round(ord_out[j, F_OPEN] + (slip[j] if ty == OP_BUYSTOP else -slip[j]), 2)
                    ord_out[j, F_TYPE] = OP_BUY if ty == OP_BUYSTOP else OP_SELL
                    ord_out[j, F_OT] = tm
                    ord_out[j, F_COMM] = -COMM_PER_LOT * ord_out[j, F_LOTS]
                    balance += ord_out[j, F_COMM]
                    used_margin += ord_out[j, F_OPEN] * CONTRACT / LEVER * ord_out[j, F_LOTS]
                    ty = ord_out[j, F_TYPE]
                else:
                    continue
            if ord_out[j, F_NSLT] > 0 and tm >= ord_out[j, F_NSLT]:
                ord_out[j, F_SL] = ord_out[j, F_NSL]; ord_out[j, F_NSLT] = 0.0
                if (ty == OP_BUY and ord_out[j, F_SL] < ord_out[j, F_OPEN]) or (ty == OP_SELL and ord_out[j, F_SL] > ord_out[j, F_OPEN]): lkf[j] = 1.0
            # open position: SL / TP at level
            sl = ord_out[j, F_SL]; tp = ord_out[j, F_TP]; cp = -1.0; rs = 0
            if ty == OP_BUY:
                if sl > 0 and B <= sl: cp = sl; rs = R_SL
                elif tp > 0 and B >= tp: cp = tp; rs = R_TP
            else:
                if sl > 0 and A >= sl: cp = sl; rs = R_SL
                elif tp > 0 and A <= tp: cp = tp; rs = R_TP
            if rs > 0:
                lots = ord_out[j, F_LOTS]
                pr = (cp - ord_out[j, F_OPEN]) * CONTRACT * lots if ty == OP_BUY else (ord_out[j, F_OPEN] - cp) * CONTRACT * lots
                pr = np.round(pr, 2)
                ord_out[j, F_ACT] = 0.0; ord_out[j, F_CT] = tm; ord_out[j, F_CP] = cp; ord_out[j, F_PROF] = pr; ord_out[j, F_REASON] = rs
                balance += pr + ord_out[j, F_SWAP]
                used_margin -= ord_out[j, F_OPEN] * CONTRACT / LEVER * lots
        # equity
        fl = 0.0
        for j in range(nord):
            if ord_out[j, F_ACT] == 1.0 and ord_out[j, F_TYPE] <= 1:
                lots = ord_out[j, F_LOTS]
                fl += ((B - ord_out[j, F_OPEN]) if ord_out[j, F_TYPE] == 0 else (ord_out[j, F_OPEN] - A)) * CONTRACT * lots + ord_out[j, F_SWAP]
        equity = balance + fl
        if neq < eq_out.shape[0] and (neq == 0 or tm - eq_out[neq - 1, 0] >= 60000):
            eq_out[neq, 0] = tm; eq_out[neq, 1] = balance; eq_out[neq, 2] = equity; neq += 1
        # ---------------- EA side
        if offline_from > 0 and tm >= offline_from and tm < offline_to: continue
        if reload_i < len(reload_ms) and tm >= reload_ms[reload_i]:
            reload_i += 1
            # OnInit: bar counters = current bars; S2 re-attach; RE state reset
            s2bars = bar_k; s3bars = bar_k
            s2buy = -1; s2sell = -1
            for j in range(nord):
                if ord_out[j, F_ACT] == 1.0 and ord_out[j, F_MAG] == M_S2:
                    if ord_out[j, F_TYPE] == OP_BUY or ord_out[j, F_TYPE] == OP_BUYSTOP: s2buy = j
                    if ord_out[j, F_TYPE] == OP_SELL or ord_out[j, F_TYPE] == OP_SELLSTOP: s2sell = j
            re_bartime = -1; re_ls_dir = -1; re_lr_dir = -1; re_lm_dir = -1; re_le_dir = -1
            re_ls_t = 0; re_lr_t = 0; re_lm_t = 0; re_le_t = 0
        if s2bars < 0:
            s2bars = bar_k - warm; s3bars = bar_k - warm
        if tm < ea_free: continue
        if tm - last_ea < gap_ms: continue
        last_ea = tm
        nops = 0
        spread = A - B
        free_margin = equity - used_margin
        mmd = max(spread, 0.0) + POINT       # MarketMinDist (stops/freeze 0)
        # ======== RE_OnTick (BP_Manage first)
        min_to_roll = (BP_ROLL_MIN - ((ts % 86400) // 60) + 1440) % 1440
        flat = min_to_roll <= BP_FLAT_BEFORE
        for j in range(nord):
            if ord_out[j, F_ACT] != 1.0 or ord_out[j, F_MAG] != M_RE or ord_out[j, F_TYPE] > 1: continue
            buy = ord_out[j, F_TYPE] == 0
            px = B if buy else A
            if (tm - ord_out[j, F_OT]) >= BP_MAXHOLD_MIN * 60000 or flat:
                lots = ord_out[j, F_LOTS]
                pr = np.round(((px - ord_out[j, F_OPEN]) if buy else (ord_out[j, F_OPEN] - px)) * CONTRACT * lots, 2)
                ord_out[j, F_ACT] = 0.0; ord_out[j, F_CT] = tm; ord_out[j, F_CP] = px; ord_out[j, F_PROF] = pr
                ord_out[j, F_REASON] = R_ROLL if flat else R_HOLD
                balance += pr + ord_out[j, F_SWAP]; used_margin -= ord_out[j, F_OPEN] * CONTRACT / LEVER * lots
                nops += 1; continue
            op = ord_out[j, F_OPEN]; sl = ord_out[j, F_SL]
            fav = (px - op) if buy else (op - px)
            if fav > BP_TRIG * POINT:
                d = max(BP_DIST * POINT, max(POINT, spread + POINT))
                nsl = px - d if buy else px + d
                # cost lock
                if fav < 2.0 * spread: nsl = min(nsl, op) if buy else max(nsl, op)
                fld = max(BP_LOCKMIN, spread + BP_LOCKMIN); flp = op + fld if buy else op - fld
                inp = nsl > op if buy else nsl < op
                below = nsl < flp if buy else nsl > flp
                if inp and below:
                    nsl = flp if ((px - flp) if buy else (flp - px)) >= max(POINT, spread) else op
                nsl = np.round(nsl, 2)
                better = nsl > sl + POINT / 2 if buy else (sl == 0 or nsl < sl - POINT / 2)
                room = (px - nsl >= POINT) if buy else (nsl - px >= POINT)
                lots = ord_out[j, F_LOTS]
                mv = (nsl - op) if buy else (op - nsl)
                net = mv * lots * CONTRACT + ord_out[j, F_SWAP] + ord_out[j, F_COMM]
                ok = net >= 1 * POINT * lots * CONTRACT
                if better and room and ok:
                    ord_out[j, F_NSL] = nsl; ord_out[j, F_NSLT] = tm + lat_ms + 1; nops += 1
        re_allow = not (spread > RE_MAXSPREAD_PX)
        if re_bartime < bar_t[bar_k]:
            k = bar_k
            if k >= 52:
                t0 = bar_t[k]; s1 = k - 1; s2_ = k - 2
                sMc = re_sm[s1]; sSc = re_ss[s1]; sMp = re_sm[s2_]; sSp = re_ss[s2_]
                rP = re_r[s2_]; rC = re_r[s1]
                mMp = re_mm[s2_]; mMc = re_mm[s1]; mSp = re_ms[s2_]; mSc = re_ms[s1]
                mMax = re_mx[k]
                if sMc >= RE_OB and sSc >= RE_OB:
                    if sMp < RE_OB or sSp < RE_OB: re_ls_dir = 1; re_ls_t = t0
                elif sMc <= RE_OS and sSc <= RE_OS:
                    if sMp > RE_OS or sSp > RE_OS: re_ls_dir = 0; re_ls_t = t0
                if rP >= 50 and rC <= 50: re_lr_dir = 1; re_lr_t = t0
                elif rP <= 50 and rC >= 50: re_lr_dir = 0; re_lr_t = t0
                mMin = mMax * RE_MACD_MIN_PCT / 100
                if mMc >= mMin and mSc >= mMin:
                    if mMp >= mSp and mMc <= mSc: re_lm_dir = 1; re_lm_t = t0
                elif mMc <= -mMin and mSc <= -mMin:
                    if mMp <= mSp and mMc >= mSc: re_lm_dir = 0; re_lm_t = t0
                if re_ls_t <= re_lr_t and re_ls_t <= re_lm_t:
                    if re_lr_t == t0 or re_lm_t == t0:
                        if re_ls_dir == re_lr_dir and re_ls_dir == re_lm_dir:
                            # iBarShift of stoch time <= within-1
                            sh = 0
                            while k - sh >= 0 and bar_t[k - sh] > re_ls_t: sh += 1
                            if sh <= RE_WITHIN - 1:
                                re_le_dir = re_ls_dir; re_le_t = bar_t[k - 1]
                dirn = -1
                if re_le_dir != -1 and re_le_t == bar_t[k - 1]: dirn = re_le_dir
                if dirn != -1:
                    lots = equity * RE_RISK / 100 / (RE_SL_PIPS * 10) / 1.0
                    lots = int(lots / LOT_STEP + 1e-9) * LOT_STEP
                    lots = np.round(lots, 2)
                    if lots < 0.01: lots = 0.01
                    cnt = 0
                    for j in range(nord):
                        if ord_out[j, F_ACT] == 1.0 and ord_out[j, F_MAG] == M_RE and ord_out[j, F_TYPE] <= 1: cnt += 1
                    if re_allow and cnt < 1 and tm >= re_from_ms:
                        re_le_dir = -1; re_le_t = 0
                        price = A if dirn == 0 else B
                        slp = (B - RE_SL_PIPS * 0.1) if dirn == 0 else (A + RE_SL_PIPS * 0.1)
                        tpp = (A + RE_TP_PIPS * 0.1) if dirn == 0 else (B - RE_TP_PIPS * 0.1)
                        if free_margin - price * CONTRACT / LEVER * lots > 0 and nord < ord_out.shape[0]:
                            j = nord; nord += 1
                            ord_out[j, F_ACT] = 1.0; ord_out[j, F_TYPE] = dirn; ord_out[j, F_MAG] = M_RE; ord_out[j, F_LOTS] = lots
                            ord_out[j, F_OPEN] = np.round(price, 2); ord_out[j, F_SL] = np.round(slp, 2); ord_out[j, F_TP] = np.round(tpp, 2)
                            ord_out[j, F_OT] = tm; ord_out[j, F_PLACED] = tm
                            ord_out[j, F_COMM] = -COMM_PER_LOT * lots; balance += ord_out[j, F_COMM]
                            used_margin += price * CONTRACT / LEVER * lots
                            nops += 1
            re_bartime = bar_t[bar_k]
        # ======== S2
        for side in range(2):
            jj = s2buy if side == 0 else s2sell
            if jj < 0: continue
            if ord_out[jj, F_ACT] != 1.0:
                if side == 0: s2buy = -1
                else: s2sell = -1
                continue
            ty = ord_out[jj, F_TYPE]
            if ty > 1: continue
            trail = max(S2_TSL * POINT, mmd)
            op = ord_out[jj, F_OPEN]; sl = ord_out[jj, F_SL]; tp = ord_out[jj, F_TP]
            if ty == OP_BUY:
                if B > op + S2_TRIG * POINT:
                    ns = np.round(B - trail, 2)
                    if ns > sl + POINT / 2 and (tp == 0 or ns < tp) and (fixa == 0 or (ns - op) * CONTRACT * ord_out[jj, F_LOTS] + ord_out[jj, F_SWAP] + ord_out[jj, F_COMM] >= POINT * CONTRACT * ord_out[jj, F_LOTS]):
                        ord_out[jj, F_NSL] = ns; ord_out[jj, F_NSLT] = tm + lat_ms + 1; nops += 1
            else:
                if A < op - S2_TRIG * POINT:
                    ns = np.round(A + trail, 2)
                    if (ns < sl - POINT / 2 or sl == 0) and (tp == 0 or ns > tp) and (fixa == 0 or (op - ns) * CONTRACT * ord_out[jj, F_LOTS] + ord_out[jj, F_SWAP] + ord_out[jj, F_COMM] >= POINT * CONTRACT * ord_out[jj, F_LOTS]):
                        ord_out[jj, F_NSL] = ns; ord_out[jj, F_NSLT] = tm + lat_ms + 1; nops += 1
        if s2bars != bar_k:
            s2bars = bar_k
            k = bar_k
            alive_b = s2buy >= 0 and ord_out[s2buy, F_ACT] == 1.0
            alive_s = s2sell >= 0 and ord_out[s2sell, F_ACT] == 1.0
            if not alive_b and k >= 200:
                hh = 0.0; entry = -1.0
                for ii in range(200):
                    hv = hi0 if ii == 0 else bh[k - ii]
                    if ii > S2_N:
                        # iHighest(count 2N+1, start ii-N) == ii  (ties -> MT4 returns first = lowest shift)
                        best = -1; bv = -1e18
                        for q in range(ii - S2_N, ii + S2_N + 1):
                            v = hi0 if q == 0 else bh[k - q]
                            if v > bv: bv = v; best = q
                        if best == ii and hv > hh: entry = hv; break
                    hh = max(hv, hh)
                if entry > 0:
                    entry = np.round(entry, 2)
                    if not (A > entry - S2_DIST * POINT) and entry >= A + mmd:
                        tp = np.round(entry + S2_TP * POINT, 2); sl = np.round(entry - S2_SL * POINT, 2)
                        lots = norm_lots(balance * S2_RISK / 100 / ((entry - sl) * CONTRACT))
                        if lots < 0.01: lots = 0.01
                        mbm = norm_lots(free_margin * 0.9 / (A * CONTRACT / LEVER))
                        if mbm >= 0.01: lots = min(lots, mbm)
                        if lots >= 0.01 and nord < ord_out.shape[0]:
                            j = nord; nord += 1
                            ord_out[j, F_ACT] = 1.0; ord_out[j, F_TYPE] = OP_BUYSTOP; ord_out[j, F_MAG] = M_S2; ord_out[j, F_LOTS] = lots
                            ord_out[j, F_OPEN] = entry; ord_out[j, F_SL] = sl; ord_out[j, F_TP] = tp
                            ord_out[j, F_EXP] = bar_t[k] + S2_EXPH * 3600; ord_out[j, F_PLACED] = tm + lat_ms
                            s2buy = j; nops += 1
            if not alive_s and k >= 200:
                ll = 1e18; entry = -1.0
                for ii in range(200):
                    lv = lo0 if ii == 0 else bl[k - ii]
                    if ii > S2_N:
                        best = -1; bv = 1e18
                        for q in range(ii - S2_N, ii + S2_N + 1):
                            v = lo0 if q == 0 else bl[k - q]
                            if v < bv: bv = v; best = q
                        if best == ii and lv < ll: entry = lv; break
                    ll = min(lv, ll)
                if entry > 0:
                    entry = np.round(entry, 2)
                    if not (B < entry + S2_DIST * POINT) and entry <= B - mmd:
                        tp = np.round(entry - S2_TP * POINT, 2); sl = np.round(entry + S2_SL * POINT, 2)
                        lots = norm_lots(balance * S2_RISK / 100 / ((sl - entry) * CONTRACT))
                        if lots < 0.01: lots = 0.01
                        mbm = norm_lots(free_margin * 0.9 / (B * CONTRACT / LEVER))
                        if mbm >= 0.01: lots = min(lots, mbm)
                        if lots >= 0.01 and nord < ord_out.shape[0]:
                            j = nord; nord += 1
                            ord_out[j, F_ACT] = 1.0; ord_out[j, F_TYPE] = OP_SELLSTOP; ord_out[j, F_MAG] = M_S2; ord_out[j, F_LOTS] = lots
                            ord_out[j, F_OPEN] = entry; ord_out[j, F_SL] = sl; ord_out[j, F_TP] = tp
                            ord_out[j, F_EXP] = bar_t[k] + S2_EXPH * 3600; ord_out[j, F_PLACED] = tm + lat_ms
                            s2sell = j; nops += 1
        # ======== S3
        k = bar_k
        if k >= S3_DC:
            high = hi0; low = lo0
            for q in range(1, S3_DC):
                if bh[k - q] > high: high = bh[k - q]
                if bl[k - q] < low: low = bl[k - q]
            middle = low + (high - low) / 2
            trail = max(S3_TSL * POINT, mmd)
            buyPos = -1; sellPos = -1; buyOrd = -1; sellOrd = -1
            for j in range(nord - 1, -1, -1):
                if ord_out[j, F_ACT] != 1.0 or ord_out[j, F_MAG] != M_S3: continue
                op = ord_out[j, F_OPEN]; sl = ord_out[j, F_SL]; tp = ord_out[j, F_TP]
                if ord_out[j, F_TYPE] == OP_BUY:
                    buyPos = j
                    if B > op + S3_TRIG * POINT:
                        ns = np.round(B - trail, 2)
                        if ns > sl + POINT / 2 and (tp == 0 or ns < tp) and (fixa == 0 or (ns - op) * CONTRACT * ord_out[j, F_LOTS] + ord_out[j, F_SWAP] + ord_out[j, F_COMM] >= POINT * CONTRACT * ord_out[j, F_LOTS]):
                            ord_out[j, F_NSL] = ns; ord_out[j, F_NSLT] = tm + lat_ms + 1; nops += 1
                elif ord_out[j, F_TYPE] == OP_SELL:
                    sellPos = j
                    if A < op - S3_TRIG * POINT:
                        ns = np.round(A + trail, 2)
                        if (ns < sl - POINT / 2 or sl == 0) and (tp == 0 or ns > tp) and (fixa == 0 or (op - ns) * CONTRACT * ord_out[j, F_LOTS] + ord_out[j, F_SWAP] + ord_out[j, F_COMM] >= POINT * CONTRACT * ord_out[j, F_LOTS]):
                            ord_out[j, F_NSL] = ns; ord_out[j, F_NSLT] = tm + lat_ms + 1; nops += 1
            if s3bars != k:
                s3bars = k
                bUpd = False; sUpd = False
                for j in range(nord - 1, -1, -1):
                    if ord_out[j, F_ACT] != 1.0 or ord_out[j, F_MAG] != M_S3: continue
                    if ord_out[j, F_TYPE] == OP_BUYSTOP:
                        if high < ord_out[j, F_OPEN]:
                            ord_out[j, F_ACT] = 0.0; ord_out[j, F_CT] = tm; ord_out[j, F_REASON] = R_DEL; bUpd = True; nops += 1
                        else: buyOrd = j
                    elif ord_out[j, F_TYPE] == OP_SELLSTOP:
                        if low > ord_out[j, F_OPEN]:
                            ord_out[j, F_ACT] = 0.0; ord_out[j, F_CT] = tm; ord_out[j, F_REASON] = R_DEL; sUpd = True; nops += 1
                        else: sellOrd = j
                if (B < middle or bUpd) and buyOrd < 0 and buyPos < 0:
                    e = np.round(high, 2); tp = np.round(high + S3_TP * POINT, 2); sl = np.round(high - S3_SL * POINT, 2)
                    lots = norm_lots(balance * S3_RISK / 100 / ((e - sl) * CONTRACT))
                    if lots < 0.01: lots = 0.01
                    mbm = norm_lots(free_margin * 0.9 / (A * CONTRACT / LEVER))
                    if mbm >= 0.01: lots = min(lots, mbm)
                    if lots >= 0.01 and e >= A + mmd and nord < ord_out.shape[0]:
                        j = nord; nord += 1
                        ord_out[j, F_ACT] = 1.0; ord_out[j, F_TYPE] = OP_BUYSTOP; ord_out[j, F_MAG] = M_S3; ord_out[j, F_LOTS] = lots
                        ord_out[j, F_OPEN] = e; ord_out[j, F_SL] = sl; ord_out[j, F_TP] = tp; ord_out[j, F_PLACED] = tm + lat_ms
                        nops += 1
                elif (B > middle or sUpd) and sellOrd < 0 and sellPos < 0:
                    e = np.round(low, 2); tp = np.round(low - S3_TP * POINT, 2); sl = np.round(low + S3_SL * POINT, 2)
                    lots = norm_lots(balance * S3_RISK / 100 / ((sl - e) * CONTRACT))
                    if lots < 0.01: lots = 0.01
                    mbm = norm_lots(free_margin * 0.9 / (B * CONTRACT / LEVER))
                    if mbm >= 0.01: lots = min(lots, mbm)
                    if lots >= 0.01 and e <= B - mmd and nord < ord_out.shape[0]:
                        j = nord; nord += 1
                        ord_out[j, F_ACT] = 1.0; ord_out[j, F_TYPE] = OP_SELLSTOP; ord_out[j, F_MAG] = M_S3; ord_out[j, F_LOTS] = lots
                        ord_out[j, F_OPEN] = e; ord_out[j, F_SL] = sl; ord_out[j, F_TP] = tp; ord_out[j, F_PLACED] = tm + lat_ms
                        nops += 1
        if nops > 0: ea_free = tm + nops * lat_ms + 1
    # close anything still open at the end at the last price
    for j in range(nord):
        if ord_out[j, F_ACT] == 1.0:
            ord_out[j, F_ACT] = 0.0; ord_out[j, F_CT] = t_ms[min(i, n - 1)]; ord_out[j, F_REASON] = R_END
            if ord_out[j, F_TYPE] <= 1:
                buy = ord_out[j, F_TYPE] == 0; px = bid[min(i, n - 1)] if buy else ask[min(i, n - 1)]
                ord_out[j, F_CP] = px
                ord_out[j, F_PROF] = np.round(((px - ord_out[j, F_OPEN]) if buy else (ord_out[j, F_OPEN] - px)) * CONTRACT * ord_out[j, F_LOTS], 2)
                balance += ord_out[j, F_PROF] + ord_out[j, F_SWAP]
    return nord, neq, balance
