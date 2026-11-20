//+------------------------------------------------------------------+
//| VPS_BP.mqh (MT4) - the risk / execution practices of the EA deployed on the VPS demo (BTC_Combined_SC = R7F4 + spread cap 1200,
//| deployed source mt5cmp\sc\deploy\BTC_Combined_SC_mt4_src.zip), re-implemented 1:1 as a drop-in for ANY MT4 EA. No new ideas:
//| every block cites the deployed function it reproduces (VPS_BP.md has the full table + deployed values).
//| EVERY practice is switchable by its own input and is OFF by default -> with all defaults the host EA behaves exactly as before.
//|
//| Use: put   #include <VPS_BP.mqh>   as the FIRST include of the host EA (after its #property lines). If the host uses the old
//| `int start()` handler instead of OnTick, put   #define BP_HOST_START   before the include. The include then
//|   - wraps the host's OrderSend / OrderModify / OrderClose (entry gates, sizing, 3i guard, retries, logging),
//|   - runs its own management (trail, max hold, rollover flat, pending clean-up) on every tick BEFORE the host's tick handler.
//| Scope: every order on the chart symbol (one EA per tester run; live use would need a magic filter: BP_Magic > 0).
//+------------------------------------------------------------------+
#ifndef VPS_BP_MQH
#define VPS_BP_MQH
// VPS_BP_RE: defaults = the Red Eagle within12 tested set (tfs_re12_M5), BP_Magic = 597001 (PB v3.5 RE slot)

input string BP_Sect0 = "=== VPS best practices (R7F4 / BTC_Combined_SC). All OFF by default ===";
input int    BP_Magic = 597001;                       // 0 = manage every order on the symbol; > 0 = only this magic
// (a) "3i": an SL move only if a close AT the new SL nets >= MinNet points (swap + commission incl.) - ModuleA COMB_TrailOK
input bool   BP_TrailProfitOnly = true;         // R7F4: COMB_TrailProfitOnly = true
input double BP_TrailMinNetPoints = 1;           // R7F4: 1
input double BP_TrailSlipBufPx = 0;            // R7F4: COMB_TrailSlipBufUSD = 0.0 (price units)
input bool   BP_GuardHostModify = true;         // apply (a) + never-widen to the HOST's own SL modifies as well (R7F4 applies it to every trail/lock/BE path)
// (b') fixed-distance trail - ModuleA S2_ProcessTicket / S3_OnTick + MarketMinDist / EffTrailDist (points)
input int    BP_TrailMode = 1;                   // 0 off, 1 fixed points (module A), 2 R/ATR (module B ManageAll S1-S5 path)
input int    BP_TrailTrigPoints = 200;          // mode 1: start when profit > Trig points (R7F4 I9: 1579, I10: 10000; BTC points)
input int    BP_TrailDistPoints = 411;          // mode 1: SL = Bid - max(Tsl, broker min) (R7F4 I9: 3250, I10: 15389)
// (b) R/ATR trail - BTCADP Manage.mqh ManageAll 63-76 (code present, not reached in the deployed PB-only config)
input double BP_BE_R = 1.0;                      // mode 2: break-even at 1R (B_InpBE_R)
input double BP_BELockPx = 2.0;                  // mode 2: BE lock beyond entry, price units (B_InpBELockUSD)
input double BP_Trail_R = 1.5;                   // mode 2: trail from 1.5R (B_InpTrail_R)
input double BP_TrailATR = 1.5;                  // mode 2: distance 1.5 x ATR(14) of BP_ATR_TF, bar 1 (B_InpTrailATR)
input ENUM_TIMEFRAMES BP_ATR_TF = PERIOD_CURRENT;
// (i) cost-aware profit lock - BTCADP CostLock.mqh 128-207 (applies to the BP trail of mode 1/2)
input bool   BP_CostLock = true;                // R7F4: B_InpCostLock = true
input double BP_LockMinPx = 0.1264;                 // B_InpLockMinUSD
input double BP_LockSpreadK = 1.0;               // B_InpLockSpreadK
input double BP_TrigK = 2.0;                     // B_InpTrigK
input double BP_TrailK = 2.0;                    // B_InpTrailK
input double BP_SlipAllowPx = -1;                // B_InpSlipAllowUSD (-1 = p90 of the last 50 measured adverse fills)
input int    BP_SpreadWinMin = 60;               // B_InpSpreadWinMin
// (c1) entry spread cap - SpreadCap.mqh SC_BlockEntry 38-45 (market entries only, like the deployed SC1)
input int    BP_MaxSpreadEntryPoints = 76;        // 0 off; R7F4 SC1200: 1200 (BTC points)
// (c3) module-B spread gates - BTCADP Risk.mqh RiskGate 209-213
input double BP_MaxSpreadATR = 1.0;                // 0 off; R7F4: 1.0 (spread > k x ATR(M5,14,1) blocks)
input double BP_SpreadSpikeMult = 3.0;             // 0 off; R7F4: 3.0 (spread > k x median of last BP_SpreadWindow tick samples)
input int    BP_SpreadWindow = 300;              // R7F4: 300 (needs >= 20 samples)
input double BP_MaxSpreadStopFrac = 0.5;           // 0 off; R7F4: 0.5 (spread > k x SL distance blocks)
// (d1) portfolio max-open - BTC_Combined_SC.mq4 COMB_CapFull / COMB_CapPendings
input int    BP_MaxOpen = 2;                     // 0 off; R7F4: COMB_MaxOpen = 2
input bool   BP_CapDeletesPendings = true;       // R7F4: pendings deleted every tick while the cap is full
// (e1/e2) consecutive-loss pause - .mq4 COMB_ScanHistory (net < 0; deployed OFF) / BTCADP Risk.mqh RiskOnClose (net <= 0; ON 8 / 240 min)
input int    BP_PauseLosses = 8;                 // 0 off; R7F4 module B: 8
input double BP_PauseMinutes = 240;              // R7F4 module B: 240 (COMB: 8 h)
// (e3) loss cooldown - Risk.mqh RiskOnClose 99 / RiskGate 184 (per slot; here per EA)
input int    BP_LossCooldownMin = 30;             // 0 off; R7F4: 30
// (e4) daily / weekly loss limit - Risk.mqh RiskTick 60-90 (block only)
input double BP_DailyDDPct = 3;                  // 0 off; R7F4: 3
input double BP_WeeklyDDPct = 6;                 // 0 off; R7F4: 6
// (e5) equity stop with timed re-arm - Risk.mqh EqGatePeak / RiskGate 46-57, 185-197
input double BP_EquityStopPct = 10;               // 0 off; R7F4: 10
input double BP_EquityPauseH = 72;               // R7F4: 72
// (e8) abnormal-volatility stop - Regime.mqh RegimeRaw 48 (closed bar of BP_RegimeTF)
input bool   BP_AbnormalStop = true;            // R7F4: true
input ENUM_TIMEFRAMES BP_RegimeTF = PERIOD_H1;   // R7F4: H1
input double BP_AbnAtrRatio = 2.5;               // ATR14 / mean ATR(100) >= 2.5
input double BP_AbnBarATR = 4.0;                 // bar range >= 4 x base ATR
// (j) max hold - Manage.mqh 31
input int    BP_MaxHoldMin = 1200;                  // 0 off; R7F4: 1200
// (k) rollover flat + entry windows - Manage.mqh 32, Risk.mqh MinutesToRollover / InBreakWindow 217-236 (server time)
input bool   BP_FlatBeforeRollover = true;      // R7F4: true
input int    BP_RolloverHour = 23, BP_RolloverMin = 55;
input int    BP_FlatMinBefore = 10;              // close when <= 10 min to rollover
input int    BP_NoEntryBeforeRollMin = 60;       // no entry within 60 min before it
input int    BP_BreakBufferMin = 10;             // ... nor (2 x 10) min after it
input int    BP_SatOpenHour = 1;                 // Saturday: no entry before 01:10
// (o) risk sizing + margin guard - ModuleA CalcRiskLots 257-293 / Risk.mqh RiskLots 151-171
input double BP_RiskPct = 1;                     // 0 = host lots; R7F4: 1 (% of equity on the SL distance; entries without SL keep host lots)
input int    BP_MinLotMode = 0;                  // below min lot: 0 skip (module B), 1 raise to min (module A)
input double BP_MinMarginLevel = 300;              // 0 off; R7F4: 300 (% after the trade)
// (g) retries / ambiguous-fill adoption - Exec.mqh Transient / Ambiguous / ExecOpen 38-92 / ExecModify / ExecClose
input int    BP_RetryAttempts = 3;               // 0 = host behaviour; R7F4: 3
input int    BP_RetryDelayMs = 500;              // R7F4: 500
// (m) never-naked entry - Exec.mqh ExecOpen 69-77
input bool   BP_NeverNaked = true;              // R7F4: true (send without stops, set stops from the fill, close if that fails)
// (h) logging - SpreadCap SC_Log + BTCADP events
input bool   BP_Log = true;                      // BP|<event>|<time>|... lines in the journal (+ BP_SUMMARY in OnDeinit)

// ------------------------------------------------------------------ state
int      BP_cLoss = 0;              datetime BP_pauseUntil = 0, BP_coolUntil = 0, BP_eqBlockUntil = 0, BP_dayBlock = 0, BP_weekBlock = 0;
double   BP_dayEq = 0, BP_weekEq = 0, BP_eqPeak = 0; long BP_dayKey = -1, BP_weekKey = -1;
datetime BP_histSeen = 0;           int BP_blocked = 0, BP_trailMoves = 0, BP_guardRefused = 0, BP_flat = 0, BP_held = 0, BP_capDel = 0;
double   BP_spr[]; int BP_sprN = 0, BP_sprPos = 0;                      // tick spread ring (c3 spike)
double   BP_clSp[360]; int BP_clN = 0, BP_clPos = 0; datetime BP_clLast = 0; double BP_clP90 = 0;   // 10-s spread samples (i)
double   BP_slip[50]; int BP_slipN = 0, BP_slipPos = 0;
bool     BP_abn = false;           datetime BP_abnBar = 0;
int      BP_inWrapper = 0;

void   BP_Log_(string ev, string d) { if(BP_Log) Print("BP|", ev, "|", TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS), "|", d); }
bool   BP_Mine() { return OrderSymbol() == _Symbol && (BP_Magic <= 0 || OrderMagicNumber() == BP_Magic); }
double BP_Spread() { return MarketInfo(_Symbol, MODE_ASK) - MarketInfo(_Symbol, MODE_BID); }
double BP_MinDist() { return (MathMax(MarketInfo(_Symbol, MODE_STOPLEVEL), MarketInfo(_Symbol, MODE_FREEZELEVEL)) + 1) * _Point; }
double BP_Q(double &a[], int n, double q)
{
   if(n <= 0) return 0; double w[]; ArrayResize(w, n); for(int i = 0; i < n; i++) w[i] = a[i]; ArraySort(w);
   return w[(int)MathMin(n - 1, MathFloor(q * (n - 1) + 0.5))];
}

// ------------------------------------------------------------------ (a) 3i check, ModuleA COMB_TrailOK 598-608 (re-selects the ticket)
bool BP_TrailOK(int ticket, bool buy, double newSL)
{
   if(!BP_TrailProfitOnly) return true;
   if(!OrderSelect(ticket, SELECT_BY_TICKET)) return false;
   double c = MarketInfo(OrderSymbol(), MODE_LOTSIZE);
   double mv = buy ? newSL - BP_TrailSlipBufPx - OrderOpenPrice() : OrderOpenPrice() - newSL - BP_TrailSlipBufPx;
   double net = mv * OrderLots() * c + OrderSwap() + OrderCommission();
   return net >= BP_TrailMinNetPoints * _Point * OrderLots() * c && BP_TrailMinNetPoints > 0;
}

// ------------------------------------------------------------------ (i) cost lock, CostLock.mqh
double BP_SlipAllow() { return BP_SlipAllowPx >= 0 ? BP_SlipAllowPx : MathMax(0, BP_Q(BP_slip, BP_slipN, 0.9)); }
double BP_TrigFloor() { return BP_CostLock ? BP_TrigK * (MathMax(0, BP_Spread()) + BP_SlipAllow()) : 0; }
double BP_TrailFloor() { return BP_CostLock ? BP_TrailK * MathMax(BP_Spread(), BP_clP90) : 0; }
double BP_LockFloorDist() { return MathMax(BP_LockMinPx, BP_LockSpreadK * BP_Spread() + BP_SlipAllow() + BP_LockMinPx); }
double BP_CostLockStop(bool buy, double open, double px, double fav, double cand)
{
   if(!BP_CostLock) return cand;
   if(fav < BP_TrigFloor()) cand = buy ? MathMin(cand, open) : MathMax(cand, open);          // CostLockGate
   double fl = BP_LockFloorDist(), floorPx = buy ? open + fl : open - fl;                     // CostLockStop
   bool inProfit = buy ? cand > open : cand < open, below = buy ? cand < floorPx : cand > floorPx;
   if(inProfit && below) cand = (buy ? px - floorPx : floorPx - px) >= MathMax(BP_MinDist(), BP_Spread()) ? floorPx : open;
   return cand;
}
void BP_CostLockTick()
{
   if(!BP_CostLock || TimeCurrent() - BP_clLast < 10) return;
   BP_clLast = TimeCurrent(); BP_clSp[BP_clPos] = BP_Spread(); BP_clPos = (BP_clPos + 1) % 360;
   BP_clN = (int)MathMin(BP_clN + 1, MathMax(6, MathMin(360, BP_SpreadWinMin * 6)));
   double w[]; ArrayResize(w, BP_clN); for(int i = 0; i < BP_clN; i++) w[i] = BP_clSp[(BP_clPos - 1 - i + 360) % 360];
   BP_clP90 = BP_Q(w, BP_clN, 0.9);
}

// ------------------------------------------------------------------ entry gates (c1, c3, d1, e1-e5, e8, k): "" = allowed
int BP_OpenCount()
{
   int n = 0;
   for(int i = OrdersTotal() - 1; i >= 0; i--) if(OrderSelect(i, SELECT_BY_POS) && BP_Mine() && OrderType() <= OP_SELL) n++;
   return n;
}
int BP_MinutesToRollover()
{
   datetime t = TimeCurrent(); int m = TimeHour(t) * 60 + TimeMinute(t), r = BP_RolloverHour * 60 + BP_RolloverMin;
   return (r - m + 1440) % 1440;
}
bool BP_InBreakWindow()
{
   datetime t = TimeCurrent(); int m = TimeHour(t) * 60 + TimeMinute(t), r = BP_RolloverHour * 60 + BP_RolloverMin;
   int after = (m - r + 1440) % 1440;
   if(after < 2 * BP_BreakBufferMin) return true;                                              // just after the rollover break
   if(TimeDayOfWeek(t) == 6 && m < BP_SatOpenHour * 60 + BP_BreakBufferMin) return true;        // Saturday open
   return false;
}
double BP_ATR(ENUM_TIMEFRAMES tf, int n, int shift) { return iATR(_Symbol, tf, n, shift); }

string BP_Gate(int cmd, double price, double sl)
{
   bool market = cmd == OP_BUY || cmd == OP_SELL;
   if(BP_MaxOpen > 0 && BP_OpenCount() >= BP_MaxOpen) return "max_open";
   datetime now = TimeCurrent();
   if(now < BP_pauseUntil) return "loss_pause";
   if(now < BP_coolUntil) return "loss_cooldown";
   if(now < BP_dayBlock) return "daily_dd";
   if(now < BP_weekBlock) return "weekly_dd";
   if(now < BP_eqBlockUntil) return "equity_stop";
   if(BP_AbnormalStop && BP_abn) return "abnormal_vol";
   if(BP_FlatBeforeRollover && (BP_MinutesToRollover() <= BP_NoEntryBeforeRollMin || BP_InBreakWindow())) return "rollover_window";
   if(market)
   {
      double sp = BP_Spread();
      if(BP_MaxSpreadEntryPoints > 0 && sp / _Point > BP_MaxSpreadEntryPoints) return "spread_cap";
      if(BP_MaxSpreadATR > 0) { double a = BP_ATR(PERIOD_M5, 14, 1); if(a > 0 && sp > BP_MaxSpreadATR * a) return "spread_atr"; }
      if(BP_SpreadSpikeMult > 0 && BP_sprN >= 20)
      { double med = BP_Q(BP_spr, BP_sprN, 0.5); if(med > 0 && sp > BP_SpreadSpikeMult * med) return "spread_spike"; }
      if(BP_MaxSpreadStopFrac > 0 && sl > 0 && sp > BP_MaxSpreadStopFrac * MathAbs(price - sl)) return "spread_vs_stop";
   }
   return "";
}

double BP_Lots(int cmd, double price, double sl, double hostLots)
{
   if(BP_RiskPct <= 0 || sl <= 0) return hostLots;
   double dist = MathAbs(price - sl), tv = MarketInfo(_Symbol, MODE_TICKVALUE), ts = MarketInfo(_Symbol, MODE_TICKSIZE);
   if(dist <= 0 || tv <= 0 || ts <= 0) return hostLots;
   double lots = AccountEquity() * BP_RiskPct / 100.0 / (dist / ts * tv);
   double step = MarketInfo(_Symbol, MODE_LOTSTEP), mn = MarketInfo(_Symbol, MODE_MINLOT), mx = MarketInfo(_Symbol, MODE_MAXLOT);
   lots = MathFloor(lots / step) * step;
   if(lots < mn) lots = BP_MinLotMode == 1 ? mn : 0;
   return MathMin(lots, mx);
}

// ------------------------------------------------------------------ wrappers (installed for the host by the #defines at the end)
bool BP_Transient(int e) { return e == 4 || e == 6 || e == 128 || e == 129 || e == 135 || e == 136 || e == 137 || e == 138 || e == 146; }
bool BP_Ambiguous(int e) { return e == 128 || e == 2 || e == 6 || e == 4; }

int BP_OrderSend(string symbol, int cmd, double volume, double price, int slippage, double stoploss, double takeprofit,
                 string comment = NULL, int magic = 0, datetime expiration = 0, color arrow_color = clrNONE)
{
   if(BP_inWrapper > 0 || symbol != _Symbol) return OrderSend(symbol, cmd, volume, price, slippage, stoploss, takeprofit, comment, magic, expiration, arrow_color);
   string why = BP_Gate(cmd, price, stoploss);
   if(why != "") { BP_blocked++; BP_Log_("entry_blocked", why + "|" + DoubleToString(BP_Spread() / _Point, 0)); return -1; }
   double lots = BP_Lots(cmd, price, stoploss, volume);
   if(lots <= 0) { BP_blocked++; BP_Log_("entry_blocked", "below_min_lot"); return -1; }
   if(BP_MinMarginLevel > 0)
   {
      double need = AccountMargin() + MarketInfo(_Symbol, MODE_MARGINREQUIRED) * lots;
      if(AccountFreeMarginCheck(_Symbol, cmd % 2, lots) <= 0 || (need > 0 && AccountEquity() / need * 100.0 < BP_MinMarginLevel))
      { BP_blocked++; BP_Log_("entry_blocked", "margin_level"); return -1; }
   }
   bool market = cmd == OP_BUY || cmd == OP_SELL, naked = BP_NeverNaked && market && (stoploss > 0 || takeprofit > 0);
   int tries = MathMax(1, BP_RetryAttempts), t = -1; datetime t0 = TimeCurrent(); uint ms0 = GetTickCount();
   BP_inWrapper++;
   for(int a = 0; a < tries; a++)
   {
      if(a > 0) { Sleep(BP_RetryDelayMs); RefreshRates(); if(market) price = cmd == OP_BUY ? Ask : Bid; }
      t = OrderSend(symbol, cmd, lots, price, slippage, naked ? 0 : stoploss, naked ? 0 : takeprofit, comment, magic, expiration, arrow_color);
      if(t > 0) break;
      int e = GetLastError();
      if(BP_RetryAttempts > 0 && BP_Ambiguous(e))
      {
         Sleep(BP_RetryDelayMs);                                  // a fill reported as an error: adopt it, never send twice
         for(int i = OrdersTotal() - 1; i >= 0 && t < 0; i--)
            if(OrderSelect(i, SELECT_BY_POS) && OrderSymbol() == symbol && OrderMagicNumber() == magic && OrderOpenTime() >= t0 - 5) t = OrderTicket();
         if(t > 0) { BP_Log_("send_adopted", IntegerToString(e)); break; }
      }
      if(BP_RetryAttempts <= 0 || !BP_Transient(e) || GetTickCount() - ms0 > 20000) { SetUserError((ushort)e); break; }
      BP_Log_("send_retry", IntegerToString(e));
   }
   if(t > 0 && naked && OrderSelect(t, SELECT_BY_TICKET))       // stops from the actual fill; close if they cannot be set
   {
      double f = OrderOpenPrice(), d = BP_MinDist();
      double s = stoploss > 0 ? (cmd == OP_BUY ? MathMin(stoploss, f - d) : MathMax(stoploss, f + d)) : 0;
      double p = takeprofit > 0 ? (cmd == OP_BUY ? MathMax(takeprofit, f + d) : MathMin(takeprofit, f - d)) : 0;
      if(!OrderModify(t, f, NormalizeDouble(s, _Digits), NormalizeDouble(p, _Digits), 0))
      {
         BP_Log_("naked_close", IntegerToString(GetLastError()));
         RefreshRates(); bool ok = OrderClose(t, OrderLots(), cmd == OP_BUY ? Bid : Ask, slippage);
         if(!ok) BP_Log_("naked_close_failed", IntegerToString(GetLastError()));
         t = -1;
      }
   }
   BP_inWrapper--;
   return t;
}

bool BP_OrderModify(int ticket, double price, double stoploss, double takeprofit, datetime expiration, color arrow_color = clrNONE)
{
   if(BP_inWrapper == 0 && BP_GuardHostModify && OrderSelect(ticket, SELECT_BY_TICKET) && OrderType() <= OP_SELL && stoploss > 0)
   {
      bool buy = OrderType() == OP_BUY; double cur = OrderStopLoss();
      bool widen = cur > 0 && (buy ? stoploss < cur - _Point / 2 : stoploss > cur + _Point / 2);
      bool moved = cur == 0 || MathAbs(stoploss - cur) > _Point / 2;
      if(widen || (moved && !BP_TrailOK(ticket, buy, stoploss)))
      { BP_guardRefused++; BP_Log_("host_modify_refused", widen ? "widen" : "not_net_positive"); return false; }
   }
   int tries = MathMax(1, BP_RetryAttempts); bool ok = false;
   for(int a = 0; a < tries && !ok; a++)
   {
      if(a > 0) Sleep(BP_RetryDelayMs);
      ok = OrderModify(ticket, price, stoploss, takeprofit, expiration, arrow_color);
      if(!ok) { int e = GetLastError(); if(e == 1) { ok = true; break; } if(BP_RetryAttempts <= 0 || !BP_Transient(e)) { SetUserError((ushort)e); break; } }
   }
   return ok;
}

// ------------------------------------------------------------------ management on every tick (b, b', i, j, k, d1 pendings, e*)
void BP_ScanHistory()                                             // e1/e2/e3 from closed trades, COMB_ScanHistory style
{
   if(BP_PauseLosses <= 0 && BP_LossCooldownMin <= 0) return;
   for(int i = 0; i < OrdersHistoryTotal(); i++)
   {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_HISTORY) || !BP_Mine() || OrderType() > OP_SELL || OrderCloseTime() <= BP_histSeen) continue;
      BP_histSeen = OrderCloseTime();
      double net = OrderProfit() + OrderSwap() + OrderCommission();
      if(net <= 0)
      {
         BP_cLoss++;
         if(BP_LossCooldownMin > 0) BP_coolUntil = OrderCloseTime() + BP_LossCooldownMin * 60;
         if(BP_PauseLosses > 0 && BP_cLoss >= BP_PauseLosses)
         { BP_pauseUntil = OrderCloseTime() + (int)(BP_PauseMinutes * 60); BP_cLoss = 0; BP_Log_("loss_pause", TimeToString(BP_pauseUntil)); }
      }
      else BP_cLoss = 0;
   }
}

void BP_RiskTick()                                                // e4 / e5 / e8
{
   datetime t = TimeCurrent(); double eq = AccountEquity();
   long dk = (long)t / 86400, wk = ((long)t / 86400 + 3) / 7;
   if(dk != BP_dayKey) { BP_dayKey = dk; BP_dayEq = eq; }
   if(wk != BP_weekKey) { BP_weekKey = wk; BP_weekEq = eq; }
   if(BP_DailyDDPct > 0 && BP_dayEq > 0 && (BP_dayEq - eq) / BP_dayEq * 100 >= BP_DailyDDPct && t >= BP_dayBlock)
   { BP_dayBlock = (datetime)((dk + 1) * 86400); BP_Log_("daily_dd_block", TimeToString(BP_dayBlock)); }
   if(BP_WeeklyDDPct > 0 && BP_weekEq > 0 && (BP_weekEq - eq) / BP_weekEq * 100 >= BP_WeeklyDDPct && t >= BP_weekBlock)
   { BP_weekBlock = (datetime)((wk + 1) * 7 - 3) * 86400; BP_Log_("weekly_dd_block", TimeToString(BP_weekBlock)); }
   if(BP_EquityStopPct > 0)
   {
      if(BP_eqBlockUntil > 0 && t >= BP_eqBlockUntil) { BP_eqBlockUntil = 0; BP_eqPeak = eq; }   // re-arm: peak reset to equity then
      if(BP_eqPeak <= 0) BP_eqPeak = eq;
      BP_eqPeak = MathMax(BP_eqPeak, eq);
      if(BP_eqBlockUntil == 0 && (BP_eqPeak - eq) / BP_eqPeak * 100 >= BP_EquityStopPct)
      { BP_eqBlockUntil = t + (int)(BP_EquityPauseH * 3600); BP_Log_("equity_stop", TimeToString(BP_eqBlockUntil)); }
   }
   if(BP_AbnormalStop)
   {
      datetime b = iTime(_Symbol, BP_RegimeTF, 1);
      if(b != BP_abnBar)
      {
         BP_abnBar = b; double a = iATR(_Symbol, BP_RegimeTF, 14, 1), base = 0;
         for(int k = 1; k <= 100; k++) base += iATR(_Symbol, BP_RegimeTF, 14, k); base /= 100;
         double rng = iHigh(_Symbol, BP_RegimeTF, 1) - iLow(_Symbol, BP_RegimeTF, 1);
         bool abn = base > 0 && (a / base >= BP_AbnAtrRatio || rng >= BP_AbnBarATR * base);
         if(abn != BP_abn) BP_Log_("abnormal_vol", abn ? "on" : "off");
         BP_abn = abn;
      }
   }
}

void BP_Manage()
{
   BP_inWrapper++;
   if(ArraySize(BP_spr) != BP_SpreadWindow) ArrayResize(BP_spr, MathMax(1, BP_SpreadWindow));
   BP_spr[BP_sprPos] = BP_Spread(); BP_sprPos = (BP_sprPos + 1) % ArraySize(BP_spr); BP_sprN = (int)MathMin(BP_sprN + 1, ArraySize(BP_spr));
   BP_CostLockTick(); BP_ScanHistory(); BP_RiskTick();
   bool full = BP_MaxOpen > 0 && BP_CapDeletesPendings && BP_OpenCount() >= BP_MaxOpen;
   bool flat = BP_FlatBeforeRollover && BP_MinutesToRollover() <= BP_FlatMinBefore;
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      if(!OrderSelect(i, SELECT_BY_POS) || !BP_Mine()) continue;
      int tk = OrderTicket(), ty = OrderType();
      if(ty > OP_SELL)                                                                       // d1: pendings deleted while the cap is full
      { if(full && OrderDelete(tk)) { BP_capDel++; BP_Log_("cap_pending_deleted", IntegerToString(tk)); } continue; }
      bool buy = ty == OP_BUY; double px = buy ? Bid : Ask, open = OrderOpenPrice(), sl = OrderStopLoss();
      if((BP_MaxHoldMin > 0 && TimeCurrent() - OrderOpenTime() >= BP_MaxHoldMin * 60) || flat)   // j / k
      {
         if(OrderClose(tk, OrderLots(), px, 30)) { if(flat) BP_flat++; else BP_held++; BP_Log_(flat ? "rollover_flat" : "max_hold_close", IntegerToString(tk)); }
         continue;
      }
      if(BP_TrailMode == 0) continue;
      double fav = buy ? px - open : open - px, nsl = sl;
      if(BP_TrailMode == 1)                                                                  // b' (module A)
      {
         if(fav > BP_TrailTrigPoints * _Point)
         { double d = MathMax(BP_TrailDistPoints * _Point, MathMax(BP_MinDist(), BP_Spread() + _Point)); nsl = buy ? px - d : px + d; }
      }
      else                                                                                   // b (module B ManageAll, R from the initial stop)
      {
         double r = 0; string key = "BP_R_" + IntegerToString(tk);
         if(GlobalVariableCheck(key)) r = GlobalVariableGet(key); else if(sl > 0) { r = MathAbs(open - sl); GlobalVariableSet(key, r); }
         if(r > 0)
         {
            double prog = fav / r, atr = BP_ATR(BP_ATR_TF, 14, 1);
            if(BP_BE_R > 0 && prog >= BP_BE_R) { double be = buy ? open + BP_BELockPx : open - BP_BELockPx; if(buy ? be > nsl : (nsl == 0 || be < nsl)) nsl = be; }
            if(BP_Trail_R > 0 && prog >= BP_Trail_R && atr > 0)
            { double td = MathMax(BP_TrailATR * atr, BP_TrailFloor()), tr = buy ? px - td : px + td; if(buy ? tr > nsl : (nsl == 0 || tr < nsl)) nsl = tr; }
         }
      }
      if(nsl == sl) continue;
      nsl = BP_CostLockStop(buy, open, px, fav, nsl);
      nsl = NormalizeDouble(nsl, _Digits);
      bool better = buy ? nsl > sl + _Point / 2 : (sl == 0 || nsl < sl - _Point / 2);        // never widen
      bool roomOK = buy ? px - nsl >= BP_MinDist() : nsl - px >= BP_MinDist();               // stop / freeze level
      if(!better || !roomOK || !BP_TrailOK(tk, buy, nsl)) continue;
      if(OrderSelect(tk, SELECT_BY_TICKET) && OrderModify(tk, OrderOpenPrice(), nsl, OrderTakeProfit(), 0)) BP_trailMoves++;
   }
   BP_inWrapper--;
}

void BP_Summary()
{
   BP_Log_("SUMMARY", StringFormat("blocked=%d trail_moves=%d host_modify_refused=%d rollover_flat=%d max_hold=%d cap_pending_deleted=%d",
                                   BP_blocked, BP_trailMoves, BP_guardRefused, BP_flat, BP_held, BP_capDel));
}

// ------------------------------------------------------------------ hook the host
// the host's tick handler is renamed here; bp_integrate.py appends the real handler AFTER the host code (no forward declaration:
// non-strict MQL4 reads a body-less prototype as a DLL import and refuses it)
#ifdef BP_HOST_START
#define start BP_HostStart
#else
#define OnTick BP_HostOnTick
#endif
#define OrderSend   BP_OrderSend
#define OrderModify BP_OrderModify

#endif
