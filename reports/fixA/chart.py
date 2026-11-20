import json, sys, pandas as pd, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
sym = sys.argv[1]; S = json.load(open(f'{sym}_summary.json'))
lab = {'before_noslip': 'before fix, no slippage', 'before_slip': 'before fix, live slippage', 'after_noslip': 'after fix, no slippage', 'after_slip': 'after fix, live slippage'}
sty = {'before_noslip': ('#1c7ed6', '-'), 'after_noslip': ('#2f9e44', '-'), 'before_slip': ('#1c7ed6', ':'), 'after_slip': ('#2f9e44', ':')}
fig, ax = plt.subplots(figsize=(13, 7.5), dpi=110)
for t in lab:
    e = pd.read_csv(f'{sym}_{t}_equity.csv', parse_dates=['time']); c, ls = sty[t]
    ax.plot(e.time, e.equity, color=c, ls=ls, lw=1.4, label=lab[t])
ax.axhline(513.44, color='#888', lw=.8); ax.set_yscale('symlog', linthresh=100); ax.grid(alpha=.3, which='both'); ax.set_ylabel('equity, USD (symlog scale)'); ax.legend(loc='upper left', fontsize=9)
name = 'XAUUSD PortfolioBuilder v3.5.2 -> v3.5.3' if sym == 'gold' else 'BTCUSD BTC_Combined_SC 1.11 (guard off = before, on = live)'
slip = 'XAU entry slippage 0.10-1.25 uniform' if sym == 'gold' else 'BTC entry slippage 40-50 pts uniform'
ax.set_title(f'Fix A, {name}: $513.44, live lot sizing, Aug 14 -> Nov 14 2026, own tick backtester; {slip}', fontsize=10, loc='left')
rows = [[lab[t], S[t]['trades'], f"{S[t]['net']:,.2f}", f"{S[t]['max_dd_pct']:.1f} %", S[t]['pf'], S[t]['loss_locked'], f"{S[t]['loss_locked_net']:,.2f}"] for t in lab]
tb = plt.table(cellText=rows, colLabels=['run', 'trades', 'net USD', 'max DD', 'PF', 'loss-locked trades', 'their net USD'], loc='bottom', bbox=[0, -0.42, 1, 0.3], cellLoc='center')
tb.auto_set_font_size(False); tb.set_fontsize(9); plt.subplots_adjust(bottom=0.33, top=0.94, left=0.07, right=0.98)
plt.savefig(f'fixA_{sym}.png'); print(f'fixA_{sym}.png')
pd.DataFrame(rows, columns=['run', 'trades', 'net_usd', 'max_dd', 'pf', 'loss_locked_trades', 'loss_locked_net_usd']).to_csv(f'fixA_{sym}_table.csv', index=False)
