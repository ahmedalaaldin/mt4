"""Independent tick-level backtester for the live BTC EA: BTC_Combined_SC_n1 v1.11 (module A = PortfolioBuilder v4.1 instances #9 S2 H1
and #10 S3 H1; module B = BTC_Adaptive v0.6.5 PortfolioBuilder breakout slots PB1-PB5 with its risk gates, cost lock and performance
monitor; COMB_MaxOpen 2; SC1 spread cap 1200 points on EA market entries). Ported from src/btc_SC_n1 (MQL4) with the live pre02.set.
Same execution model as gold_engine (fills at order level, SL/TP by the server on every tick, EA latency / tick gap).
The account is shared with the gold EA: ext_* carries the gold EA's balance and equity contribution (per minute)."""
import numpy as np
from numba import njit

POINT = 0.01
LEVER = 500.0
LOT_STEP = 0.01
SWAP_LONG_PCT_YR = -20.0

# ---- module A (pre02.set) : I9 S2 H1, I10 S3 H1
A9_TF, A9_RISK, A9_DIST, A9_TP, A9_SL, A9_TSL, A9_TRIG, A9_N, A9_EXPH = 60, 1.0, 8419, 142053, 10000, 3250, 1579, 6, 4
A10_TF, A10_RISK, A10_DC, A10_TP, A10_SL, A10_TSL, A10_TRIG = 60, 1.0, 60, 20000, 10000, 15389, 10000
A_MAXLOTS = 25.0
COMB_MAXOPEN = 2
SC_MAX_ENTRY_PTS = 1200
# ---- module B
PB_TF = np.array([15, 30, 60, 240, 60], dtype=np.int64)
PB_MODE = np.array([2, 1, 2, 1, 1], dtype=np.int64)
PB_BARS = np.array([120, 12, 30, 3, 12], dtype=np.int64)
PB_SL = np.array([260.0, 260.0, 260.0, 81.9, 260.0])
PB_TP = np.array([1000.0, 1000.0, 1000.0, 982.77, 1000.0])
PB_TRAIL = np.array([19.5, 19.5, 19.5, 19.96, 19.5])
PB_TRIG = np.array([15.0, 15.0, 15.0, 16.38, 15.0])
PB_DIST, PB_EXPH = 50.0, 4
B_RISK, B_MAXTOTRISK, B_DAILY, B_WEEKLY, B_EQSTOP, B_EQPAUSEH = 1.0, 4.0, 3.0, 6.0, 10.0, 72
B_MAXCONS, B_RECPAUSE_MIN, B_COOLDOWN_MIN = 8, 240, 30
B_MAXPOS, B_MAXSAME, B_MAXLOTS, B_MAXTOTLOTS, B_MINMARGINLVL = 4, 4, 100.0, 10.0, 300.0
B_REENTRY_BARS, B_MINRR = 6, 0.5
B_MAXSPREAD, B_MAXSPREADATR, B_SPIKEMULT, B_SPRWIN, B_SPRSTOPFRAC, B_MAXAVGSLIP = 25.0, 1.0, 3.0, 300, 0.5, 20.0
B_MAXHOLD_MIN, B_FLATMIN, B_NOENTRY_MIN, B_ROLL_MIN, B_BREAKBUF, B_SATOPEN = 1200, 10, 60, 23 * 60 + 55, 10, 1
B_LOCKMIN, B_LOCKSPRK, B_TRIGK, B_TRAILK, B_SPRWINMIN = 2.0, 1.0, 2.0, 2.0, 60
B_PERF_WIN, B_PERF_MIN, B_PERF_T, B_PERF_DISH = 40, 30, 2.0, 72
B_ABN_ATRR, B_ABN_BAR, B_REG_CONFIRM = 2.5, 4.0, 2

# order columns
(F_ACT, F_TYPE, F_MAG, F_LOTS, F_OPEN, F_SL, F_TP, F_OT, F_EXP, F_CT, F_CP, F_PROF, F_COMM, F_SWAP, F_REASON, F_PLACED, F_NSL, F_NSLT,
 F_RISK, F_INITSL) = range(20)
NF = 20
OP_BUY, OP_SELL, OP_BUYSTOP, OP_SELLSTOP = 0, 1, 4, 5
M_A9, M_A10 = 0, 1          # 2..6 = PB1..PB5
MAGICS = {0: 595109, 1: 595110, 2: 596101, 3: 596102, 4: 596103, 5: 596104, 6: 596105}
R_SL, R_TP, R_EXP, R_DEL, R_ROLL, R_HOLD, R_END, R_OPP, R_CAPDEL = 1, 2, 3, 4, 5, 6, 7, 8, 9
TFS = np.array([5, 15, 30, 60, 240], dtype=np.int64)    # index 0..4


def build_tf(t_ms, bid, tf_min):
    b = (t_ms // 1000) // (tf_min * 60)
    ch = np.empty(len(b), dtype=bool); ch[0] = True; np.not_equal(b[1:], b[:-1], out=ch[1:])
    starts = np.flatnonzero(ch); del ch
    ends = np.r_[starts[1:], len(b)]
    bt = (b[starts] * tf_min * 60).astype(np.int64); del b
    return dict(t=bt, first=starts.astype(np.int64), o=bid[starts].copy(),
                h=np.maximum.reduceat(bid, starts), l=np.minimum.reduceat(bid, starts), c=bid[ends - 1].copy())


def atr_mt4(h, l, c, n):
    tr = np.empty_like(c); tr[0] = h[0] - l[0]
    tr[1:] = np.maximum(h[1:], c[:-1]) - np.minimum(l[1:], c[:-1])
    out = np.full_like(c, 0.0); cs = np.cumsum(np.r_[0.0, tr]); out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


def ema_mt4(x, n):
    a = 2.0 / (n + 1); out = np.empty_like(x); out[0] = x[0]
    for i in range(1, len(x)): out[i] = a * x[i] + (1 - a) * out[i - 1]
    return out


def adx_mt4(h, l, c, n):
    """MT4 built-in ADX: +DI/-DI from TR-normalised DM smoothed by EMA(n); ADX = EMA(n) of DX."""
    m = len(c); pdm = np.zeros(m); mdm = np.zeros(m); tr = np.zeros(m)
    up = h[1:] - h[:-1]; dn = l[:-1] - l[1:]
    pdm[1:] = np.where((up > dn) & (up > 0), up, 0.0); mdm[1:] = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr[1:] = np.maximum(h[1:], c[:-1]) - np.minimum(l[1:], c[:-1]); tr[0] = h[0] - l[0]
    ps = np.where(tr > 0, 100 * pdm / np.where(tr > 0, tr, 1), 0.0); ms = np.where(tr > 0, 100 * mdm / np.where(tr > 0, tr, 1), 0.0)
    dip = ema_mt4(ps, n); dim = ema_mt4(ms, n)
    s = dip + dim; dx = np.where(s > 0, 100 * np.abs(dip - dim) / np.where(s > 0, s, 1), 0.0)
    return ema_mt4(dx, n), dip, dim


def regime_inputs(H):
    """per H1 bar index k (= bar 0), the RegimeRaw class of closed bar k-1: 0 bull, 1 bear, 2 range, 3 uncertain, 4 abnormal."""
    h, l, c = H['h'], H['l'], H['c']; m = len(c)
    atr = atr_mt4(h, l, c, 14); adx, dip, dim = adx_mt4(h, l, c, 14)
    e50 = ema_mt4(c, 50); e200 = ema_mt4(c, 200)
    sma20 = np.full(m, np.nan); sd20 = np.full(m, np.nan)
    for i in range(19, m):
        w = c[i - 19:i + 1]; sma20[i] = w.mean(); sd20[i] = w.std()
    bbw = np.where(sma20 > 0, 4 * sd20 / np.where(sma20 > 0, sma20, 1), 0.0)
    out = np.full(m, 3, dtype=np.int64)
    for k in range(320, m):
        s1 = k - 1
        atrB = atr[k - 101:k - 1].mean()          # shifts 2..101 relative to bar0=k  -> indices k-2 .. k-101
        a = atr[s1]; atrR = a / atrB if atrB > 0 else 1
        bbB = bbw[k - 101:k - 1].mean(); bbwR = bbw[s1] / bbB if bbB > 0 else 1
        rng = h[s1] - l[s1]
        if atrR >= B_ABN_ATRR or (a > 0 and rng >= B_ABN_BAR * atrB):
            out[k] = 4; continue
        slope = (e50[s1] - e50[s1 - 10]) / a if a > 0 else 0
        hiA = h[k - 10:k].max(); hiB = h[k - 20:k - 10].max(); loA = l[k - 10:k].min(); loB = l[k - 20:k - 10].min()
        st = 1 if (hiA > hiB and loA > loB) else (-1 if (hiA < hiB and loA < loB) else 0)
        cc = c[s1]
        bull = adx[s1] >= 25 and slope >= 0.5 and cc > e200[s1] and dip[s1] > dim[s1] and st >= 0
        bear = adx[s1] >= 25 and slope <= -0.5 and cc < e200[s1] and dim[s1] > dip[s1] and st <= 0
        if bull: out[k] = 0
        elif bear: out[k] = 1
        elif adx[s1] <= 20 and abs(slope) <= 0.3 and bbwR <= 1.0: out[k] = 2
        else: out[k] = 3
    return out


@njit(cache=True)
def nlots(x, cap):
    x = np.floor(x / LOT_STEP + 1e-9) * LOT_STEP
    return np.round(min(x, cap), 2)


@njit(cache=True)
def quant(a, n, q, floor_mode):
    if n <= 0: return 0.0
    w = np.sort(a[:n].copy())
    if floor_mode: k = int(np.floor(q * (n - 1)))
    else: k = int(min(n - 1, np.floor(q * (n - 1) + 0.5)))
    return w[k]


@njit(cache=True)
def run(t_ms, bid, ask, tf_t, tf_first, tf_h, tf_l, tf_off, tf_n, atr5, reg_cls,
        start_ms, end_ms, balance0, lat_ms, gap_ms, ext_t, ext_bal, ext_eq, ord_out, eq_out, flags, seed, offline, slip, fixa, lkf):
    """tf_* are concatenated per-timeframe bar arrays (index tf_off[j] .. tf_off[j]+tf_n[j]) for TFS = 5,15,30,60,240.
    flags[0] = 1: module B enabled."""
    n = len(t_ms); nord = 0; neq = 0
    balance = balance0; used_margin = 0.0
    bk = np.full(5, -1, dtype=np.int64)            # current bar index per tf
    hi0 = np.zeros(5); lo0 = np.zeros(5)
    ea_free = 0; last_ea = -10**15
    # module A state
    a9_buy = -1; a9_sell = -1; a9_bars = -1; a10_bars = -1
    # module B state
    pbv_buy = np.zeros(5); pbv_sell = np.zeros(5); pbv_bexp = np.zeros(5, dtype=np.int64); pbv_sexp = np.zeros(5, dtype=np.int64)
    pb_lastbar = np.full(5, -1, dtype=np.int64)
    last_entry_bar = np.zeros((5, 2), dtype=np.int64)
    cool_until = np.zeros(5, dtype=np.int64); dis_until = np.zeros(5, dtype=np.int64)
    rhist = np.zeros((5, 200)); rn = np.zeros(5, dtype=np.int64)
    cons_loss = 0; pause_until = 0; recovery_left = 0
    day_key = -1; week_key = -1; day_start_eq = 0.0; week_start_eq = 0.0; day_block = 0; week_block = 0
    eq_peak = 0.0; gate_peak = 0.0; eq_pause_until = 0
    spr_ring = np.zeros(B_SPRWIN); spr_n = 0
    cl_ring = np.zeros(2160); cl_n = 0; cl_pos = 0; cl_last = -10**12; cl_p90 = 0.0
    slip_ring = np.zeros(50); slip_n = 0
    RG = 4; RG_unc = True; rg_cand = -1; rg_candN = 0; rg_lastbar = -1
    a_pl = seed[0]                                  # module A closed P/L since COMB_t0 (live: carried from before the start)
    if seed[1] > 0: gate_peak = seed[1]
    if seed[2] > 0: eq_peak = seed[2]
    if len(seed) > 3 and seed[3] > 0: eq_pause_until = int(seed[3])
    ext_i = 0; ext_b = 0.0; ext_e = 0.0
    last_day = -1
    i = 0
    for i in range(n):
        tm = t_ms[i]; B = bid[i]; A = ask[i]; ts = tm // 1000
        for j in range(5):
            o = tf_off[j]; nb = tf_n[j]
            while bk[j] + 1 < nb and tf_first[o + bk[j] + 1] <= i:
                bk[j] += 1; hi0[j] = B; lo0[j] = B
            if B > hi0[j]: hi0[j] = B
            if B < lo0[j]: lo0[j] = B
        if tm < start_ms: continue
        if tm >= end_ms: break
        while ext_i < len(ext_t) and ext_t[ext_i] <= tm:
            ext_b = ext_bal[ext_i]; ext_e = ext_eq[ext_i]; ext_i += 1
        spread = A - B
        # swap at rollover: long -20 %/yr of value, x3 Friday
        day = ts // 86400
        if last_day >= 0 and day != last_day:
            dow = (day + 4) % 7
            mult = 3.0 if dow == 6 else 1.0          # Fri->Sat rollover charged triple (Friday)
            for j in range(nord):
                if ord_out[j, F_ACT] == 1.0 and ord_out[j, F_TYPE] == 0:
                    ord_out[j, F_SWAP] += np.round(-20.0 / 100.0 / 360.0 * B * ord_out[j, F_LOTS] * mult, 2)
        last_day = day
        # ---------------- server: pendings, SL/TP
        for j in range(nord):
            if ord_out[j, F_ACT] != 1.0 or ord_out[j, F_PLACED] > tm: continue
            ty = ord_out[j, F_TYPE]
            if ty == OP_BUYSTOP or ty == OP_SELLSTOP:
                if ord_out[j, F_EXP] > 0 and ts >= ord_out[j, F_EXP]:
                    ord_out[j, F_ACT] = 0.0; ord_out[j, F_CT] = tm; ord_out[j, F_REASON] = R_EXP; continue
                if (ty == OP_BUYSTOP and A >= ord_out[j, F_OPEN]) or (ty == OP_SELLSTOP and B <= ord_out[j, F_OPEN]):
                    ord_out[j, F_OPEN] = np.round(ord_out[j, F_OPEN] + (slip[j] if ty == OP_BUYSTOP else -slip[j]), 2)
                    ord_out[j, F_TYPE] = OP_BUY if ty == OP_BUYSTOP else OP_SELL; ord_out[j, F_OT] = tm
                    used_margin += ord_out[j, F_OPEN] / LEVER * ord_out[j, F_LOTS]; ty = ord_out[j, F_TYPE]
                else:
                    continue
            if ord_out[j, F_NSLT] > 0 and tm >= ord_out[j, F_NSLT]:
                ord_out[j, F_SL] = ord_out[j, F_NSL]; ord_out[j, F_NSLT] = 0.0
                if (ty == OP_BUY and ord_out[j, F_SL] < ord_out[j, F_OPEN]) or (ty == OP_SELL and ord_out[j, F_SL] > ord_out[j, F_OPEN]): lkf[j] = 1.0
            sl = ord_out[j, F_SL]; tp = ord_out[j, F_TP]; cp = -1.0; rs = 0
            if ty == OP_BUY:
                if sl > 0 and B <= sl: cp = sl; rs = R_SL
                elif tp > 0 and B >= tp: cp = tp; rs = R_TP
            else:
                if sl > 0 and A >= sl: cp = sl; rs = R_SL
                elif tp > 0 and A <= tp: cp = tp; rs = R_TP
            if rs > 0:
                lots = ord_out[j, F_LOTS]
                pr = np.round(((cp - ord_out[j, F_OPEN]) if ty == OP_BUY else (ord_out[j, F_OPEN] - cp)) * lots, 2)
                ord_out[j, F_ACT] = 2.0; ord_out[j, F_CT] = tm; ord_out[j, F_CP] = cp; ord_out[j, F_PROF] = pr; ord_out[j, F_REASON] = rs
                balance += pr + ord_out[j, F_SWAP]; used_margin -= ord_out[j, F_OPEN] / LEVER * lots
                if ord_out[j, F_MAG] <= 1: a_pl += pr + ord_out[j, F_SWAP]
        # equity
        fl = 0.0; fl_a = 0.0
        for j in range(nord):
            if ord_out[j, F_ACT] == 1.0 and ord_out[j, F_TYPE] <= 1:
                v = ((B - ord_out[j, F_OPEN]) if ord_out[j, F_TYPE] == 0 else (ord_out[j, F_OPEN] - A)) * ord_out[j, F_LOTS] + ord_out[j, F_SWAP]
                fl += v
                if ord_out[j, F_MAG] <= 1: fl_a += v
        acct_bal = balance + ext_b
        equity = balance + fl + ext_e
        gate_eq = equity - (a_pl + fl_a)
        if neq < eq_out.shape[0] and (neq == 0 or tm - eq_out[neq - 1, 0] >= 60000):
            eq_out[neq, 0] = tm; eq_out[neq, 1] = balance; eq_out[neq, 2] = balance + fl; neq += 1
        # ---------------- EA
        if offline[0] > 0 and tm >= offline[0] and tm < offline[1]: continue
        if tm < ea_free or tm - last_ea < gap_ms: continue
        last_ea = tm
        nops = 0
        free_margin = equity - used_margin
        mmd = max(spread, 0.0) + POINT
        # ===== COMB_OnTick: CapPendings (module A pendings deleted while the cap is full)
        nopen = 0
        for j in range(nord):
            if ord_out[j, F_ACT] == 1.0 and ord_out[j, F_TYPE] <= 1: nopen += 1
        capfull = nopen >= COMB_MAXOPEN
        if capfull:
            for j in range(nord):
                if ord_out[j, F_ACT] == 1.0 and ord_out[j, F_TYPE] > 1 and ord_out[j, F_MAG] <= 1:
                    ord_out[j, F_ACT] = 0.0; ord_out[j, F_CT] = tm; ord_out[j, F_REASON] = R_CAPDEL; nops += 1
        # ===== module A
        # --- I9 S2 H1
        k = bk[3]; o60 = tf_off[3]
        for side in range(2):
            jj = a9_buy if side == 0 else a9_sell
            if jj < 0: continue
            if ord_out[jj, F_ACT] != 1.0:
                if side == 0: a9_buy = -1
                else: a9_sell = -1
                continue
            ty = ord_out[jj, F_TYPE]
            if ty > 1: continue
            trail = max(A9_TSL * POINT, mmd); op = ord_out[jj, F_OPEN]; sl = ord_out[jj, F_SL]; tp = ord_out[jj, F_TP]; lots = ord_out[jj, F_LOTS]
            if ty == OP_BUY and B > op + A9_TRIG * POINT:
                ns = np.round(B - trail, 2)
                if (fixa == 0 or (ns - op) * lots + ord_out[jj, F_SWAP] >= POINT * lots) and ns > sl + POINT / 2 and (tp == 0 or ns < tp):
                    ord_out[jj, F_NSL] = ns; ord_out[jj, F_NSLT] = tm + lat_ms + 1; nops += 1
            elif ty == OP_SELL and A < op - A9_TRIG * POINT:
                ns = np.round(A + trail, 2)
                if (fixa == 0 or (op - ns) * lots + ord_out[jj, F_SWAP] >= POINT * lots) and (ns < sl - POINT / 2 or sl == 0) and (tp == 0 or ns > tp):
                    ord_out[jj, F_NSL] = ns; ord_out[jj, F_NSLT] = tm + lat_ms + 1; nops += 1
        if a9_bars < 0: a9_bars = k; a10_bars = k
        if a9_bars != k and k >= 200:
            a9_bars = k
            for side in range(2):
                alive = (a9_buy >= 0 and ord_out[a9_buy, F_ACT] == 1.0) if side == 0 else (a9_sell >= 0 and ord_out[a9_sell, F_ACT] == 1.0)
                if alive: continue
                ext_v = 0.0 if side == 0 else 1e18; entry = -1.0
                for ii in range(200):
                    v = (hi0[3] if ii == 0 else tf_h[o60 + k - ii]) if side == 0 else (lo0[3] if ii == 0 else tf_l[o60 + k - ii])
                    if ii > A9_N:
                        best = -1; bv = -1e18 if side == 0 else 1e18
                        for q in range(ii - A9_N, ii + A9_N + 1):
                            w = (hi0[3] if q == 0 else tf_h[o60 + k - q]) if side == 0 else (lo0[3] if q == 0 else tf_l[o60 + k - q])
                            if (side == 0 and w > bv) or (side == 1 and w < bv): bv = w; best = q
                        if best == ii and ((side == 0 and v > ext_v) or (side == 1 and v < ext_v)): entry = v; break
                    ext_v = max(v, ext_v) if side == 0 else min(v, ext_v)
                if entry <= 0: continue
                entry = np.round(entry, 2)
                if side == 0:
                    if A > entry - A9_DIST * POINT or entry < A + mmd: continue
                    sl = np.round(entry - A9_SL * POINT, 2); tp = np.round(entry + A9_TP * POINT, 2); px = A
                else:
                    if B < entry + A9_DIST * POINT or entry > B - mmd: continue
                    sl = np.round(entry + A9_SL * POINT, 2); tp = np.round(entry - A9_TP * POINT, 2); px = B
                lots = nlots(acct_bal * A9_RISK / 100 / abs(entry - sl), A_MAXLOTS)
                if lots < 0.01: lots = 0.01
                mbm = nlots(free_margin * 0.9 / (px / LEVER), A_MAXLOTS)
                if mbm >= 0.01: lots = min(lots, mbm)
                if capfull or nord >= ord_out.shape[0]: continue
                j = nord; nord += 1
                ord_out[j, F_ACT] = 1.0; ord_out[j, F_TYPE] = OP_BUYSTOP if side == 0 else OP_SELLSTOP; ord_out[j, F_MAG] = M_A9
                ord_out[j, F_LOTS] = lots; ord_out[j, F_OPEN] = entry; ord_out[j, F_SL] = sl; ord_out[j, F_TP] = tp
                ord_out[j, F_EXP] = tf_t[o60 + k] + A9_EXPH * 3600; ord_out[j, F_PLACED] = tm + lat_ms
                if side == 0: a9_buy = j
                else: a9_sell = j
                nops += 1
        # --- I10 S3 H1
        if k >= A10_DC:
            high = hi0[3]; low = lo0[3]
            for q in range(1, A10_DC):
                if tf_h[o60 + k - q] > high: high = tf_h[o60 + k - q]
                if tf_l[o60 + k - q] < low: low = tf_l[o60 + k - q]
            middle = low + (high - low) / 2; trail = max(A10_TSL * POINT, mmd)
            buyPos = -1; sellPos = -1; buyOrd = -1; sellOrd = -1
            for j in range(nord - 1, -1, -1):
                if ord_out[j, F_ACT] != 1.0 or ord_out[j, F_MAG] != M_A10: continue
                op = ord_out[j, F_OPEN]; sl = ord_out[j, F_SL]; tp = ord_out[j, F_TP]; lots = ord_out[j, F_LOTS]
                if ord_out[j, F_TYPE] == OP_BUY:
                    buyPos = j
                    if B > op + A10_TRIG * POINT:
                        ns = np.round(B - trail, 2)
                        if (fixa == 0 or (ns - op) * lots + ord_out[j, F_SWAP] >= POINT * lots) and ns > sl + POINT / 2 and (tp == 0 or ns < tp):
                            ord_out[j, F_NSL] = ns; ord_out[j, F_NSLT] = tm + lat_ms + 1; nops += 1
                elif ord_out[j, F_TYPE] == OP_SELL:
                    sellPos = j
                    if A < op - A10_TRIG * POINT:
                        ns = np.round(A + trail, 2)
                        if (fixa == 0 or (op - ns) * lots + ord_out[j, F_SWAP] >= POINT * lots) and (ns < sl - POINT / 2 or sl == 0) and (tp == 0 or ns > tp):
                            ord_out[j, F_NSL] = ns; ord_out[j, F_NSLT] = tm + lat_ms + 1; nops += 1
            if a10_bars != k:
                a10_bars = k; bUpd = False; sUpd = False
                for j in range(nord - 1, -1, -1):
                    if ord_out[j, F_ACT] != 1.0 or ord_out[j, F_MAG] != M_A10: continue
                    if ord_out[j, F_TYPE] == OP_BUYSTOP:
                        if high < ord_out[j, F_OPEN]:
                            ord_out[j, F_ACT] = 0.0; ord_out[j, F_CT] = tm; ord_out[j, F_REASON] = R_DEL; bUpd = True; nops += 1
                        else: buyOrd = j
                    elif ord_out[j, F_TYPE] == OP_SELLSTOP:
                        if low > ord_out[j, F_OPEN]:
                            ord_out[j, F_ACT] = 0.0; ord_out[j, F_CT] = tm; ord_out[j, F_REASON] = R_DEL; sUpd = True; nops += 1
                        else: sellOrd = j
                side = -1
                if (B < middle or bUpd) and buyOrd < 0 and buyPos < 0: side = 0
                elif (B > middle or sUpd) and sellOrd < 0 and sellPos < 0: side = 1
                if side >= 0:
                    e = np.round(high if side == 0 else low, 2)
                    sl = np.round(e - A10_SL * POINT, 2) if side == 0 else np.round(e + A10_SL * POINT, 2)
                    tp = np.round(e + A10_TP * POINT, 2) if side == 0 else np.round(e - A10_TP * POINT, 2)
                    lots = nlots(acct_bal * A10_RISK / 100 / abs(e - sl), A_MAXLOTS)
                    if lots < 0.01: lots = 0.01
                    mbm = nlots(free_margin * 0.9 / ((A if side == 0 else B) / LEVER), A_MAXLOTS)
                    if mbm >= 0.01: lots = min(lots, mbm)
                    valid = (e >= A + mmd) if side == 0 else (e <= B - mmd)
                    if valid and not capfull and nord < ord_out.shape[0]:
                        j = nord; nord += 1
                        ord_out[j, F_ACT] = 1.0; ord_out[j, F_TYPE] = OP_BUYSTOP if side == 0 else OP_SELLSTOP; ord_out[j, F_MAG] = M_A10
                        ord_out[j, F_LOTS] = lots; ord_out[j, F_OPEN] = e; ord_out[j, F_SL] = sl; ord_out[j, F_TP] = tp; ord_out[j, F_PLACED] = tm + lat_ms
                        nops += 1
        # ===== module B
        if flags[0] == 1:
            # SpreadSample, RiskTick, CostLockTick, PerfScan (closes), RegimeUpdate
            spr_ring[spr_n % B_SPRWIN] = spread; spr_n += 1
            dk = ts // 86400; wk = (ts // 86400 + 3) // 7
            if dk != day_key: day_key = dk; day_start_eq = gate_eq
            if wk != week_key: week_key = wk; week_start_eq = gate_eq
            if gate_eq > eq_peak: eq_peak = gate_eq
            if gate_peak <= 0: gate_peak = eq_peak
            if gate_eq > gate_peak: gate_peak = gate_eq
            if day_start_eq > 0 and 100.0 * (day_start_eq - gate_eq) / day_start_eq >= B_DAILY and day_block <= ts: day_block = (dk + 1) * 86400
            if week_start_eq > 0 and 100.0 * (week_start_eq - gate_eq) / week_start_eq >= B_WEEKLY and week_block <= ts: week_block = ((wk + 1) * 7 - 3) * 86400
            if ts - cl_last >= 10:
                cl_last = ts; cl_ring[cl_pos] = spread; cl_pos = (cl_pos + 1) % 2160
                cl_n = min(cl_n + 1, max(6, min(2160, B_SPRWINMIN * 6)))
                w = np.empty(cl_n)
                for q in range(cl_n): w[q] = cl_ring[(cl_pos - 1 - q + 2160) % 2160]
                cl_p90 = quant(w, cl_n, 0.9, True)
            # PerfScan: B trades closed by the server since the last EA tick (ACT == 2 and magic >= 2)
            for j in range(nord):
                if ord_out[j, F_ACT] == 2.0 and ord_out[j, F_MAG] >= 2:
                    ord_out[j, F_ACT] = 0.0
                    s = int(ord_out[j, F_MAG]) - 2
                    net = ord_out[j, F_PROF] + ord_out[j, F_SWAP]
                    if net <= 0:
                        cons_loss += 1; cool_until[s] = ts + B_COOLDOWN_MIN * 60
                        if cons_loss >= B_MAXCONS: pause_until = ts + B_RECPAUSE_MIN * 60; recovery_left = 3; cons_loss = 0; rg_candN = 0
                    else:
                        cons_loss = 0
                        if recovery_left > 0: recovery_left -= 1
                    r = net / ord_out[j, F_RISK] if ord_out[j, F_RISK] > 0 else 0.0
                    cap = B_PERF_WIN
                    if rn[s] < cap: rhist[s, rn[s]] = r; rn[s] += 1
                    else:
                        for q in range(cap - 1): rhist[s, q] = rhist[s, q + 1]
                        rhist[s, cap - 1] = r
                    if rn[s] >= B_PERF_MIN:
                        nn = min(rn[s], cap); m = rhist[s, :nn].mean(); v = ((rhist[s, :nn] - m) ** 2).sum()
                        sd = np.sqrt(v / (nn - 1)) if nn > 1 else 0.0; tt = m / (sd / np.sqrt(nn)) if sd > 0 else 0.0
                        if m < 0 and tt <= -B_PERF_T: dis_until[s] = ts + B_PERF_DISH * 3600; rn[s] = 0
                elif ord_out[j, F_ACT] == 2.0:
                    ord_out[j, F_ACT] = 0.0
            kh = bk[3]
            if kh >= 1 and tf_t[o60 + kh - 1] != rg_lastbar and kh >= 320:
                rg_lastbar = tf_t[o60 + kh - 1]
                r = reg_cls[kh]; abn = r == 4; rr = 3 if r == 3 else (4 if r == 4 else r)
                cls = 4 if (r == 3 or r == 4) else r          # RegimeRaw returns ABNORMAL for both uncertain and abnormal
                key = cls
                if key == rg_cand: rg_candN += 1
                else: rg_cand = key; rg_candN = 1
                need = 1 if abn else B_REG_CONFIRM
                if rg_candN >= need and (cls != RG or (cls == 4 and abn != (not RG_unc))):
                    RG = cls; RG_unc = (cls == 4 and not abn)
            # signals: PB arm per closed bar, touch per tick
            sig_dir = np.zeros(5, dtype=np.int64)
            any_sig = False
            for jp in range(5):
                ti = 1 if PB_TF[jp] == 15 else (2 if PB_TF[jp] == 30 else (3 if PB_TF[jp] == 60 else 4))
                o = tf_off[ti]; kb = bk[ti]
                if kb < 1: continue
                bt1 = tf_t[o + kb - 1]
                if bt1 != pb_lastbar[jp]:
                    pb_lastbar[jp] = bt1
                    cnt = 0
                    for j in range(nord):
                        if ord_out[j, F_ACT] == 1.0 and ord_out[j, F_MAG] == 2 + jp: cnt += 1
                    nbar = PB_BARS[jp]
                    if kb + 1 >= max(250, nbar + 10) and cnt == 0:
                        exp = tf_t[o + kb] + PB_EXPH * 3600
                        for side in range(2):
                            if (side == 0 and pbv_buy[jp] > 0) or (side == 1 and pbv_sell[jp] > 0): continue
                            lv = -1.0
                            if PB_MODE[jp] == 2:
                                lv = -1e18 if side == 0 else 1e18
                                for q in range(1, nbar + 1):
                                    if side == 0: lv = max(lv, tf_h[o + kb - q])
                                    else: lv = min(lv, tf_l[o + kb - q])
                            else:
                                ev = 0.0 if side == 0 else 1e18
                                for ii in range(200):
                                    if kb - ii < 0: break
                                    v = (hi0[ti] if ii == 0 else tf_h[o + kb - ii]) if side == 0 else (lo0[ti] if ii == 0 else tf_l[o + kb - ii])
                                    if ii > nbar and kb - ii - nbar >= 0:
                                        best = -1; bv = -1e18 if side == 0 else 1e18
                                        for q in range(ii - nbar, ii + nbar + 1):
                                            w2 = (hi0[ti] if q == 0 else tf_h[o + kb - q]) if side == 0 else (lo0[ti] if q == 0 else tf_l[o + kb - q])
                                            if (side == 0 and w2 > bv) or (side == 1 and w2 < bv): bv = w2; best = q
                                        if best == ii and ((side == 0 and v > ev) or (side == 1 and v < ev)): lv = v; break
                                    ev = max(v, ev) if side == 0 else min(v, ev)
                            if side == 0 and lv > 0 and A <= lv - PB_DIST: pbv_buy[jp] = lv; pbv_bexp[jp] = exp
                            if side == 1 and lv > 0 and lv < 1e17 and B >= lv + PB_DIST: pbv_sell[jp] = lv; pbv_sexp[jp] = exp
                if pbv_buy[jp] > 0 and ts >= pbv_bexp[jp]: pbv_buy[jp] = 0
                if pbv_sell[jp] > 0 and ts >= pbv_sexp[jp]: pbv_sell[jp] = 0
                if pbv_buy[jp] > 0 and A >= pbv_buy[jp]: sig_dir[jp] = 1; pbv_buy[jp] = 0; any_sig = True
                elif pbv_sell[jp] > 0 and B <= pbv_sell[jp]: sig_dir[jp] = -1; pbv_sell[jp] = 0; any_sig = True
            # ManageAll
            minroll = (B_ROLL_MIN - (ts % 86400) // 60 + 1440) % 1440
            mtr = (ts % 86400) // 60; minroll = (B_ROLL_MIN - mtr) if mtr <= B_ROLL_MIN else (1440 - mtr + B_ROLL_MIN)
            for j in range(nord):
                if ord_out[j, F_ACT] != 1.0 or ord_out[j, F_MAG] < 2 or ord_out[j, F_TYPE] > 1: continue
                s = int(ord_out[j, F_MAG]) - 2; dirn = 1 if ord_out[j, F_TYPE] == 0 else -1
                op = ord_out[j, F_OPEN]; sl = ord_out[j, F_SL]; tp = ord_out[j, F_TP]; px = B if dirn > 0 else A
                why = 0
                if ts - ord_out[j, F_OT] // 1000 >= B_MAXHOLD_MIN * 60: why = R_HOLD
                elif minroll <= B_FLATMIN: why = R_ROLL
                elif sig_dir[s] == -dirn: why = R_OPP
                if why > 0:
                    if spread * 100 > 9000 and False: pass
                    lots = ord_out[j, F_LOTS]
                    pr = np.round(((px - op) if dirn > 0 else (op - px)) * lots, 2)
                    ord_out[j, F_ACT] = 2.0; ord_out[j, F_CT] = tm; ord_out[j, F_CP] = px; ord_out[j, F_PROF] = pr; ord_out[j, F_REASON] = why
                    balance += pr + ord_out[j, F_SWAP]; used_margin -= op / LEVER * lots; nops += 1
                    continue
                trig = PB_TRIG[s]; dist = PB_TRAIL[s]
                fav = (px - op) if dirn > 0 else (op - px)
                dist = max(dist, B_TRAILK * max(spread, cl_p90))
                if fav >= trig:
                    cand = px - dist if dirn > 0 else px + dist
                    sa = max(0.0, quant(slip_ring, min(slip_n, 50), 0.9, True))
                    if fav < B_TRIGK * (max(0.0, spread) + sa): cand = min(cand, op) if dirn > 0 else max(cand, op)
                    fld = max(B_LOCKMIN, B_LOCKSPRK * spread + sa + B_LOCKMIN); flp = op + fld if dirn > 0 else op - fld
                    inp = cand > op if dirn > 0 else cand < op
                    below = cand < flp if dirn > 0 else cand > flp
                    if inp and below:
                        room = (px - flp) if dirn > 0 else (flp - px)
                        cand = flp if room >= max(POINT, spread) else op
                    t2 = np.round(cand, 2); lots = ord_out[j, F_LOTS]
                    better = t2 > sl if dirn > 0 else (sl == 0 or t2 < sl)
                    netok = fixa == 0 or (((t2 - op) if dirn > 0 else (op - t2)) * lots + ord_out[j, F_SWAP]) >= POINT * lots
                    roomok = (px - t2 >= POINT) if dirn > 0 else (t2 - px >= POINT)
                    if better and netok and roomok and abs(t2 - sl) >= POINT / 2:
                        ord_out[j, F_NSL] = t2; ord_out[j, F_NSLT] = tm + lat_ms + 1; nops += 1
            # entries
            if any_sig:
                up = 0; dn = 0
                for jp in range(5):
                    if sig_dir[jp] > 0: up += 1
                    if sig_dir[jp] < 0: dn += 1
                if not (up > 0 and dn > 0):
                    for jp in range(5):
                        d = sig_dir[jp]
                        if d == 0: continue
                        sld = PB_SL[jp]; tpd = PB_TP[jp]; tfm = PB_TF[jp]
                        ok = True
                        if ts < day_block or ts < week_block or ts < pause_until or ts < dis_until[jp] or ts < cool_until[jp] or ts < eq_pause_until: ok = False
                        if ok and gate_peak > 0 and 100.0 * (gate_peak - gate_eq) / gate_peak >= B_EQSTOP:
                            eq_pause_until = ts + B_EQPAUSEH * 3600; gate_peak = gate_eq; ok = False
                        if ok and RG == 4 and not RG_unc: ok = False
                        ob = 0; os_ = 0; ost = 0; olots = 0.0; orisk = 0.0
                        for j in range(nord):
                            if ord_out[j, F_ACT] == 1.0 and ord_out[j, F_MAG] >= 2 and ord_out[j, F_TYPE] <= 1:
                                if ord_out[j, F_TYPE] == 0: ob += 1
                                else: os_ += 1
                                if ord_out[j, F_MAG] == 2 + jp: ost += 1
                                olots += ord_out[j, F_LOTS]
                                dd_ = (ord_out[j, F_OPEN] - ord_out[j, F_SL]) if ord_out[j, F_TYPE] == 0 else (ord_out[j, F_SL] - ord_out[j, F_OPEN])
                                if dd_ > 0 and gate_eq > 0: orisk += 100.0 * dd_ * ord_out[j, F_LOTS] / gate_eq
                        if ok and ob + os_ >= B_MAXPOS: ok = False
                        if ok and (ob if d > 0 else os_) >= B_MAXSAME: ok = False
                        if ok and ost >= 1: ok = False
                        di = 0 if d > 0 else 1
                        if ok and last_entry_bar[jp, di] > 0 and ts - last_entry_bar[jp, di] < B_REENTRY_BARS * tfm * 60: ok = False
                        if ok and orisk + B_RISK > B_MAXTOTRISK + 1e-9: ok = False
                        if ok:
                            a5 = atr5[bk[0]] if bk[0] >= 1 else 0.0
                            med = 0.0
                            nsp = min(spr_n, B_SPRWIN)
                            if nsp >= 20:
                                ws = np.sort(spr_ring[:nsp].copy()); med = ws[nsp // 2]
                            if spread > B_MAXSPREAD: ok = False
                            elif a5 > 0 and spread > B_MAXSPREADATR * a5: ok = False
                            elif med > 0 and spread > B_SPIKEMULT * med: ok = False
                            elif spread > B_SPRSTOPFRAC * sld: ok = False
                        if ok:
                            mm = (ts % 86400) // 60; dd2 = (mm - B_ROLL_MIN + 1440) % 1440
                            if dd2 < B_BREAKBUF + 10: ok = False
                            dow = (ts // 86400 + 4) % 7
                            if dow == 6 and mm < B_SATOPEN * 60 + B_BREAKBUF: ok = False
                            mr = (B_ROLL_MIN - mm) if mm <= B_ROLL_MIN else (1440 - mm + B_ROLL_MIN)
                            if mr < B_NOENTRY_MIN: ok = False
                            if tpd < B_MINRR * sld: ok = False
                        if not ok: continue
                        risk_usd = gate_eq * B_RISK / 100.0
                        lots = np.floor(risk_usd / sld / LOT_STEP + 1e-9) * LOT_STEP
                        lots = np.round(min(lots, B_MAXLOTS), 2)
                        if lots < 0.01: continue
                        px = A if d > 0 else B
                        need_m = used_margin + px / LEVER * lots
                        if need_m > 0 and 100.0 * equity / need_m < B_MINMARGINLVL: continue
                        if olots + lots > B_MAXTOTLOTS: continue
                        # ExecOpen: cap, SC1 spread cap, fill at Ask / Bid
                        nopen2 = 0
                        for j in range(nord):
                            if ord_out[j, F_ACT] == 1.0 and ord_out[j, F_TYPE] <= 1: nopen2 += 1
                        if nopen2 >= COMB_MAXOPEN: continue
                        if spread / POINT > SC_MAX_ENTRY_PTS: continue
                        if nord >= ord_out.shape[0]: continue
                        j = nord; nord += 1
                        ord_out[j, F_ACT] = 1.0; ord_out[j, F_TYPE] = 0 if d > 0 else 1; ord_out[j, F_MAG] = 2 + jp; ord_out[j, F_LOTS] = lots
                        ord_out[j, F_OPEN] = np.round(px + (slip[j] if d > 0 else -slip[j]), 2); ord_out[j, F_OT] = tm; ord_out[j, F_PLACED] = tm
                        ord_out[j, F_SL] = np.round(px - max(sld, POINT) if d > 0 else px + max(sld, POINT), 2)
                        ord_out[j, F_TP] = np.round(px + max(tpd, POINT) if d > 0 else px - max(tpd, POINT), 2)
                        ord_out[j, F_RISK] = risk_usd; ord_out[j, F_INITSL] = sld
                        used_margin += px / LEVER * lots
                        slip_ring[slip_n % 50] = 0.0; slip_n += 1
                        last_entry_bar[jp, di] = ts
                        nops += 2
        if nops > 0: ea_free = tm + nops * lat_ms + 1
    for j in range(nord):
        if ord_out[j, F_ACT] == 1.0:
            ord_out[j, F_ACT] = 0.0; ord_out[j, F_CT] = t_ms[min(i, n - 1)]; ord_out[j, F_REASON] = R_END
            if ord_out[j, F_TYPE] <= 1:
                buy = ord_out[j, F_TYPE] == 0; px = bid[min(i, n - 1)] if buy else ask[min(i, n - 1)]
                ord_out[j, F_CP] = px
                ord_out[j, F_PROF] = np.round(((px - ord_out[j, F_OPEN]) if buy else (ord_out[j, F_OPEN] - px)) * ord_out[j, F_LOTS], 2)
                balance += ord_out[j, F_PROF] + ord_out[j, F_SWAP]
    return nord, neq, balance
