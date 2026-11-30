#ifndef WAVE3_TYPES_MQH
#define WAVE3_TYPES_MQH
#define WAVE3_VERSION "WAVE3-SETUP1-OBSERVE-1"
#define WAVE3_OBSERVE_ONLY 1
const bool OBSERVE_ONLY=true;
const string W3_SYMBOL="XAUUSDm";

// Binary layout shared with Python: 7 little-endian eight-byte fields.
struct W3Bar { long t; double o,h,l,c,volume,spread; };
struct W3Quote { long t; double bid,ask; };
struct W3Values
  {
   double atr,ema20,ema50,rsi,bb_low,bb_high,bb_width,bb_pos;
   double sum,sum2,up,down;
   bool ready;
  };
struct W3M5 { W3Bar b; int first,last; W3Values v; };
struct W3Pivot
  {
   bool valid;
   int index,kind,rank;
   long formed,known;
   double price,buffer;
  };
struct W3Signal
  {
   string id;
   int side,waves,opposite_waves;
   long known;
   W3Pivot h1,h2,l1,l2,anchor;
   W3Values v;
   bool family_a,family_b,rsi_pass,ema_pass,bb_pass,width_pass;
   double directional_rsi,directional_bb,sl,pullback_ratio,breakout_ratio;
   bool b2,v2;
   string pullback_status,volume_status;
  };
struct W3Basket
  {
   string signal_id,status;
   bool active,unresolved,r_valid;
   int side,trail_updates,rejected_pre_entry;
   long entry_ms,deadline_ms,hit1_ms,hit2_ms,exit_ms,release_ms,last_quote_ms;
   double entry,initial_stop,stop,risk,remaining,realized,r,mfe,mae;
  };

string W3D(const double value) { return value==EMPTY_VALUE || !MathIsValidNumber(value)?"":DoubleToString(value,16); }
string W3N(const double value) { string s=W3D(value); return s==""?"null":s; }
string W3T(const long seconds) { return TimeToString((datetime)seconds,TIME_DATE|TIME_SECONDS); }
string W3UTC(const long ms) { return W3T(ms/1000)+StringFormat(".%03dZ",(int)(ms%1000)); }
string W3Side(const int side) { return side>0?"BUY":"SELL"; }
string W3PivotId(const W3Pivot &p)
  { return p.valid?(p.kind>0?"H":"L")+"|"+W3T(p.formed)+"|"+W3T(p.known):""; }
void W3EmptyBasket(W3Basket &p)
  { ZeroMemory(p); p.status="FLAT"; p.hit1_ms=-1; p.hit2_ms=-1; p.r=EMPTY_VALUE; p.release_ms=-1; }
bool W3ValidQuote(const W3Quote &q)
  { return q.t>0 && MathIsValidNumber(q.bid) && MathIsValidNumber(q.ask) && q.bid>0 && q.ask>=q.bid; }
void W3Error(const string module,const string event,const string detail)
  {
   int error=GetLastError(); PrintFormat("[WAVE3][%s][%s] error=%d %s",module,event,error,detail);
   string safe=detail;StringReplace(safe,";","|");StringReplace(safe,"\r"," ");StringReplace(safe,"\n"," ");
   int f=FileOpen("Wave3\\observer_errors.csv",FILE_READ|FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,0,CP_UTF8);
   if(f==INVALID_HANDLE) return;
   if(FileSize(f)==0) FileWriteString(f,"time_ms;time_utc;module;event;error;detail;END\r\n");
   FileSeek(f,0,SEEK_END);long now=(long)TimeGMT()*1000;
   FileWriteString(f,(string)now+";"+W3UTC(now)+";"+module+";"+event+";"+(string)error+";"+safe+";END\r\n");
   FileFlush(f);FileClose(f);
  }
#endif
