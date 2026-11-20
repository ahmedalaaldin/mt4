//+------------------------------------------------------------------+
//| PortfolioBuilder v3.5 - Red Eagle v2 slot (2026-11-08). Same code as the standalone MQL4 port RedEagle_v2.mq4 (itself a
//| line-by-line port of Red Eagle EA v2.mq5), every identifier prefixed RE_. Tested set baked in as defaults (within12, SL 52,
//| 1 % of equity). VPS best practices come from VPS_BP_RE.mqh with the tested values as defaults and BP_Magic = RE_Magic:
//| BP_Manage touches ONLY this slot's orders, and its entry wrappers are NOT installed (S2 / S3 keep the native
//| OrderSend / OrderModify; RE entries go out raw, exactly as in the tested MT5 build VPS_BP5 v1).
//| Interaction with S2 / S3: v3.4 has no shared cap, gate or pause - S2 / S3 track only their own magics - so the slot counts
//| against nothing. The only coupling is the account: S2 / S3 size from balance + free margin, RE from equity.
//+------------------------------------------------------------------+
#include <VPS_BP_RE.mqh>
#undef OnTick
#undef OrderSend
#undef OrderModify

input string  SectRE = "=== 7. RED EAGLE v2 SLOT (Stoch + RSI + MACD, VPS_BP managed) ===";  // .
input bool    RE_Enable          = true;          // Red Eagle slot on/off
input int     RE_Magic           = 597001;        // Red Eagle magic (BP_Magic must equal it)
input string  RE_Comment         = "PB RE Red Eagle";
input double  RE_MaxSpread       = 5;             // max spread, pips (x10 points), 0 = off
input int     RE_Max_Trades      = 1;             // max open RE positions
input int     RE_Lot_Method      = 1;             // 0 fixed lots, 1 auto (risk % of equity)
input double  RE_LotSize1        = 0.1;           // fixed lots (Lot_Method 0)
input double  RE_RiskAmount      = 1;             // risk % of equity on the stop
input double  RE_Min_Lots1       = 0.01;
input double  RE_Max_Lots1       = 100;
input double  RE_Fixed_Stoploss  = 52;            // pips
input double  RE_Fixed_Takeprofit = 40;           // pips
input int     RE_Entry_Signals_Within_X_Bars = 12;
input int     RE_Stoch_K = 5, RE_Stoch_D = 3;     // the MT5 original passes Stoch_D as the slowing too (kept)
input double  RE_Stoch_Overbought_Level = 80, RE_Stoch_Oversold_Level = 20;
input int     RE_RSI_Period = 14;
input int     RE_MACD_Fast = 12, RE_MACD_Slow = 26, RE_MACD_SMA = 9;
input double  RE_MACD_Min_Distance_Percent_From_0_Line = 15;
input int     RE_MACD_Max_Distance_Based_On_X_Bars = 50;

bool     RE_on = false, RE_AllowTrading = true;
datetime RE_BarTime = 0;
double   RE_Pips, RE_tick_value, RE_lot_step, RE_Min_Lots, RE_Max_Lots, RE_LotSize;
int      RE_lot_digits = 0;
int      RE_Last_Stoch_Direction = -1, RE_Last_RSI_Direction = -1, RE_Last_MACD_Direction = -1, RE_Last_Entry_Signal_Direction = -1;
datetime RE_Last_Stoch_Time = 0, RE_Last_RSI_Time = 0, RE_Last_MACD_Time = 0, RE_Last_Entry_Signal_Time = 0;
double   RE_Last_MACD_Max_Value = 0;
#define RE_SIGNAL_BAR 1                           // entry on new bar (Bar_Tick = Bar)


void RE_Init()
{
   RE_on = RE_Enable;
   if(RE_on && BP_Magic != RE_Magic)
   {  // BP_Magic 0 would let the VPS_BP management trail / close S2 and S3 orders too
      Print("RE slot DISABLED: BP_Magic ", BP_Magic, " must equal RE_Magic ", RE_Magic); RE_on = false;
   }
   RE_Pips = Point * 10;
   RE_Min_Lots = MathMax(RE_Min_Lots1, MarketInfo(Symbol(), MODE_MINLOT));
   RE_Max_Lots = MathMin(RE_Max_Lots1, MarketInfo(Symbol(), MODE_MAXLOT));
   RE_lot_step = MarketInfo(Symbol(), MODE_LOTSTEP);
   if(RE_lot_step == 0) RE_lot_step = 0.01;
   if(RE_lot_step == 0.1) RE_lot_digits = 1; else if(RE_lot_step == 0.01) RE_lot_digits = 2; else if(RE_lot_step == 0.001) RE_lot_digits = 3;
   RE_tick_value = MarketInfo(Symbol(), MODE_TICKVALUE);
}


double RE_Stoch(int mode, int shift) { return iStochastic(NULL, 0, RE_Stoch_K, RE_Stoch_D, RE_Stoch_D, MODE_SMA, 0, mode, shift); }
double RE_RSI(int shift)             { return iRSI(NULL, 0, RE_RSI_Period, PRICE_CLOSE, shift); }
double RE_MACD(int mode, int shift)  { return iMACD(NULL, 0, RE_MACD_Fast, RE_MACD_Slow, RE_MACD_SMA, PRICE_CLOSE, mode, shift); }


void RE_OnTick()
{
   if(!RE_on) return;
   BP_Manage();                                   // VPS_BP management of RE orders only (BP_Magic = RE_Magic)
   if(!RE_SessionOK())
      RE_AllowTrading = false;
   else
      RE_AllowTrading = !(MarketInfo(Symbol(), MODE_SPREAD) * Point > RE_MaxSpread * RE_Pips && RE_MaxSpread != 0);
   bool newBar = RE_BarTime < iTime(Symbol(), Period(), 0);
   if(newBar)
   {
      RE_Main(newBar);
      RE_BarTime = iTime(Symbol(), Period(), 0);
   }
}


void RE_Main(bool newBar)
{
   int dir = -1; datetime t0 = iTime(Symbol(), Period(), 0); int sb = RE_SIGNAL_BAR;
   double sMc = RE_Stoch(MODE_MAIN, sb), sSc = RE_Stoch(MODE_SIGNAL, sb), sMp = RE_Stoch(MODE_MAIN, sb + 1), sSp = RE_Stoch(MODE_SIGNAL, sb + 1);
   double rP = RE_RSI(sb + 1), rC = RE_RSI(sb);
   double mMp = RE_MACD(MODE_MAIN, sb + 1), mMc = RE_MACD(MODE_MAIN, sb), mSp = RE_MACD(MODE_SIGNAL, sb + 1), mSc = RE_MACD(MODE_SIGNAL, sb);
   double mMax = RE_MaxMACD(newBar, mMc);

   if(sMc >= RE_Stoch_Overbought_Level && sSc >= RE_Stoch_Overbought_Level)
   { if(sMp < RE_Stoch_Overbought_Level || sSp < RE_Stoch_Overbought_Level) { RE_Last_Stoch_Direction = OP_SELL; RE_Last_Stoch_Time = t0; } }
   else if(sMc <= RE_Stoch_Oversold_Level && sSc <= RE_Stoch_Oversold_Level)
   { if(sMp > RE_Stoch_Oversold_Level || sSp > RE_Stoch_Oversold_Level) { RE_Last_Stoch_Direction = OP_BUY; RE_Last_Stoch_Time = t0; } }

   if(rP >= 50 && rC <= 50)      { RE_Last_RSI_Direction = OP_SELL; RE_Last_RSI_Time = t0; }
   else if(rP <= 50 && rC >= 50) { RE_Last_RSI_Direction = OP_BUY;  RE_Last_RSI_Time = t0; }

   double mMin = mMax * RE_MACD_Min_Distance_Percent_From_0_Line / 100;
   if(mMc >= mMin && mSc >= mMin)
   { if(mMp >= mSp && mMc <= mSc) { RE_Last_MACD_Direction = OP_SELL; RE_Last_MACD_Time = t0; } }
   else if(mMc <= -mMin && mSc <= -mMin)
   { if(mMp <= mSp && mMc >= mSc) { RE_Last_MACD_Direction = OP_BUY; RE_Last_MACD_Time = t0; } }

   if(RE_Last_Stoch_Time <= RE_Last_RSI_Time && RE_Last_Stoch_Time <= RE_Last_MACD_Time)
      if(RE_Last_RSI_Time == t0 || RE_Last_MACD_Time == t0)
         if(RE_Last_Stoch_Direction == RE_Last_RSI_Direction && RE_Last_Stoch_Direction == RE_Last_MACD_Direction)
            if(iBarShift(Symbol(), Period(), RE_Last_Stoch_Time) <= RE_Entry_Signals_Within_X_Bars - 1)
            { RE_Last_Entry_Signal_Direction = RE_Last_Stoch_Direction; RE_Last_Entry_Signal_Time = iTime(Symbol(), Period(), sb); }

   if(RE_Last_Entry_Signal_Direction != -1 && RE_Last_Entry_Signal_Time == iTime(Symbol(), Period(), sb)) dir = RE_Last_Entry_Signal_Direction;

   if(dir != -1)
   {
      RE_LotSize = RE_Lots(RE_Fixed_Stoploss * RE_Pips / Point);
      if(RE_AllowTrading && RE_Count() < RE_Max_Trades && RE_NewOrderAllowed())
      {
         RE_Last_Entry_Signal_Direction = -1; RE_Last_Entry_Signal_Time = 0;
         RE_Send(dir);
      }
   }
}


int RE_Send(int dir)
{
   RefreshRates();
   double price = dir == OP_BUY ? Ask : Bid;
   double sl = dir == OP_BUY ? Bid - RE_Fixed_Stoploss * RE_Pips : Ask + RE_Fixed_Stoploss * RE_Pips;
   double tp = dir == OP_BUY ? Ask + RE_Fixed_Takeprofit * RE_Pips : Bid - RE_Fixed_Takeprofit * RE_Pips;
   if(RE_Fixed_Stoploss == 0) sl = 0;
   if(RE_Fixed_Takeprofit == 0) tp = 0;
   ResetLastError();
   if(AccountFreeMarginCheck(Symbol(), dir, RE_LotSize) <= 0 || GetLastError() == 134) { Print("RE not enough money for ", RE_LotSize); return(-1); }
   if(!RE_VolumeLimitOK(RE_LotSize)) return(-1);
   int t = OrderSend(Symbol(), dir, RE_LotSize, NormalizeDouble(price, Digits), 0, NormalizeDouble(sl, Digits), NormalizeDouble(tp, Digits),
                     RE_Comment, RE_Magic, 0, dir == OP_BUY ? clrBlue : clrRed);
   if(t < 0) Print("RE_Send error ", GetLastError());
   return(t);
}


double RE_Lots(double stoplossPts)
{
   double lots = 0;
   if(stoplossPts != 0 && RE_tick_value != 0) lots = AccountEquity() * RE_RiskAmount / 100 / stoplossPts / RE_tick_value;
   lots = int(lots / RE_lot_step) * RE_lot_step;
   if(RE_Lot_Method == 0 || stoplossPts == 0) lots = int(RE_LotSize1 / RE_lot_step) * RE_lot_step;
   lots = NormalizeDouble(lots, RE_lot_digits);
   if(lots < RE_Min_Lots) lots = RE_Min_Lots; else if(lots > RE_Max_Lots) lots = RE_Max_Lots;
   return(lots);
}


int RE_Count()
{
   int n = 0;
   for(int i = OrdersTotal() - 1; i >= 0; i--)
      if(OrderSelect(i, SELECT_BY_POS, MODE_TRADES) && OrderType() <= OP_SELL && OrderMagicNumber() == RE_Magic && OrderSymbol() == Symbol()) n++;
   return(n);
}


bool RE_VolumeLimitOK(double lot)
{
   double lim = SymbolInfoDouble(Symbol(), SYMBOL_VOLUME_LIMIT), lots = 0;
   for(int i = OrdersTotal() - 1; i >= 0; i--)
      if(OrderSelect(i, SELECT_BY_POS, MODE_TRADES) && OrderSymbol() == Symbol()) lots += OrderLots();
   if(lot + lots > lim && lim != 0) { Print("RE max symbol volume limit ", lim, " reached"); return(false); }
   return(true);
}


bool RE_NewOrderAllowed()
{
   int mx = (int)AccountInfoInteger(ACCOUNT_LIMIT_ORDERS);
   return(mx == 0 || OrdersTotal() < mx);
}


bool RE_SessionOK()
{
   datetime o0, c0;
   if(!SymbolInfoSessionTrade(Symbol(), (ENUM_DAY_OF_WEEK)DayOfWeek(), 0, o0, c0)) return(true);
   MqlDateTime o, c; TimeToStruct(o0, o); TimeToStruct(c0, c);
   datetime st = StringToTime(TimeToString(TimeCurrent(), TIME_DATE) + " " + (string)o.hour + ":" + (string)o.min);
   datetime sp = StringToTime(TimeToString(TimeCurrent(), TIME_DATE) + " " + (string)c.hour + ":" + (string)c.min);
   if(c.hour == 0 && c.min == 0) sp += 86400;
   if(st == sp) return(true);
   return(TimeCurrent() >= st && TimeCurrent() <= sp);
}


double RE_MaxMACD(bool newBar, double cur)
{
   cur = MathAbs(cur);
   if(!newBar) RE_Last_MACD_Max_Value = MathMax(RE_Last_MACD_Max_Value, cur);
   else
   {
      RE_Last_MACD_Max_Value = cur;
      for(int i = RE_SIGNAL_BAR + 1; i < MathMin(iBars(Symbol(), Period()), RE_MACD_Max_Distance_Based_On_X_Bars + RE_SIGNAL_BAR); i++)
         RE_Last_MACD_Max_Value = MathMax(RE_Last_MACD_Max_Value, MathAbs(RE_MACD(MODE_MAIN, i)));
   }
   return(RE_Last_MACD_Max_Value);
}
