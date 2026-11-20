"""BTC validation on live Nov 8-14 (shared account with the gold EA path from the calibrated gold run)."""
import sys
import numpy as np, pandas as pd, pyarrow.parquet as pq
sys.path.insert(0, '/home/user/ownbt')
import btc_engine as E, val_gold as V

D = '/home/user/ownbt/data'
RSN = {1: 'sl', 2: 'tp', 3: 'exp', 4: 'del', 5: 'roll', 6: 'hold', 7: 'end', 8: 'opp', 9: 'capdel'}


def prep(months):
    import gc
    fs = [f'{D}/ticks/BTCUSD_2026-{m}.parquet' for m in months]
    N = sum(pq.ParquetFile(f).metadata.num_rows for f in fs)
    tm = np.empty(N, np.int64); b = np.empty(N); a = np.empty(N); p = 0
    for f in fs:
        tb = pq.read_table(f, columns=['time_msc', 'bid', 'ask']); k = tb.num_rows
        tm[p:p + k] = tb.column(0).to_numpy(); b[p:p + k] = tb.column(1).to_numpy(); a[p:p + k] = tb.column(2).to_numpy(); p += k
        del tb; gc.collect()
    bars = [E.build_tf(tm, b, int(x)) for x in E.TFS]
    off = np.cumsum([0] + [len(x['t']) for x in bars[:-1]]).astype(np.int64); nn = np.array([len(x['t']) for x in bars], dtype=np.int64)
    cat = lambda key: np.concatenate([x[key] for x in bars])
    m5 = bars[0]; atr5 = E.atr_mt4(m5['h'], m5['l'], m5['c'], 14)
    # ATR(M5,14,1) relative to bar0 k -> atr5[k-1]
    atr5s = np.r_[0.0, atr5[:-1]]
    reg = E.regime_inputs(bars[3])
    return tm, b, a, cat('t'), cat('first'), cat('h'), cat('l'), off, nn, atr5s, reg


def run(P, start, end, bal, lat, gap, ext=None, modB=1, seed=(0.0, 0.0, 0.0), offline=(0, 0)):
    tm, b, a, tt, tf_first, th, tl, off, nn, atr5, reg = P
    ords = np.zeros((300000, E.NF)); eq = np.zeros((3000000, 3))
    if ext is None: et = np.zeros(0, dtype=np.int64); eb = np.zeros(0); ee = np.zeros(0)
    else: et, eb, ee = ext
    nord, neq, bf = E.run(tm, b, a, tt, tf_first, th, tl, off, nn, atr5, reg, V.ms(start), V.ms(end), bal, lat, gap, et, eb, ee, ords, eq,
                          np.array([modB], dtype=np.int64), np.array(seed, dtype=np.float64),
                          np.array([V.ms(offline[0]) if offline[0] else 0, V.ms(offline[1]) if offline[1] else 0], dtype=np.int64))
    o = pd.DataFrame(ords[:nord], columns=['act', 'type', 'mag', 'lots', 'open', 'sl', 'tp', 'ot', 'exp', 'ct', 'cp', 'profit', 'comm', 'swap',
                                           'reason', 'placed', 'nsl', 'nslt', 'risk', 'initsl'])
    o = o[o.type <= 1].copy()
    o['magic'] = o.mag.astype(int).map(E.MAGICS); o['side'] = np.where(o.type == 0, 'buy', 'sell'); o['why'] = o.reason.map(RSN)
    o['open_time'] = pd.to_datetime(o.ot, unit='ms'); o['close_time'] = pd.to_datetime(o.ct, unit='ms'); o['net'] = o.profit + o.comm + o.swap
    e = pd.DataFrame(eq[:neq], columns=['t', 'balance', 'equity']); e['time'] = pd.to_datetime(e.t, unit='ms')
    return o.reset_index(drop=True), e, bf


def gold_ext(gold_eq, start_bal):
    """gold EA contribution (balance and equity minus the start balance), per minute"""
    return (gold_eq.t.values.astype(np.int64), (gold_eq.balance - start_bal).values, (gold_eq.equity - start_bal).values)


if __name__ == '__main__':
    L = V.live_trades(); btc = L[L.symbol == 'BTCUSD']; gold = L[L.symbol == 'XAUUSD']
    PG = V.prep(['10', '11'])
    # gold alone (no BTC in its balance) for the ext path, then BTC on the shared account
    og, eg, _ = V.run(PG, '2026-11-08', '2026-11-15', 2128.88, 200, 250, reloads=('2026-11-10 08:39:40', '2026-11-11 22:05:47', '2026-11-14 06:41:46'),
                      offline=('2026-11-14 00:21:22', '2026-11-14 06:41:46'))
    del PG
    PB = prep(['10', '11'])
    for lat, gap, seed in [(200, 250, (0.0, 0.0, 0.0)), (200, 250, (310.0, 2048.10, 2048.10))]:
        for modB in [1]:
            o, e, bf = run(PB, '2026-11-08', '2026-11-15', 2128.88, lat, gap, ext=gold_ext(eg, 2128.88), modB=modB, seed=seed,
                           offline=('2026-11-14 00:21:22', '2026-11-14 06:41:46'))
            m, ub = V.match(btc, o)
            mm = m.dropna(subset=['bt_open'])
            print(dict(lat=lat, gap=gap, seed=seed, bt_trades=len(o), by_magic=o.magic.value_counts().to_dict(), matched=len(mm), live=len(btc), bt_only=len(ub),
                       live_net=round(btc.net.sum(), 2), bt_net=round(o.net.sum(), 2), matched_live=round(mm.live_net.sum(), 2), matched_bt=round(mm.bt_net.sum(), 2)))
            if seed[0] > 0:
                pd.set_option('display.width', 250)
                print(m[['magic', 'side', 'live_open', 'bt_open', 'live_px', 'bt_px', 'live_cp', 'bt_cp', 'live_why', 'bt_why', 'live_lots', 'bt_lots', 'live_net', 'bt_net']].to_string())
                print(ub[['magic', 'side', 'open_time', 'open', 'cp', 'why', 'lots', 'net']].to_string())
