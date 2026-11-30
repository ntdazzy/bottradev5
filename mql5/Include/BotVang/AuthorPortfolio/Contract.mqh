#ifndef BOTVANG_AUTHOR_PORTFOLIO_CONTRACT
#define BOTVANG_AUTHOR_PORTFOLIO_CONTRACT
#include <BotVang/AuthorObserver/Contract.mqh>
#include <BotVang/AuthorPortfolio/Catalogue.mqh>

enum DStatus { D_WAIT=0,D_ENTERING=1,D_OPEN=2,D_EXITING=3,D_REJECTED=4,D_DONE=5 };
enum DReply { D_NO_SEND=0,D_ACCEPTED=1,D_UNCERTAIN=2 };
enum DExit { D_NONE=0,D_STOP=1,D_TARGET=2,D_WARNING=3,D_PROBE_CLOSE=4 };
struct DPlan
{
   int provider,seq,side,status,exit_reason,last_action,action_number;
   long known,expires,request_ms;
   double source_entry,request_price,fill,stop,target,atr,volume,exit_sent_volume,closed_net;
   ulong entry_order,position_id,ticket,action_order,action_deal;
   uint retcode;
   bool protection_ready,exit_requested,request_rejected;
#ifdef BOTVANG_AUTHOR_PROTECTION
   double initial_stop,initial_target,initial_volume,partial_volume;
   bool risk_ready,breakeven_armed,partial_done;
#endif
};
struct DHeader
{
   int version,mode,last4,count;
   double lot,start_balance;
   long seed[26],last_open[26];
   uint hash[26];
   int seq[26];
#ifdef BOTVANG_AUTHOR_PROTECTION
   double breakeven_r,partial_r;
   int partial_percent;
   bool use_breakeven;
#endif
};
struct DConfig
{
   string symbol,folder,account_key;
   int mode,last4;
   double lot,start_balance;
   bool enabled;
#ifdef BOTVANG_AUTHOR_PROTECTION
   double breakeven_r,partial_r;
   int partial_percent;
   bool use_breakeven;
#endif
};
struct DSpec
{
   double tick,point,min_volume,max_volume,step,stop_distance;
   int digits;
   long filling,execution,trade_mode,order_flags;
};
string DHash(const string text)
{
   uchar bytes[],key[],out[];
   int n=StringToCharArray(text,bytes,0,WHOLE_ARRAY,CP_UTF8); if(n>0) ArrayResize(bytes,n-1);
   if(CryptEncode(CRYPT_HASH_SHA256,bytes,key,out)!=32) return "";
   string result=""; for(int i=0;i<32;i++) result+=StringFormat("%02x",out[i]); return result;
}
bool DSafeName(const string value)
{
   if(StringLen(value)<1||StringLen(value)>64) return false;
   for(int i=0;i<StringLen(value);i++)
   {
      ushort c=StringGetCharacter(value,i);
      if(!((c>='0'&&c<='9')||(c>='A'&&c<='Z')||(c>='a'&&c<='z')||c=='_'||c=='-')) return false;
   }
   return true;
}
bool DCandleDue(const long last_open,const int minutes,const long quote_ms)
{ return quote_ms>=last_open+(long)minutes*120000; }
long DHistoryFloor(const long quote_ms)
{ return quote_ms>=1785542400000?1785542400000:0; }
int DSource(const int provider) { return provider>=1&&provider<=26?PDefinitions[provider-1].source:0; }
bool DStopTrial(const int provider) { return provider>=1&&provider<=26&&PDefinitions[provider-1].stop_mode==1; }
bool DTargetTrial(const int provider) { return provider>=1&&provider<=26&&PDefinitions[provider-1].target_mode!=2; }
string DName(const int provider) { return provider>=1&&provider<=26?PDefinitions[provider-1].name:"SESSION"; }
ulong DMagic(const int provider) { return (ulong)(2026101112600+provider); }
string DToken(const DPlan &p) { return StringFormat("P126:%d:%I64d:%d",p.provider,p.known/1000,p.side); }
string DCloseToken(const DPlan &p) { return DToken(p)+"X"+(string)p.action_number; }
double DRound(const double price,const double tick,const bool up)
{
   double units=price/tick,nearest=MathRound(units);
   if(MathAbs(units-nearest)<1e-8) units=nearest;
   return (up?MathCeil(units):MathFloor(units))*tick;
}
void DLevels(DPlan &p,const double fill,const double tick)
{
#ifdef BOTVANG_AUTHOR_PROTECTION
   double previous_stop=p.stop;
#endif
   p.fill=fill;
   if(p.provider<1||p.provider>26) return;
   PDefinition d=PDefinitions[p.provider-1];
   if(d.stop_mode==1) p.stop=DRound(fill-p.side*d.stop_ratio*p.atr,tick,p.side==-1);
   if(d.target_mode==0) p.target=DRound(fill+p.side*d.target_ratio*p.atr,tick,p.side==1);
   else if(d.target_mode==1) p.target=DRound(fill+p.side*MathAbs(fill-p.stop)*d.target_ratio,tick,p.side==1);
#ifdef BOTVANG_AUTHOR_PROTECTION
   if(p.breakeven_armed&&p.risk_ready)
   {
      double at_entry=DRound(fill,tick,p.side==1);
      p.stop=p.side==1?MathMax(previous_stop,at_entry):MathMin(previous_stop,at_entry);
      p.target=p.initial_target;
   }
#endif
}
bool DPermission(const DConfig &c,const long account_mode,const long login,const long margin_mode,const string account_key)
{
   return c.enabled && account_mode==ACCOUNT_TRADE_MODE_DEMO && c.last4>0 && login%10000==c.last4 &&
          margin_mode==ACCOUNT_MARGIN_MODE_RETAIL_HEDGING && account_key==c.account_key;
}
bool DValidPlan(const DPlan &p)
{
   if(p.provider<1||p.provider>26||p.side*p.side!=1||p.status<D_WAIT||p.status>D_DONE||
      p.known<0||!MathIsValidNumber(p.volume)||p.volume<0||!MathIsValidNumber(p.closed_net)) return false;
   if(p.status==D_REJECTED) return true;
   if(!RValid(p.atr)||p.atr<=0) return false;
   if(!RValid(p.source_entry)||p.source_entry<=0||!RValid(p.target)||p.target<=0) return false;
   if(PDefinitions[p.provider-1].stop_mode==2) { if(p.stop!=EMPTY_VALUE) return false; }
   else if(!RValid(p.stop)||p.stop<=0) return false;
   if(p.status==D_OPEN||p.status==D_EXITING) if(!RValid(p.fill)||p.fill<=0||p.position_id==0||p.volume<=0) return false;
#ifdef BOTVANG_AUTHOR_PROTECTION
   if(p.risk_ready&&(!RValid(p.initial_volume)||p.initial_volume<=0||!RValid(p.initial_stop)||
      !RValid(p.initial_target)||p.side*(p.fill-p.initial_stop)<=0)) return false;
   if(p.breakeven_armed&&!p.risk_ready) return false;
#endif
   return true;
}
bool DProviderAllowed(const DConfig &c,const DPlan &p)
{ return p.provider>=1&&p.provider<=26&&PDefinitions[p.provider-1].mode==c.mode; }
string DExitName(const int reason)
{
   return reason==D_STOP?"STOP":reason==D_TARGET?"TARGET":reason==D_WARNING?"SOURCE_WARNING":reason==D_PROBE_CLOSE?"PROBE_CLOSE":"NONE";
}
int DPriceExit(const DPlan &p,const MqlTick &q)
{
   double price=p.side==1?q.bid:q.ask;
   if(RValid(p.stop)&&p.side*(price-p.stop)<=0) return D_STOP;
   if(RValid(p.target)&&p.side*(price-p.target)>=0) return D_TARGET;
   return D_NONE;
}
bool DWarningFor(const DPlan &p,const RSample &s,const long quote_ms,const int provider)
{
   return p.provider==provider&&s.false_break&&s.known<=quote_ms&&(DSource(p.provider)==11||DSource(p.provider)==13)&&p.seq==s.warning_owner&&
      (p.status==D_OPEN||p.status==D_ENTERING)&&
      !(p.exit_requested&&(p.exit_reason==D_STOP||p.exit_reason==D_TARGET));
}
uint DBarHash(const uint initial,const RBar &b)
{
   string text=StringFormat("%I64d|%I64d|%.17g|%.17g|%.17g|%.17g|%.17g",b.opened,b.known,b.o,b.h,b.l,b.c,b.volume);
   uint h=initial; for(int i=0;i<StringLen(text);i++) h=(h^(uint)StringGetCharacter(text,i))*16777619; return h;
}
#endif
