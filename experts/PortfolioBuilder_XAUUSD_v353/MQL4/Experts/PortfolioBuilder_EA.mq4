//+------------------------------------------------------------------+
//|                                          PortfolioBuilder_EA.mq4 |
//|                  Multi-strategy portfolio EA for EURUSD H1 (MT4). |
//|                                                                   |
//| MetaTrader 4 port of Portfolio Builder EA: two core channel       |
//| strategies (swing breakout + Donchian scalper) plus three         |
//| optional satellites, each isolated by its own magic number and    |
//| sized automatically by risk percent of balance.                   |
//+------------------------------------------------------------------+
#property copyright "Ahmed Alaaeldin © 2026. All Rights Reserved."
#property link      "https://www.investmentcastle.com"
#property version   "3.53"
#property description "Two-core channel portfolio for EURUSD H1: swing breakout + Donchian scalper"
#property description "plus 3 optional satellites. Auto risk-percent lots, isolated magic numbers."
#property description "DISCLAIMER: Your investments are solely your responsibility and not ours."
#property description "Day trading can bring serious gains, but also serious losses! By using this"
#property description "Expert Advisor you accept the risk of losing your deposit 100%, without any"
#property description "responsibility on the Author of this Trading Robot / Expert Advisor."
#property strict

//---------------- 1. MONEY MANAGEMENT - AUTO LOT SIZING ------------
input string  Sect1 = "=== 1. MONEY MANAGEMENT (auto lots) ===";  // .
input double S1_RiskPercent = 1.0;    // S1 Stochastic scalper - risk % of balance
input double S2_RiskPercent = 3.0;    // S2 Swing breakout - risk % of balance
input double S3_RiskPercent = 5.0;    // S3 Donchian scalper - risk % of balance
input double S4_RiskPercent = 1.0;    // S4 MA slope-flip - risk % of balance
input double S5_RiskPercent = 1.0;    // S5 Parabolic SAR - risk % of balance

//---------------- 2. STRATEGY SWITCHES -----------------------------
input string  Sect2 = "=== 2. STRATEGY ON/OFF ===";  // .
input bool S1_Enable = false;         // S1 Stochastic mean-reversion scalper
input bool S2_Enable = true;          // S2 Swing high/low breakout (CORE)
input bool S3_Enable = true;          // S3 Donchian channel scalper (CORE)
input bool S4_Enable = false;         // S4 MA slope-flip + volatility filter
input bool S5_Enable = false;         // S5 Parabolic SAR flip (experimental)

//---------------- 3. STRATEGY SETTINGS -----------------------------
input string  Sect3a = "=== 3a. S2 SWING BREAKOUT ===";  // .
input int    S2_OrderDistPoints = 200;   // Min distance of pending order from price (points)
input int    S2_TpPoints        = 300;   // Take profit (points)
input int    S2_SlPoints        = 100;   // Stop loss (points)
input int    S2_TslPoints       = 85;    // Trailing stop distance (points)
input int    S2_TslTriggerPoints= 40;    // Profit needed before trailing starts (points)
input int    S2_BarsN           = 12;    // Swing strength: bars left+right of a swing point
input int    S2_ExpirationHours = 24;    // Pending order lifetime (hours)

input string  Sect3b = "=== 3b. S3 DONCHIAN SCALPER ===";  // .
input int    S3_DcCandles        = 60;   // Channel period: candles for highest high / lowest low
input int    S3_TpPoints         = 300;  // Take profit beyond channel edge (points)
input int    S3_SlPoints         = 500;  // Stop loss inside channel (points)
input int    S3_TslPoints        = 15;   // Trailing stop distance (points)
input int    S3_TslTriggerPoints = 80;   // Profit needed before trailing starts (points)

input string  Sect3c = "=== 3c. S1 STOCHASTIC SCALPER ===";  // .
input double S1_TpDist          = 0.001; // Take profit distance (price units)
input double S1_SlDist          = 0.002; // Stop loss distance (price units)
input int    S1_StochK          = 9;     // Stochastic %K period
input double S1_StochUpperLevel = 80;    // Sell when %K falls back below this level
input double S1_StochLowerLevel = 15;    // Buy when %K rises back above this level
input bool   S1_UseMaFilter     = false; // Only trade in the direction of the daily MA
input int    S1_MaPeriod        = 200;   // Daily MA period for the trend filter

input string  Sect3d = "=== 3d. S4 MA SLOPE-FLIP ===";  // .
input int    S4_MaPeriods   = 150;       // MA period; a slope flip closes & reverses
input double S4_TpPercent   = 0.9;       // Take profit (% of current price)
input double S4_SlPercent   = 1.2;       // Stop loss (% of current price)
input int    S4_BbPeriods   = 30;        // Bollinger period for the volatility filter
input double S4_BbDeviation = 2.0;       // Bollinger deviation
input double S4_BbMinSize   = 0.6;       // Min band width (% of price) required to enter

input string  Sect3e = "=== 3e. S5 PARABOLIC SAR ===";  // .
input double S5_Step    = 0.01;          // SAR step
input double S5_Maximum = 0.2;           // SAR maximum

//---------------- 4. ADVANCED - RARELY CHANGED ---------------------
input string  Sect4 = "=== 4. ADVANCED (rarely changed) ===";  // .
input double MaxLotsCap   = 25.0;        // Hard cap on any single position size (lots)
input int    S1_Magic     = 591001;      // S1 magic number
input int    S2_Magic     = 591002;      // S2 magic number
input int    S3_Magic     = 591003;      // S3 magic number
input int    S4_Magic     = 591004;      // S4 magic number
input int    S5_Magic     = 591005;      // S5 magic number
input ENUM_TIMEFRAMES SignalTimeframe = PERIOD_CURRENT; // Signal timeframe (Current = chart; recommended chart EURUSD H1)
input int    SlippagePoints = 10;        // Max slippage on market orders (points)

input string  Sect5 = "=== 5. MOBILE NOTIFICATIONS ===";  // .
input bool    Notify_Enable = true;         // master switch for phone push notifications
input bool    Notify_OnClose = true;        // push each closed trade (P/L, equity, max drawdown)
input bool    Notify_Hourly = true;         // push P/L, equity and max drawdown every hour

input string  Sect6 = "=== 6. EXTRA STRATEGIES S6-S15 (default OFF) ===";  // .
input bool    S6_Enable  = false;           // S6  EMA 20/50 trend cross
input bool    S7_Enable  = false;           // S7  RSI(14) 30/70 reversal
input bool    S8_Enable  = false;           // S8  Bollinger(20,2) band re-entry reversion
input bool    S9_Enable  = false;           // S9  MACD(12,26,9) signal cross
input bool    S10_Enable = false;           // S10 55-bar breakout (turtle)
input bool    S11_Enable = false;           // S11 CCI(20) +/-100 reversal
input bool    S12_Enable = false;           // S12 ADX(14)>25 + DI cross
input bool    S13_Enable = false;           // S13 EMA200 trend pullback to EMA20
input bool    S14_Enable = false;           // S14 Keltner (EMA20 +/- 2 ATR) breakout
input bool    S15_Enable = false;           // S15 Engulfing candle with EMA50 filter
input double  X_RiskPercent = 1.0;          // risk % of balance per extra-strategy trade
input int     X_AtrPeriod   = 14;           // ATR period for extra-strategy stops
input double  X_SlAtr       = 1.5;          // stop loss = X_SlAtr x ATR
input double  X_TpAtr       = 3.0;          // take profit = X_TpAtr x ATR
input int     Test_Variant  = -1;           // tester only: -1 off, 0 base, 1..10 one extra alone, 11 base+all, 12 extras only
input bool    TrailProfitOnly    = true;    // v3.5.3: S2/S3/S5 trail SL moves only if a close at the new SL is net positive vs the real fill (OrderOpenPrice)
input int     TrailMinNetPoints  = 1;       // v3.5.3: minimum locked net profit at the new SL, points x lots x contract, after commission and swap

#include "RedEagleSlot.mqh"   // v3.5: Red Eagle v2 slot (own inputs, magic 597001, VPS_BP on its orders only)

// fixed internals: stochastic %D=3, slowing=3, SMA everywhere,
// S1 daily trend filter on D1
#define S1_STOCH_D       3
#define S1_STOCH_SLOWING 3

//---------------- module state -------------------------------------
int s1TotalBars, s2TotalBars, s3BarsTotal, s4BarsTotal, s5BarsTotal;
int s4MaDirection = 0;
int s2BuyTicket = 0, s2SellTicket = 0;

//---------------- shared helpers -----------------------------------
double MarketMinDist(){
   double stops  = MarketInfo(Symbol(), MODE_STOPLEVEL) * Point;
   double freeze = MarketInfo(Symbol(), MODE_FREEZELEVEL) * Point;
   double spread = Ask - Bid;
   return MathMax(MathMax(stops, freeze), spread) + Point;
}

double EffTrailDist(int tslPoints){
   return MathMax(tslPoints * Point, MarketMinDist());
}

// v3.5.3: trail guard (same rule as BTC_Combined_SC COMB_TrailOK). The order must be selected. Uses the real fill (OrderOpenPrice),
// commission and swap, so a slipped entry can never get a stop that locks a loss. The original SL stays when the guard says no.
bool TrailOK(bool isBuy, double newSL){
   if(!TrailProfitOnly) return true;
   double c = MarketInfo(OrderSymbol(), MODE_LOTSIZE);
   double mv = isBuy ? newSL - OrderOpenPrice() : OrderOpenPrice() - newSL;
   double net = mv * OrderLots() * c + OrderSwap() + OrderCommission();
   return net >= MathMax(1, TrailMinNetPoints) * Point * OrderLots() * c;
}

bool CanModifyTicket(double ordSl, double ordTp, bool isBuy){
   double frz = MarketInfo(Symbol(), MODE_FREEZELEVEL) * Point;
   if(frz <= 0) return true;
   double market = isBuy ? Bid : Ask;
   if(ordTp > 0 && MathAbs(market - ordTp) <= frz) return false;
   if(ordSl > 0 && MathAbs(market - ordSl) <= frz) return false;
   return true;
}

// v3.5.1: a modify rejected because the order closed in the same instant (SL/TP hit while the request was in flight,
// "modification of invalid order", err 3) is a race, not an error -> note it without the word "err".
void ModifyFailed(string tag, int ticket){
   int e = GetLastError();
   if(OrderSelect(ticket, SELECT_BY_TICKET) && OrderCloseTime() > 0){ Print(tag, " trail skipped: #", ticket, " already closed"); return; }
   Print(tag, " modify err ", e);
}

bool ValidStopEntry(double entry, bool isBuyStop){
   double minDist = MarketMinDist();
   if(isBuyStop) return entry >= Ask + minDist;
   return entry <= Bid - minDist;
}

bool IsMarketOpen(){
   datetime from = 0, to = 0;
   datetime now = TimeCurrent();
   int dow = TimeDayOfWeek(now);
   long secs = (long)TimeHour(now) * 3600 + TimeMinute(now) * 60 + TimeSeconds(now);
   for(int s = 0; s < 8; s++){
      if(!SymbolInfoSessionTrade(Symbol(), (ENUM_DAY_OF_WEEK)dow, s, from, to)) break;
      if(secs >= (long)from && secs < (long)to) return true;
   }
   return false;
}

double NormalizeLots(double lots){
   double minLot  = MarketInfo(Symbol(), MODE_MINLOT);
   double maxLot  = MarketInfo(Symbol(), MODE_MAXLOT);
   double lotStep = MarketInfo(Symbol(), MODE_LOTSTEP);
   if(lotStep > 0) lots = MathFloor(lots / lotStep) * lotStep;
   lots = MathMin(lots, maxLot);
   lots = MathMin(lots, MaxLotsCap);
   return lots;
}

// risk-based size from stop distance; 0 = skip the trade (no margin room)
double CalcRiskLots(double riskPct, double slDist, bool isBuy){
   double minLot  = MarketInfo(Symbol(), MODE_MINLOT);
   double lotStep = MarketInfo(Symbol(), MODE_LOTSTEP);
   if(minLot <= 0)  minLot  = 0.01;
   if(lotStep <= 0) lotStep = minLot;
   double lots = minLot;

   if(riskPct > 0 && slDist > 0){
      // money lost per 1.0 lot if price moves slDist against us: price move x contract size (USD-quoted symbols)
      double lotSize = MarketInfo(Symbol(), MODE_LOTSIZE);
      double moneyPerLot = slDist * lotSize;
      if(moneyPerLot > 0){
         double risk = AccountBalance() * riskPct / 100.0;
         lots = risk / moneyPerLot;
      }
   }
   lots = NormalizeLots(lots);
   if(lots < minLot) lots = minLot;   // auto-lots scale down to the broker minimum

   // margin guard: shrink until the trade fits in 90% of free margin
   double marginPerLot = MarketInfo(Symbol(), MODE_MARGINREQUIRED);
   if(marginPerLot > 0){
      double maxByMargin = NormalizeLots(AccountFreeMargin() * 0.9 / marginPerLot);
      if(maxByMargin >= minLot) lots = MathMin(lots, maxByMargin);
   }
   if(lots < minLot) return 0;        // never call FreeMarginCheck with lots <= 0

   ResetLastError();
   double check = AccountFreeMarginCheck(Symbol(), isBuy ? OP_BUY : OP_SELL, lots);
   while(check <= 0 || GetLastError() == 134){
      lots = NormalizeLots(lots - lotStep);
      if(lots < minLot) return 0;
      ResetLastError();
      check = AccountFreeMarginCheck(Symbol(), isBuy ? OP_BUY : OP_SELL, lots);
   }
   return lots;
}

void AdjustStops(double entry, bool isBuy, double &sl, double &tp){
   double minDist = MarketInfo(Symbol(), MODE_STOPLEVEL) * Point;
   if(minDist <= 0) return;
   if(isBuy){
      if(sl > 0 && entry - sl < minDist) sl = NormalizeDouble(entry - minDist, Digits);
      if(tp > 0 && tp - entry < minDist) tp = NormalizeDouble(entry + minDist, Digits);
   }else{
      if(sl > 0 && sl - entry < minDist) sl = NormalizeDouble(entry + minDist, Digits);
      if(tp > 0 && entry - tp < minDist) tp = NormalizeDouble(entry - minDist, Digits);
   }
}

// pending order with expiration; falls back to GTC if the broker rejects it
int SendStopOrder(int op, double lots, double entry, double sl, double tp, int magic, datetime expiration){
   int ticket = OrderSend(Symbol(), op, lots, entry, SlippagePoints, sl, tp, StratComment(magic), magic, expiration, clrNONE);
   if(ticket < 0 && expiration > 0 && GetLastError() == 147){
      ticket = OrderSend(Symbol(), op, lots, entry, SlippagePoints, sl, tp, StratComment(magic), magic, 0, clrNONE);
   }
   return ticket;
}

//---------------- order comment = strategy name ----------------------
// MT4 truncates comments at 31 chars; every order carries the strategy that opened it
string StratComment(int magic){
   if(magic == S1_Magic) return "PB S1 Stochastic Scalper";
   if(magic == S2_Magic) return "PB S2 Swing Breakout";
   if(magic == S3_Magic) return "PB S3 Donchian Scalper";
   if(magic == S4_Magic) return "PB S4 MA Slope Flip";
   if(magic == S5_Magic) return "PB S5 Parabolic SAR";
   switch(magic - 591000){
      case 6:  return "PB S6 EMA 20/50 Cross";
      case 7:  return "PB S7 RSI Reversal";
      case 8:  return "PB S8 Bollinger Reversion";
      case 9:  return "PB S9 MACD Cross";
      case 10: return "PB S10 55-Bar Breakout";
      case 11: return "PB S11 CCI Reversal";
      case 12: return "PB S12 ADX DI Cross";
      case 13: return "PB S13 EMA200 Pullback";
      case 14: return "PB S14 Keltner Breakout";
      case 15: return "PB S15 Engulfing EMA50";
   }
   return "PortfolioBuilder";
}

//---------------- extra strategies S6-S15 ---------------------------
bool g_s2 = true, g_s3 = true;
bool g_x[16];
datetime xLastBar = 0;
double tstPeak = 0, tstMaxDD = 0;

void TrackTester(){
   double eq = AccountEquity();
   if(eq > tstPeak) tstPeak = eq;
   if(tstPeak - eq > tstMaxDD) tstMaxDD = tstPeak - eq;
}

bool HasOpenMarket(int magic){
   for(int i = OrdersTotal()-1; i >= 0; i--){
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) continue;
      if(OrderSymbol() != Symbol() || OrderMagicNumber() != magic) continue;
      if(OrderType() <= OP_SELL) return true;
   }
   return false;
}

// +1 buy, -1 sell, 0 none; evaluated on the last closed bar (shift 1) vs the one before (shift 2)
int ExtraSignal(int n){
   int tf = SignalTimeframe;
   string sy = Symbol();
   double c1 = iClose(sy, tf, 1), c2 = iClose(sy, tf, 2);
   double o1 = iOpen(sy, tf, 1),  o2 = iOpen(sy, tf, 2);
   double h1 = iHigh(sy, tf, 1),  l1 = iLow(sy, tf, 1);
   if(n == 6){
      double f1 = iMA(sy, tf, 20, 0, MODE_EMA, PRICE_CLOSE, 1), f2 = iMA(sy, tf, 20, 0, MODE_EMA, PRICE_CLOSE, 2);
      double s1 = iMA(sy, tf, 50, 0, MODE_EMA, PRICE_CLOSE, 1), s2 = iMA(sy, tf, 50, 0, MODE_EMA, PRICE_CLOSE, 2);
      if(f1 > s1 && f2 <= s2) return 1;
      if(f1 < s1 && f2 >= s2) return -1;
   }
   if(n == 7){
      double r1 = iRSI(sy, tf, 14, PRICE_CLOSE, 1), r2 = iRSI(sy, tf, 14, PRICE_CLOSE, 2);
      if(r2 < 30 && r1 >= 30) return 1;
      if(r2 > 70 && r1 <= 70) return -1;
   }
   if(n == 8){
      double u1 = iBands(sy, tf, 20, 2.0, 0, PRICE_CLOSE, MODE_UPPER, 1), u2 = iBands(sy, tf, 20, 2.0, 0, PRICE_CLOSE, MODE_UPPER, 2);
      double d1 = iBands(sy, tf, 20, 2.0, 0, PRICE_CLOSE, MODE_LOWER, 1), d2 = iBands(sy, tf, 20, 2.0, 0, PRICE_CLOSE, MODE_LOWER, 2);
      if(c2 < d2 && c1 > d1) return 1;
      if(c2 > u2 && c1 < u1) return -1;
   }
   if(n == 9){
      double m1 = iMACD(sy, tf, 12, 26, 9, PRICE_CLOSE, MODE_MAIN, 1), m2 = iMACD(sy, tf, 12, 26, 9, PRICE_CLOSE, MODE_MAIN, 2);
      double g1 = iMACD(sy, tf, 12, 26, 9, PRICE_CLOSE, MODE_SIGNAL, 1), g2 = iMACD(sy, tf, 12, 26, 9, PRICE_CLOSE, MODE_SIGNAL, 2);
      if(m1 > g1 && m2 <= g2) return 1;
      if(m1 < g1 && m2 >= g2) return -1;
   }
   if(n == 10){
      int ih = iHighest(sy, tf, MODE_HIGH, 55, 2), il = iLowest(sy, tf, MODE_LOW, 55, 2);
      if(ih >= 0 && c1 > iHigh(sy, tf, ih) && c2 <= iHigh(sy, tf, ih)) return 1;
      if(il >= 0 && c1 < iLow(sy, tf, il) && c2 >= iLow(sy, tf, il)) return -1;
   }
   if(n == 11){
      double k1 = iCCI(sy, tf, 20, PRICE_TYPICAL, 1), k2 = iCCI(sy, tf, 20, PRICE_TYPICAL, 2);
      if(k2 < -100 && k1 >= -100) return 1;
      if(k2 > 100 && k1 <= 100) return -1;
   }
   if(n == 12){
      double adx = iADX(sy, tf, 14, PRICE_CLOSE, MODE_MAIN, 1);
      double p1 = iADX(sy, tf, 14, PRICE_CLOSE, MODE_PLUSDI, 1), p2 = iADX(sy, tf, 14, PRICE_CLOSE, MODE_PLUSDI, 2);
      double q1 = iADX(sy, tf, 14, PRICE_CLOSE, MODE_MINUSDI, 1), q2 = iADX(sy, tf, 14, PRICE_CLOSE, MODE_MINUSDI, 2);
      if(adx > 25 && p1 > q1 && p2 <= q2) return 1;
      if(adx > 25 && p1 < q1 && p2 >= q2) return -1;
   }
   if(n == 13){
      double e200 = iMA(sy, tf, 200, 0, MODE_EMA, PRICE_CLOSE, 1), e20 = iMA(sy, tf, 20, 0, MODE_EMA, PRICE_CLOSE, 1);
      if(c1 > e200 && l1 <= e20 && c1 > e20) return 1;
      if(c1 < e200 && h1 >= e20 && c1 < e20) return -1;
   }
   if(n == 14){
      double a1 = iATR(sy, tf, 14, 1), a2 = iATR(sy, tf, 14, 2);
      double ku1 = iMA(sy, tf, 20, 0, MODE_EMA, PRICE_CLOSE, 1) + 2*a1, ku2 = iMA(sy, tf, 20, 0, MODE_EMA, PRICE_CLOSE, 2) + 2*a2;
      double kd1 = iMA(sy, tf, 20, 0, MODE_EMA, PRICE_CLOSE, 1) - 2*a1, kd2 = iMA(sy, tf, 20, 0, MODE_EMA, PRICE_CLOSE, 2) - 2*a2;
      if(c1 > ku1 && c2 <= ku2) return 1;
      if(c1 < kd1 && c2 >= kd2) return -1;
   }
   if(n == 15){
      double e50 = iMA(sy, tf, 50, 0, MODE_EMA, PRICE_CLOSE, 1);
      if(c2 < o2 && c1 > o1 && c1 > o2 && o1 < c2 && c1 > e50) return 1;
      if(c2 > o2 && c1 < o1 && c1 < o2 && o1 > c2 && c1 < e50) return -1;
   }
   return 0;
}

void ExtraOpen(int n, int magic, bool isBuy){
   double atr = iATR(Symbol(), SignalTimeframe, X_AtrPeriod, 1);
   if(atr <= 0) return;
   double dist = X_SlAtr * atr;
   double price = isBuy ? Ask : Bid;
   double sl = NormalizeDouble(isBuy ? price - dist : price + dist, Digits);
   double tp = NormalizeDouble(isBuy ? price + X_TpAtr * atr : price - X_TpAtr * atr, Digits);
   AdjustStops(price, isBuy, sl, tp);
   double lots = CalcRiskLots(X_RiskPercent, MathAbs(price - sl), isBuy);
   if(lots <= 0) return;
   int t = OrderSend(Symbol(), isBuy ? OP_BUY : OP_SELL, lots, price, SlippagePoints, sl, tp, StratComment(magic), magic, 0, clrNONE);
   if(t < 0) Print("S", n, " order err ", GetLastError());
}

void RunExtras(){
   datetime bt = iTime(Symbol(), SignalTimeframe, 0);
   if(bt == xLastBar) return;
   xLastBar = bt;
   for(int n = 6; n <= 15; n++){
      if(!g_x[n]) continue;
      int magic = 591000 + n;
      if(HasOpenMarket(magic)) continue;
      int sig = ExtraSignal(n);
      if(sig != 0) ExtraOpen(n, magic, sig > 0);
   }
}

// tester-only: one CSV row per optimisation pass (Test_Variant sweep)
double OnTester(){
   if(Test_Variant < 0) return(0);
   double gp = 0, gl = 0;
   int cnt = 0, wins = 0;
   for(int i = 0; i < OrdersHistoryTotal(); i++){
      if(!OrderSelect(i, SELECT_BY_POS, MODE_HISTORY)) continue;
      if(OrderType() > OP_SELL) continue;
      double p = OrderProfit() + OrderSwap() + OrderCommission();
      cnt++;
      if(p > 0){ gp += p; wins++; } else gl -= p;
   }
   double net = gp - gl;
   int h = FileOpen("pb_variants.csv", FILE_CSV|FILE_READ|FILE_WRITE, ';');
   if(h >= 0){
      FileSeek(h, 0, SEEK_END);
      FileWrite(h, Test_Variant, Symbol(), DoubleToString(net, 2), DoubleToString(gl > 0 ? gp/gl : 0, 3), DoubleToString(tstMaxDD, 2), cnt, DoubleToString(cnt > 0 ? 100.0*wins/cnt : 0, 1));
      FileClose(h);
   }
   return(1000000.0 + net);
}

//---------------- mobile notifications -----------------------------
datetime notifyLastClose = 0;
int notifyLastTicket = 0;

bool IsPBMagic(int m){
   return (m>=591001 && m<=591015) || m==RE_Magic || m==S1_Magic || m==S2_Magic || m==S3_Magic || m==S4_Magic || m==S5_Magic;
}

string SignedMoney(double v){
   return (v>=0 ? "+" : "") + DoubleToString(v, 2);
}

// v3.5.2: intraday peak-to-trough equity drop (USD and %), reset at each new server day, shared by all charts through terminal globals
void TrackEquity(){
   double eq = AccountEquity();
   double day = (double)iTime(NULL, PERIOD_D1, 0);
   if(day > 0 && GlobalVariableGet("PB_DD_DAY") != day){
      GlobalVariableSet("PB_DD_DAY", day); GlobalVariableSet("PB_PEAK_EQ", eq);
      GlobalVariableSet("PB_MAXDD", 0); GlobalVariableSet("PB_MAXDD_PCT", 0);
   }
   if(!GlobalVariableCheck("PB_PEAK_EQ")) GlobalVariableSet("PB_PEAK_EQ", eq);
   if(!GlobalVariableCheck("PB_MAXDD"))   GlobalVariableSet("PB_MAXDD", 0);
   double peak = GlobalVariableGet("PB_PEAK_EQ");
   if(eq > peak){ GlobalVariableSet("PB_PEAK_EQ", eq); peak = eq; }
   double dd = peak - eq;
   if(dd > GlobalVariableGet("PB_MAXDD")) GlobalVariableSet("PB_MAXDD", dd);
   if(peak > 0 && 100 * dd / peak > GlobalVariableGet("PB_MAXDD_PCT")) GlobalVariableSet("PB_MAXDD_PCT", 100 * dd / peak);
}

string EquityLines(){
   return "Equity = " + DoubleToString(AccountEquity(), 2) + " USD\n" +
          "Max DD today = " + DoubleToString(GlobalVariableGet("PB_MAXDD"), 2) + " USD (" + DoubleToString(GlobalVariableGet("PB_MAXDD_PCT"), 1) + " %)";
}

// one push per closed trade on this chart's symbol
void NotifyClosedTrades(){
   datetime maxClose = notifyLastClose;
   int maxTicket = notifyLastTicket;
   for(int i = 0; i < OrdersHistoryTotal(); i++){
      if(!OrderSelect(i, SELECT_BY_POS, MODE_HISTORY)) continue;
      if(OrderSymbol() != Symbol() || !IsPBMagic(OrderMagicNumber()) || OrderType() > OP_SELL) continue;
      datetime ct = OrderCloseTime();
      int tk = OrderTicket();
      if(ct < notifyLastClose) continue;
      if(ct == notifyLastClose && tk <= notifyLastTicket) continue;
      double p = OrderProfit() + OrderSwap() + OrderCommission();
      string msg = Symbol() + " closed " + SignedMoney(p) + " USD\n" + EquityLines();
      if(!SendNotification(msg)) Print("PB notify failed ", GetLastError());
      if(ct > maxClose || (ct == maxClose && tk > maxTicket)){ maxClose = ct; maxTicket = tk; }
   }
   notifyLastClose = maxClose;
   notifyLastTicket = maxTicket;
}

// one push per hour for the whole EA: the first chart to win the global lock sends it
void NotifyHourly(){
   if(!GlobalVariableCheck("PB_HOURLY_LAST")) GlobalVariableSet("PB_HOURLY_LAST", TimeCurrent());
   datetime last = (datetime)GlobalVariableGet("PB_HOURLY_LAST");
   if(TimeCurrent() - last < 3600) return;
   if(!GlobalVariableSetOnCondition("PB_HOURLY_LAST", (double)TimeCurrent(), (double)last)) return;

   double pl = 0;
   int closed = 0;
   for(int i = 0; i < OrdersHistoryTotal(); i++){
      if(!OrderSelect(i, SELECT_BY_POS, MODE_HISTORY)) continue;
      if(!IsPBMagic(OrderMagicNumber()) || OrderType() > OP_SELL) continue;
      if(OrderCloseTime() < TimeCurrent() - 3600) continue;
      pl += OrderProfit() + OrderSwap() + OrderCommission();
      closed++;
   }
   if(closed == 0 || MathAbs(pl) < 0.005) return;   // nothing closed or net 0.00 in the last hour: no hourly push
   int open = 0;
   for(int j = 0; j < OrdersTotal(); j++){
      if(!OrderSelect(j, SELECT_BY_POS, MODE_TRADES)) continue;
      if(IsPBMagic(OrderMagicNumber()) && OrderType() <= OP_SELL) open++;
   }
   string msg = "PB last hour " + SignedMoney(pl) + " USD (" + IntegerToString(closed) + " closed)\n" +
                EquityLines() + "\n" + "Open trades = " + IntegerToString(open);
   if(!SendNotification(msg)) Print("PB hourly notify failed ", GetLastError());
}

//---------------- init ---------------------------------------------
int OnInit(){
   s1TotalBars = iBars(Symbol(), SignalTimeframe);
   s2TotalBars = s1TotalBars;
   s3BarsTotal = s1TotalBars;
   s4BarsTotal = s1TotalBars;
   s5BarsTotal = s1TotalBars;

   // S2: re-attach to existing order/position after restart
   for(int i = OrdersTotal()-1; i >= 0; i--){
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) continue;
      if(OrderSymbol() != Symbol() || OrderMagicNumber() != S2_Magic) continue;
      if(OrderType() == OP_BUY || OrderType() == OP_BUYSTOP) s2BuyTicket = OrderTicket();
      if(OrderType() == OP_SELL || OrderType() == OP_SELLSTOP) s2SellTicket = OrderTicket();
   }

   // effective strategy switches (Test_Variant overrides them in the tester only)
   g_s2 = S2_Enable; g_s3 = S3_Enable;
   for(int k = 0; k < 16; k++) g_x[k] = false;
   g_x[6]=S6_Enable; g_x[7]=S7_Enable; g_x[8]=S8_Enable; g_x[9]=S9_Enable; g_x[10]=S10_Enable;
   g_x[11]=S11_Enable; g_x[12]=S12_Enable; g_x[13]=S13_Enable; g_x[14]=S14_Enable; g_x[15]=S15_Enable;
   if(Test_Variant >= 0){
      for(int j = 6; j <= 15; j++) g_x[j] = false;
      g_s2 = (Test_Variant == 0 || Test_Variant == 11);
      g_s3 = g_s2;
      if(Test_Variant >= 1 && Test_Variant <= 10) g_x[5 + Test_Variant] = true;
      if(Test_Variant >= 11) for(int m = 6; m <= 15; m++) g_x[m] = true;
   }
   tstPeak = AccountEquity();
   tstMaxDD = 0;

   // notifications: only trades closed after this start are reported
   notifyLastClose = TimeCurrent();
   notifyLastTicket = 0;
   RE_Init();
   EventSetTimer(30);
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason){
   EventKillTimer();
}

void OnTimer(){
   if(!Notify_Enable) return;
   if(Notify_OnClose) NotifyClosedTrades();
   if(Notify_Hourly) NotifyHourly();
}

void OnTick(){
   RE_OnTick();                 // v3.5 Red Eagle slot first: own session check, VPS_BP on RE orders only
   if(IsTesting()) TrackTester();
   if(Notify_Enable && !IsTesting()) TrackEquity();
   if(!IsMarketOpen()) return;
   if(S1_Enable) S1_OnTick();
   if(g_s2) S2_OnTick();
   if(g_s3) S3_OnTick();
   if(S4_Enable) S4_OnTick();
   if(S5_Enable) S5_OnTick();
   RunExtras();
}

//---------------- S1: Stochastic mean-reversion scalper ------------
void S1_OnTick(){
   int bars = iBars(Symbol(), SignalTimeframe);
   if(s1TotalBars == bars) return;
   s1TotalBars = bars;

   double k1 = iStochastic(Symbol(), SignalTimeframe, S1_StochK, S1_STOCH_D, S1_STOCH_SLOWING, MODE_SMA, 0, MODE_MAIN, 1);
   double k2 = iStochastic(Symbol(), SignalTimeframe, S1_StochK, S1_STOCH_D, S1_STOCH_SLOWING, MODE_SMA, 0, MODE_MAIN, 2);
   double ma = iMA(Symbol(), PERIOD_D1, S1_MaPeriod, 0, MODE_SMA, PRICE_CLOSE, 1);

   if(k1 < S1_StochUpperLevel && k2 > S1_StochUpperLevel){
      if(!S1_UseMaFilter || Bid < ma){
         double sl = Bid + S1_SlDist, tp = Bid - S1_TpDist;
         AdjustStops(Bid, false, sl, tp);
         double lots = CalcRiskLots(S1_RiskPercent, S1_SlDist, false);
         if(lots > 0){ int t1 = OrderSend(Symbol(), OP_SELL, lots, Bid, SlippagePoints, sl, tp, StratComment(S1_Magic), S1_Magic, 0, clrNONE); if(t1 < 0) Print("S1 sell err ", GetLastError()); }
      }
   }else if(k1 > S1_StochLowerLevel && k2 < S1_StochLowerLevel){
      if(!S1_UseMaFilter || Bid > ma){
         double sl = Ask - S1_SlDist, tp = Ask + S1_TpDist;
         AdjustStops(Ask, true, sl, tp);
         double lots = CalcRiskLots(S1_RiskPercent, S1_SlDist, true);
         if(lots > 0){ int t2 = OrderSend(Symbol(), OP_BUY, lots, Ask, SlippagePoints, sl, tp, StratComment(S1_Magic), S1_Magic, 0, clrNONE); if(t2 < 0) Print("S1 buy err ", GetLastError()); }
      }
   }
}

//---------------- S2: Swing high/low breakout ----------------------
void S2_OnTick(){
   S2_ProcessTicket(s2BuyTicket);
   S2_ProcessTicket(s2SellTicket);

   int bars = iBars(Symbol(), SignalTimeframe);
   if(s2TotalBars == bars) return;
   s2TotalBars = bars;

   if(!S2_TicketAlive(s2BuyTicket)){
      double high = S2_FindHigh();
      if(high > 0) S2_ExecuteBuy(high);
   }
   if(!S2_TicketAlive(s2SellTicket)){
      double low = S2_FindLow();
      if(low > 0) S2_ExecuteSell(low);
   }
}

bool S2_TicketAlive(int ticket){
   if(ticket <= 0) return false;
   if(!OrderSelect(ticket, SELECT_BY_TICKET)) return false;
   if(OrderCloseTime() > 0) return false;
   return true;
}

void S2_ProcessTicket(int &ticket){
   if(ticket <= 0) return;
   if(!OrderSelect(ticket, SELECT_BY_TICKET)){ ticket = 0; return; }
   if(OrderCloseTime() > 0){ ticket = 0; return; }
   int type = OrderType();
   if(type == OP_BUYSTOP || type == OP_SELLSTOP) return;   // still pending

   RefreshRates();   // v3.5.1: Bid/Ask are frozen per tick; an earlier blocking OrderModify makes them stale -> err 130
   double trail = EffTrailDist(S2_TslPoints);
   if(type == OP_BUY){
      if(Bid > OrderOpenPrice() + S2_TslTriggerPoints * Point){
         double sl = NormalizeDouble(Bid - trail, Digits);
         if(TrailOK(true, sl) && sl > OrderStopLoss() + Point/2 && (OrderTakeProfit() == 0 || sl < OrderTakeProfit()) && CanModifyTicket(OrderStopLoss(), OrderTakeProfit(), true)){
            if(!OrderModify(ticket, OrderOpenPrice(), sl, OrderTakeProfit(), OrderExpiration(), clrNONE)) ModifyFailed("S2", ticket);
         }
      }
   }else if(type == OP_SELL){
      if(Ask < OrderOpenPrice() - S2_TslTriggerPoints * Point){
         double sl = NormalizeDouble(Ask + trail, Digits);
         if(TrailOK(false, sl) && (sl < OrderStopLoss() - Point/2 || OrderStopLoss() == 0) && (OrderTakeProfit() == 0 || sl > OrderTakeProfit()) && CanModifyTicket(OrderStopLoss(), OrderTakeProfit(), false)){
            if(!OrderModify(ticket, OrderOpenPrice(), sl, OrderTakeProfit(), OrderExpiration(), clrNONE)) ModifyFailed("S2", ticket);
         }
      }
   }
}

void S2_ExecuteBuy(double entry){
   entry = NormalizeDouble(entry, Digits);
   if(Ask > entry - S2_OrderDistPoints * Point) return;
   if(!ValidStopEntry(entry, true)) return;

   double tp = NormalizeDouble(entry + S2_TpPoints * Point, Digits);
   double sl = NormalizeDouble(entry - S2_SlPoints * Point, Digits);
   AdjustStops(entry, true, sl, tp);
   double lots = CalcRiskLots(S2_RiskPercent, entry - sl, true);
   if(lots <= 0) return;
   datetime expiration = iTime(Symbol(), SignalTimeframe, 0) + S2_ExpirationHours * 3600;
   int t = SendStopOrder(OP_BUYSTOP, lots, entry, sl, tp, S2_Magic, expiration);
   if(t > 0) s2BuyTicket = t;
}

void S2_ExecuteSell(double entry){
   entry = NormalizeDouble(entry, Digits);
   if(Bid < entry + S2_OrderDistPoints * Point) return;
   if(!ValidStopEntry(entry, false)) return;

   double tp = NormalizeDouble(entry - S2_TpPoints * Point, Digits);
   double sl = NormalizeDouble(entry + S2_SlPoints * Point, Digits);
   AdjustStops(entry, false, sl, tp);
   double lots = CalcRiskLots(S2_RiskPercent, sl - entry, false);
   if(lots <= 0) return;
   datetime expiration = iTime(Symbol(), SignalTimeframe, 0) + S2_ExpirationHours * 3600;
   int t = SendStopOrder(OP_SELLSTOP, lots, entry, sl, tp, S2_Magic, expiration);
   if(t > 0) s2SellTicket = t;
}

double S2_FindHigh(){
   double highestHigh = 0;
   for(int i = 0; i < 200; i++){
      double high = iHigh(Symbol(), SignalTimeframe, i);
      if(i > S2_BarsN && iHighest(Symbol(), SignalTimeframe, MODE_HIGH, S2_BarsN*2+1, i-S2_BarsN) == i){
         if(high > highestHigh) return high;
      }
      highestHigh = MathMax(high, highestHigh);
   }
   return -1;
}

double S2_FindLow(){
   double lowestLow = DBL_MAX;
   for(int i = 0; i < 200; i++){
      double low = iLow(Symbol(), SignalTimeframe, i);
      if(i > S2_BarsN && iLowest(Symbol(), SignalTimeframe, MODE_LOW, S2_BarsN*2+1, i-S2_BarsN) == i){
         if(low < lowestLow) return low;
      }
      lowestLow = MathMin(low, lowestLow);
   }
   return -1;
}

//---------------- S3: Donchian channel scalper ---------------------
void S3_OnTick(){
   int buyPos = 0, sellPos = 0, buyOrder = 0, sellOrder = 0;
   bool isBuyOrderUpdate = false, isSellOrderUpdate = false;

   int indexHighest = iHighest(Symbol(), SignalTimeframe, MODE_HIGH, S3_DcCandles, 0);
   int indexLowest  = iLowest(Symbol(), SignalTimeframe, MODE_LOW, S3_DcCandles, 0);
   double high = iHigh(Symbol(), SignalTimeframe, indexHighest);
   double low  = iLow(Symbol(), SignalTimeframe, indexLowest);
   double middle = low + (high - low) / 2;
   double trail = EffTrailDist(S3_TslPoints);

   for(int i = OrdersTotal()-1; i >= 0; i--){
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) continue;
      if(OrderSymbol() != Symbol() || OrderMagicNumber() != S3_Magic) continue;

      if(OrderType() == OP_BUY){
         buyPos = OrderTicket();
         RefreshRates(); trail = EffTrailDist(S3_TslPoints);   // v3.5.1
         if(Bid > OrderOpenPrice() + S3_TslTriggerPoints * Point){
            double sl = NormalizeDouble(Bid - trail, Digits);
            if(TrailOK(true, sl) && sl > OrderStopLoss() + Point/2 && (OrderTakeProfit() == 0 || sl < OrderTakeProfit()) && CanModifyTicket(OrderStopLoss(), OrderTakeProfit(), true)){
               if(!OrderModify(OrderTicket(), OrderOpenPrice(), sl, OrderTakeProfit(), 0, clrNONE)) ModifyFailed("S3", OrderTicket());
            }
         }
      }else if(OrderType() == OP_SELL){
         sellPos = OrderTicket();
         RefreshRates(); trail = EffTrailDist(S3_TslPoints);   // v3.5.1
         if(Ask < OrderOpenPrice() - S3_TslTriggerPoints * Point){
            double sl = NormalizeDouble(Ask + trail, Digits);
            if(TrailOK(false, sl) && (sl < OrderStopLoss() - Point/2 || OrderStopLoss() == 0) && (OrderTakeProfit() == 0 || sl > OrderTakeProfit()) && CanModifyTicket(OrderStopLoss(), OrderTakeProfit(), false)){
               if(!OrderModify(OrderTicket(), OrderOpenPrice(), sl, OrderTakeProfit(), 0, clrNONE)) ModifyFailed("S3", OrderTicket());
            }
         }
      }
   }

   int bars = iBars(Symbol(), SignalTimeframe);
   if(s3BarsTotal == bars) return;
   s3BarsTotal = bars;

   for(int i = OrdersTotal()-1; i >= 0; i--){
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) continue;
      if(OrderSymbol() != Symbol() || OrderMagicNumber() != S3_Magic) continue;

      if(OrderType() == OP_BUYSTOP){
         if(high < OrderOpenPrice()){
            if(OrderDelete(OrderTicket())) isBuyOrderUpdate = true;
         }else buyOrder = OrderTicket();
      }else if(OrderType() == OP_SELLSTOP){
         if(low > OrderOpenPrice()){
            if(OrderDelete(OrderTicket())) isSellOrderUpdate = true;
         }else sellOrder = OrderTicket();
      }
   }

   if((Bid < middle || isBuyOrderUpdate) && buyOrder <= 0 && buyPos <= 0){
      double tp = NormalizeDouble(high + S3_TpPoints * Point, Digits);
      double sl = NormalizeDouble(high - S3_SlPoints * Point, Digits);
      AdjustStops(high, true, sl, tp);
      double lots = CalcRiskLots(S3_RiskPercent, high - sl, true);
      if(lots > 0 && ValidStopEntry(high, true)) SendStopOrder(OP_BUYSTOP, lots, high, sl, tp, S3_Magic, 0);
   }else if((Bid > middle || isSellOrderUpdate) && sellOrder <= 0 && sellPos <= 0){
      double tp = NormalizeDouble(low - S3_TpPoints * Point, Digits);
      double sl = NormalizeDouble(low + S3_SlPoints * Point, Digits);
      AdjustStops(low, false, sl, tp);
      double lots = CalcRiskLots(S3_RiskPercent, sl - low, false);
      if(lots > 0 && ValidStopEntry(low, false)) SendStopOrder(OP_SELLSTOP, lots, low, sl, tp, S3_Magic, 0);
   }
}

//---------------- S4: MA slope-flip + volatility filter ------------
void S4_OnTick(){
   int bars = iBars(Symbol(), SignalTimeframe);
   if(s4BarsTotal >= bars) return;
   s4BarsTotal = bars;

   double ma1 = iMA(Symbol(), SignalTimeframe, S4_MaPeriods, 0, MODE_SMA, PRICE_CLOSE, 1);
   double ma2 = iMA(Symbol(), SignalTimeframe, S4_MaPeriods, 0, MODE_SMA, PRICE_CLOSE, 2);
   double bbU = iBands(Symbol(), SignalTimeframe, S4_BbPeriods, S4_BbDeviation, 0, PRICE_CLOSE, MODE_UPPER, 1);
   double bbL = iBands(Symbol(), SignalTimeframe, S4_BbPeriods, S4_BbDeviation, 0, PRICE_CLOSE, MODE_LOWER, 1);
   bool isBbMinDistance = bbU - bbL > Bid * S4_BbMinSize / 100;

   if(ma1 > ma2 && s4MaDirection <= 0){
      s4MaDirection = 1;
      S4_CloseOwn();
      if(isBbMinDistance) S4_Execute(true);
   }else if(ma1 < ma2 && s4MaDirection >= 0){
      s4MaDirection = -1;
      S4_CloseOwn();
      if(isBbMinDistance) S4_Execute(false);
   }
}

void S4_CloseOwn(){
   for(int i = OrdersTotal()-1; i >= 0; i--){
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) continue;
      if(OrderSymbol() != Symbol() || OrderMagicNumber() != S4_Magic) continue;
      if(OrderType() == OP_BUY){
         if(!OrderClose(OrderTicket(), OrderLots(), Bid, SlippagePoints, clrNONE)) Print("S4 close err ", GetLastError());
      }else if(OrderType() == OP_SELL){
         if(!OrderClose(OrderTicket(), OrderLots(), Ask, SlippagePoints, clrNONE)) Print("S4 close err ", GetLastError());
      }
   }
}

void S4_Execute(bool isBuy){
   double price = isBuy ? Ask : Bid;
   double slDist = price * S4_SlPercent / 100;
   double tp = 0, sl = 0;
   if(S4_TpPercent > 0) tp = NormalizeDouble(isBuy ? price + price * S4_TpPercent / 100 : price - price * S4_TpPercent / 100, Digits);
   if(S4_SlPercent > 0) sl = NormalizeDouble(isBuy ? price - slDist : price + slDist, Digits);
   AdjustStops(price, isBuy, sl, tp);
   double lots = CalcRiskLots(S4_RiskPercent, slDist, isBuy);
   if(lots > 0){ int t4 = OrderSend(Symbol(), isBuy ? OP_BUY : OP_SELL, lots, price, SlippagePoints, sl, tp, StratComment(S4_Magic), S4_Magic, 0, clrNONE); if(t4 < 0) Print("S4 err ", GetLastError()); }
}

//---------------- S5: Parabolic SAR flip ---------------------------
void S5_OnTick(){
   double sar1 = iSAR(Symbol(), SignalTimeframe, S5_Step, S5_Maximum, 1);
   double sar0 = iSAR(Symbol(), SignalTimeframe, S5_Step, S5_Maximum, 0);

   int bars = iBars(Symbol(), SignalTimeframe);
   if(s5BarsTotal != bars){
      double close0 = iClose(Symbol(), SignalTimeframe, 0);
      double close1 = iClose(Symbol(), SignalTimeframe, 1);

      if(close0 > sar0 && close1 < sar1){
         double dist = MathMax(MathAbs(close0 - sar0), 10*Point);
         double lots = CalcRiskLots(S5_RiskPercent, dist, true);
         if(lots > 0){ int t5 = OrderSend(Symbol(), OP_BUY, lots, Ask, SlippagePoints, 0, 0, StratComment(S5_Magic), S5_Magic, 0, clrNONE); if(t5 < 0) Print("S5 buy err ", GetLastError()); }
         s5BarsTotal = bars;
      }else if(close0 < sar0 && close1 > sar1){
         double dist = MathMax(MathAbs(sar0 - close0), 10*Point);
         double lots = CalcRiskLots(S5_RiskPercent, dist, false);
         if(lots > 0){ int t6 = OrderSend(Symbol(), OP_SELL, lots, Bid, SlippagePoints, 0, 0, StratComment(S5_Magic), S5_Magic, 0, clrNONE); if(t6 < 0) Print("S5 sell err ", GetLastError()); }
         s5BarsTotal = bars;
      }
   }

   double sl = NormalizeDouble(sar0, Digits);
   double minDist = MarketMinDist();
   for(int i = OrdersTotal()-1; i >= 0; i--){
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) continue;
      if(OrderSymbol() != Symbol() || OrderMagicNumber() != S5_Magic) continue;
      RefreshRates(); minDist = MarketMinDist();   // v3.5.1
      if(OrderType() == OP_BUY){
         if(TrailOK(true, sl) && sl < Bid - minDist && (sl > OrderStopLoss() + Point/2 || OrderStopLoss() == 0) && (OrderTakeProfit() == 0 || sl < OrderTakeProfit()) && CanModifyTicket(OrderStopLoss(), OrderTakeProfit(), true)){
            if(!OrderModify(OrderTicket(), OrderOpenPrice(), sl, OrderTakeProfit(), 0, clrNONE)) ModifyFailed("S5", OrderTicket());
         }
      }else if(OrderType() == OP_SELL){
         if(TrailOK(false, sl) && sl > Ask + minDist && (sl < OrderStopLoss() - Point/2 || OrderStopLoss() == 0) && (OrderTakeProfit() == 0 || sl > OrderTakeProfit()) && CanModifyTicket(OrderStopLoss(), OrderTakeProfit(), false)){
            if(!OrderModify(OrderTicket(), OrderOpenPrice(), sl, OrderTakeProfit(), 0, clrNONE)) ModifyFailed("S5", OrderTicket());
         }
      }
   }
}
