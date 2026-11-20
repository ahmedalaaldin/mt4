"""Fix A test, gold PB v3.5.2 (S2/S3 trails, RE/BP): before vs after, zero vs live-like entry slippage, $513.44, Aug 14 -> Nov 14 2026."""
import sys, json
import numpy as np, pandas as pd
sys.path.insert(0, '/home/user/ownbt')
import val_gold as V
import gold_engine_fx2 as G
V.G = G
START, END, BAL, LAT, GAP = '2026-08-14', '2026-11-14', 513.44, 200, 250
P = V.prep(['07', '08', '09', '10', '11'])
tm, b, a, bt, bf, h, l, ind = P
rng = np.random.default_rng(20261120)
SLIP = np.round(rng.uniform(0.10, 1.25, 200000), 2)
MAG = {0: 591002, 1: 591003, 2: 597001}
res = {}
for fixa in (0, 1):
    for sl in (0, 1):
        ords = np.zeros((200000, G.NF)); eq = np.zeros((2000000, 3)); lkf = np.zeros(200000)
        slip = SLIP if sl else np.zeros(200000)
        nord, neq, balf = G.run(tm, b, a, bt, bf, h, l, *ind, V.ms(START), V.ms(END), BAL, LAT, GAP, 0, 0, 0, np.zeros((0, G.NF)),
                                np.zeros(0, dtype=np.int64), 0, 0, np.zeros(0, dtype=np.int64), np.zeros(0), ords, eq, slip, fixa, lkf)
        o = pd.DataFrame(ords[:nord], columns=['act', 'type', 'mag', 'lots', 'open', 'sl', 'tp', 'ot', 'exp', 'ct', 'cp', 'profit', 'comm', 'swap', 'reason', 'placed', 'nsl', 'nslt'])
        o['lk'] = lkf[:nord]; o = o[o.type <= 1].copy(); o['net'] = o.profit + o.comm + o.swap; o['magic'] = o.mag.map(MAG)
        o['close_time'] = pd.to_datetime(o.ct, unit='ms')
        e = pd.DataFrame(eq[:neq], columns=['t', 'balance', 'equity']); e['time'] = pd.to_datetime(e.t, unit='ms')
        pk = e.equity.cummax(); dd = ((pk - e.equity) / pk).max() * 100
        gp = o.net[o.net > 0].sum(); gl = -o.net[o.net <= 0].sum()
        tag = f"{'after' if fixa else 'before'}_{'slip' if sl else 'noslip'}"
        lk = o[(o.lk == 1) & (o.net < 0)]
        res[tag] = dict(trades=len(o), net=round(o.net.sum(), 2), end_balance=round(balf, 2), max_dd_pct=round(dd, 2), pf=round(gp / gl, 3) if gl else None,
                        win_pct=round((o.net > 0).mean() * 100, 1), loss_locked=int(len(lk)), loss_locked_net=round(lk.net.sum(), 2),
                        s2=dict(trades=int((o.magic == 591002).sum()), net=round(o[o.magic == 591002].net.sum(), 2)))
        print(tag, res[tag], flush=True)
        o.to_csv(f'fixA/gold_{tag}_trades.csv', index=False); e[['time', 'balance', 'equity']].iloc[::5].to_csv(f'fixA/gold_{tag}_equity.csv', index=False)
json.dump(res, open('fixA/gold_summary.json', 'w'), indent=1)
