"""Validate the gold engine on the live Nov 8-14 window: same start balance, live reload/offline times, BTC live P&L in the
shared balance, then match every live gold trade."""
import sys, json
import numpy as np, pandas as pd, pyarrow.parquet as pq
sys.path.insert(0, '/home/user/ownbt')
import gold_engine as G

D = '/home/user/ownbt/data'
MAG = {0: 591002, 1: 591003, 2: 597001}
RSN = {1: 'sl', 2: 'tp', 3: 'exp', 4: 'del', 5: 'roll', 6: 'hold', 7: 'end'}


def ms(s): return int(pd.Timestamp(s).value // 10**6)


def load(months):
    t = pd.concat([pq.read_table(f'{D}/ticks/XAUUSD_2026-{m}.parquet', columns=['time_msc', 'bid', 'ask']).to_pandas() for m in months])
    return t.time_msc.values.astype(np.int64), t.bid.values.astype(np.float64), t.ask.values.astype(np.float64)


def prep(months):
    tm, b, a = load(months)
    bt, bf, o, h, l, c = G.build_bars(tm, b)
    ind = G.re_indicators(o, h, l, c)
    return tm, b, a, bt, bf, h, l, ind


def run(prepd, start, end, bal, lat, gap=0, reloads=(), _x=None, **kw):
    return _run(prepd, start, end, bal, lat, gap, kw.get('reloads', ()), kw.get('offline', (0, 0)), kw.get('ext'),
                kw.get('srv_gap', 0), kw.get('warm', 0), kw.get('init', None), kw.get('re_from', 0))


def _run(prepd, start, end, bal, lat, gap, reloads=(), offline=(0, 0), ext=None, srv_gap=0, warm=0, init=None, re_from=0):
    tm, b, a, bt, bf, h, l, ind = prepd
    ords = np.zeros((200000, G.NF)); eq = np.zeros((2000000, 3))
    ext_ms = np.array([e[0] for e in ext] if ext else [], dtype=np.int64)
    ext_amt = np.array([e[1] for e in ext] if ext else [], dtype=np.float64)
    nord, neq, balf = G.run(tm, b, a, bt, bf, h, l, *ind, ms(start), ms(end), bal, lat, gap, srv_gap, warm, (ms(re_from) if re_from else 0), init if init is not None else np.zeros((0, G.NF)),
                            np.array([ms(x) for x in reloads], dtype=np.int64),
                            ms(offline[0]) if offline[0] else 0, ms(offline[1]) if offline[1] else 0, ext_ms, ext_amt, ords, eq)
    o = pd.DataFrame(ords[:nord], columns=['act', 'type', 'mag', 'lots', 'open', 'sl', 'tp', 'ot', 'exp', 'ct', 'cp', 'profit', 'comm', 'swap', 'reason', 'placed', 'nsl', 'nslt'])
    o = o[o.type <= 1].copy()
    o['magic'] = o.mag.map(MAG); o['side'] = np.where(o.type == 0, 'buy', 'sell'); o['why'] = o.reason.map(RSN)
    o['open_time'] = pd.to_datetime(o.ot, unit='ms'); o['close_time'] = pd.to_datetime(o.ct, unit='ms')
    o['net'] = o.profit + o.comm + o.swap
    e = pd.DataFrame(eq[:neq], columns=['t', 'balance', 'equity']); e['time'] = pd.to_datetime(e.t, unit='ms')
    return o.reset_index(drop=True), e, balf


def match(live, bt, tol_s=600):
    live = live.copy(); bt = bt.copy(); bt['used'] = False; rows = []
    for _, r in live.iterrows():
        c = bt[(~bt.used) & (bt.magic == r.magic) & (bt.side == r.type)]
        if len(c):
            dt = (c.open_time - r.ot).abs().dt.total_seconds()
            j = dt.idxmin()
            if dt[j] <= tol_s:
                bt.loc[j, 'used'] = True; x = bt.loc[j]
                rows.append(dict(magic=r.magic, side=r.type, live_open=r.ot, bt_open=x.open_time, dt_s=dt[j], live_px=r.open_price, bt_px=x.open,
                                 live_close=r.ct, bt_close=x.close_time, live_cp=r.close_price, bt_cp=x.cp, live_why=r.close_reason, bt_why=x.why,
                                 live_lots=r.lots, bt_lots=x.lots, live_net=r.net, bt_net=x.net))
                continue
        rows.append(dict(magic=r.magic, side=r.type, live_open=r.ot, live_px=r.open_price, live_net=r.net, live_why=r.close_reason, live_lots=r.lots))
    return pd.DataFrame(rows), bt[~bt.used]


def live_trades():
    L = pd.read_csv(f'{D}/vps-live-20261108-20261114/trades_closed.csv')
    L['ot'] = pd.to_datetime(L.open_time, format='%Y.%m.%d %H:%M:%S'); L['ct'] = pd.to_datetime(L.close_time, format='%Y.%m.%d %H:%M:%S')
    L['net'] = L.profit + L.commission + L.swap
    return L


if __name__ == '__main__':
    L = live_trades()
    gold = L[L.symbol == 'XAUUSD']; btc = L[L.symbol == 'BTCUSD']
    ext = [(ms(t), n) for t, n in zip(btc.ct, btc.net)]
    P = prep(['10', '11'])
    res = []
    grid = [(lat, gap) for lat in [0, 100, 300] for gap in [0, 50, 100, 200, 400, 800, 1500]]
    for lat, gap in grid:
        o, e, bf = run(P, '2026-11-08', '2026-11-15', 2128.88, lat, gap,
                       reloads=('2026-11-10 08:39:40', '2026-11-11 22:05:47', '2026-11-14 06:41:46'),
                       offline=('2026-11-14 00:21:22', '2026-11-14 06:41:46'), ext=ext)
        m, ub = match(gold, o)
        mm = m.dropna(subset=['bt_open'])
        res.append(dict(lat=lat, gap=gap, bt_trades=len(o), matched=len(mm), bt_only=len(ub), live_net=round(gold.net.sum(), 2), bt_net=round(o.net.sum(), 2),
                        matched_live=round(mm.live_net.sum(), 2), matched_bt=round(mm.bt_net.sum(), 2),
                        reason_agree=round((mm.live_why == mm.bt_why).mean() * 100, 1), exit_px_mae=round((mm.live_cp - mm.bt_cp).abs().mean(), 3)))
        print(res[-1], flush=True)
        if (lat, gap) == (100, 400):
            m.to_csv('/home/user/ownbt/val_gold_matched_lat100.csv', index=False); ub.to_csv('/home/user/ownbt/val_gold_btonly_lat100.csv', index=False)
    pd.DataFrame(res).to_csv('/home/user/ownbt/val_gold_latency.csv', index=False)


def live_init_gold():
    """pendings alive at Nov 8 00:00 on the live account (from the journal): S3 buy stop 4078.57 / sell stop 4053.83, 0.21 lots"""
    rows = []
    for ty, px, sl, tp in [(G.OP_BUYSTOP, 4078.57, 4073.57, 4081.57), (G.OP_SELLSTOP, 4053.83, 4058.83, 4050.83)]:
        r = np.zeros(G.NF); r[G.F_ACT] = 1; r[G.F_TYPE] = ty; r[G.F_MAG] = G.M_S3; r[G.F_LOTS] = 0.21; r[G.F_OPEN] = px; r[G.F_SL] = sl; r[G.F_TP] = tp
        rows.append(r)
    return np.array(rows)
