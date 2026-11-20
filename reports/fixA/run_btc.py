"""Fix A test, BTC_Combined_SC 1.11: trail guard OFF ('before', = no COMB_TrailProfitOnly) vs ON (live setting) x zero vs live-like entry slippage, $513.44, Aug 14 -> Nov 15."""
import sys, json
import numpy as np, pandas as pd
sys.path.insert(0, '/home/user/ownbt')
import val_btc as VB, val_gold as V
import btc_engine_fx as E
VB.E = E
START, END, BAL, LAT, GAP = '2026-08-14', '2026-11-15', 513.44, 200, 250
P = VB.prep(['07', '08', '09', '10', '11'])
tm, b, a, tt, tf_first, th, tl, off, nn, atr5, reg = P
rng = np.random.default_rng(20261120)
SLIP = np.round(rng.uniform(0.40, 0.50, 300000), 2)
res = {}
for fixa in (0, 1):
    for sl in (0, 1):
        ords = np.zeros((300000, E.NF)); eq = np.zeros((3000000, 3)); lkf = np.zeros(300000)
        nord, neq, bf = E.run(tm, b, a, tt, tf_first, th, tl, off, nn, atr5, reg, V.ms(START), V.ms(END), BAL, LAT, GAP,
                              np.zeros(0, dtype=np.int64), np.zeros(0), np.zeros(0), ords, eq, np.array([1], dtype=np.int64), np.zeros(3),
                              np.zeros(2, dtype=np.int64), SLIP if sl else np.zeros(300000), fixa, lkf)
        o = pd.DataFrame(ords[:nord, :20], columns=['act', 'type', 'mag', 'lots', 'open', 'sl', 'tp', 'ot', 'exp', 'ct', 'cp', 'profit', 'comm', 'swap',
                                                   'reason', 'placed', 'nsl', 'nslt', 'risk', 'initsl'])
        o['lk'] = lkf[:nord]; o = o[o.type <= 1].copy(); o['net'] = o.profit + o.comm + o.swap; o['magic'] = o.mag.astype(int).map(E.MAGICS)
        o['close_time'] = pd.to_datetime(o.ct, unit='ms')
        e = pd.DataFrame(eq[:neq], columns=['t', 'balance', 'equity']); e['time'] = pd.to_datetime(e.t, unit='ms')
        pk = e.equity.cummax(); dd = ((pk - e.equity) / pk).max() * 100
        gp = o.net[o.net > 0].sum(); gl = -o.net[o.net <= 0].sum()
        tag = f"{'after' if fixa else 'before'}_{'slip' if sl else 'noslip'}"
        lk = o[(o.lk == 1) & (o.net < 0)]
        res[tag] = dict(trades=len(o), net=round(o.net.sum(), 2), end_balance=round(bf, 2), max_dd_pct=round(dd, 2), pf=round(gp / gl, 3) if gl else None,
                        win_pct=round((o.net > 0).mean() * 100, 1), loss_locked=int(len(lk)), loss_locked_net=round(lk.net.sum(), 2))
        print(tag, res[tag], flush=True)
        o.to_csv(f'fixA/btc_{tag}_trades.csv', index=False); e[['time', 'balance', 'equity']].iloc[::5].to_csv(f'fixA/btc_{tag}_equity.csv', index=False)
json.dump(res, open('fixA/btc_summary.json', 'w'), indent=1)
