# Fix A: trail stops never lock a loss vs the real fill

## What changed

**Gold, `experts/PortfolioBuilder_XAUUSD_v353/` (PortfolioBuilder v3.5.2 → v3.5.3):**
- New guard `TrailOK()`, the same rule as BTC's `COMB_TrailOK`. A trail SL move is allowed only if a close at the new SL is net positive:
  `(newSL − OrderOpenPrice()) × lots × contract + swap + commission ≥ 1 point × lots × contract`.
  For sells the price difference is mirrored.
- The guard is applied to every trail modify in the EA: S2 buy/sell, S3 buy/sell and S5 buy/sell (S5 is disabled live). When the guard refuses, the current SL stays.
- New inputs: `TrailProfitOnly=true` and `TrailMinNetPoints=1`. A live `.set` without these keys loads the defaults, so the guard is ON.
- Nothing else changed: signals, lots, SL/TP distances and every other input are untouched. The diff touches only the version string, 2 inputs, 1 helper and 6 conditions.
- RE (magic 597001) needed no change. Its VPS_BP lock already requires a net-positive lock from `OrderOpenPrice`.

**BTC, BTC_Combined_SC 1.11: no code change.** The guard already exists and is on live: `COMB_TrailProfitOnly=true`, `COMB_TrailMinNetPoints=1` (pre02.set). It covers module A trails and module B locks.

## Why the gold S2 locked a loss

`S2_TslPoints=85` is larger than `S2_TslTriggerPoints=40`. Once price is 0.40 past the fill, the SL trails 0.85 behind price, which can be up to 0.45 on the loss side of the fill.

This happens with or without slippage. Slippage only shifts the fill further away from where the stop lands. In the 20 Nov live trade #67961297 the sell filled at 3590.24, 1.25 worse than the order, and the trail put the SL at 3590.50.

## Test (own tick backtester)

**Setup:**
- Engine: line-by-line Python port of the live MQL4, validated earlier against live fills (46/46 gold, 16/16 BTC).
- Data: IC real ticks, Aug 14 → Nov 14 2026, the last date in the exported ticks. Ticks for Nov 15–20 are not exported, so the Nov 19–20 live days are not in the test.
- Account: $513.44, live lot sizing, latency 200 ms, EA tick gap 250 ms.
- Slippage, applied adversely to every entry (stop-order fills, and BTC module B market fills):
  - XAU: uniform 0.10–1.25;
  - BTC: uniform 40–50 points;
  - SL/TP exits fill at their level, with no exit slippage.

### XAUUSD, `fixA_gold.png`

| Run | Trades | Net USD | Max DD | PF | Loss-locked trades | Their net USD |
|---|---|---|---|---|---|---|
| Before, no slippage | 750 | +11,522.52 | 39.3 % | 1.257 | 41 | −2,669.18 |
| Before, live slippage | 737 | −534.39 | 103.1 % | 0.822 | 37 | −90.11 |
| After, no slippage | 750 | +14,773.90 | 45.7 % | 1.226 | 0 | 0.00 |
| After, live slippage | 736 | −530.08 | 102.6 % | 0.830 | 0 | 0.00 |

### BTCUSD, `fixA_btc.png`

"Before" is the guard switched off; "after" is the guard on, which is the live setting.

| Run | Trades | Net USD | Max DD | PF | Loss-locked trades | Their net USD |
|---|---|---|---|---|---|---|
| Guard off, no slippage | 305 | +125.63 | 7.2 % | 1.370 | 46 | −17.51 |
| Guard off, live slippage | 305 | +119.09 | 7.4 % | 1.350 | 49 | −18.20 |
| Guard on, no slippage | 299 | +164.93 | 6.6 % | 1.433 | 0 | 0.00 |
| Guard on, live slippage | 299 | +153.70 | 6.8 % | 1.396 | 0 | 0.00 |

## Reading the results

- **Gold without slippage:** the fix adds +3,251 net (+28 %) and removes all 41 loss-locked trades. Max DD rises from 39.3 % to 45.7 %, and PF falls from 1.257 to 1.226.
- **Gold with live-like slippage:** both versions lose the whole account. The fix does not change that (−534 vs −530). In the slipped runs, S2 nets −406/−413 and S3 nets −125/−119.

  At these slippage levels the gold edge is gone. A random 0.10–1.25 per entry averages 0.675. S3 trails at 0.15 and S2's stop is 1.00, so that average cost exceeds the edge.
- **BTC:** the guard is worth +39 net without slippage and +35 with slippage, and it lowers DD. BTC slippage costs only 6–11 USD over 3 months.
- **Caveat:** every entry is slipped in these runs. Live showed 6 of 7 entries slipping on 19 Nov.
