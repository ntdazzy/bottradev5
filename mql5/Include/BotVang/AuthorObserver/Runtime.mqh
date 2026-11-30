#ifndef BOTVANG_AUTHOR_OBSERVER_RUNTIME
#define BOTVANG_AUTHOR_OBSERVER_RUNTIME
#include <BotVang/AuthorObserver/Gimmee.mqh>
#include <BotVang/AuthorObserver/ThreeBar.mqh>
#include <BotVang/AuthorObserver/Channel.mqh>
#include <BotVang/AuthorObserver/Plans.mqh>

class RFrame
{
private:
   RGimmee m_gimmee;
   RThreeBar m_three;
   RChannel m_channel;
public:
   RProvider provider;
   ENUM_TIMEFRAMES tf;
   bool ready;
   long last_open;
   string last_error;
   void Init(const RProvider p)
   {
      provider=p; tf=p==R_GIMMEE?PERIOD_M5:p==R_THREE_BAR?PERIOD_M15:PERIOD_M1;
      ready=false; last_open=-1; last_error=""; m_gimmee.Reset(); m_three.Reset(); m_channel.Reset();
   }
   void Step(const RBar &b,const double tick,RSample &s)
   {
      if(provider==R_GIMMEE) m_gimmee.Step(b,tick,s);
      else if(provider==R_THREE_BAR) m_three.Step(b,s); else m_channel.Step(b,s);
      last_open=b.opened;
   }
};

class RRuntime
{
private:
   string m_symbol;
   bool m_gold;
   double m_tick;
   long m_last_quote;
   RFrame m_frames[2];
   RPlans m_plans;
   RJournal m_log;
   void Error(RFrame &f,const string reason,const int code)
   {
      if(f.last_error==reason) return;
      f.last_error=reason; PrintFormat("[AUTHOR_OBSERVER] module=Runtime event=DATA_FAILED source=%s type=%s code=%d",RName(f.provider),reason,code);
   }
   RBar Convert(const MqlRates &r,const ENUM_TIMEFRAMES tf)
   {
      RBar b; b.opened=(long)r.time*1000; b.known=b.opened+(long)PeriodSeconds(tf)*1000;
      b.o=r.open; b.h=r.high; b.l=r.low; b.c=r.close; b.volume=(double)r.tick_volume; return b;
   }
   bool Warm(RFrame &f,const MqlTick &q)
   {
      MqlRates bars[]; ArraySetAsSeries(bars,false); ResetLastError();
      int count=CopyRates(m_symbol,f.tf,0,1501,bars);
      if(count<=0) { Error(f,"history_unavailable",GetLastError()); return true; }
      int used=0; RSample s; long first=0;
      for(int i=0;i<count;i++)
      {
         RBar b=Convert(bars[i],f.tf); if(b.known>q.time_msc) continue;
         if(used==0) first=b.opened; f.Step(b,m_tick,s); used++;
      }
      if(used==0) { Error(f,"no_closed_candles",0); return true; }
      f.ready=true; f.last_error="";
      return m_log.Write("SOURCE_WARMED",m_symbol,f.provider,used,first,q,0,EMPTY_VALUE,EMPTY_VALUE,EMPTY_VALUE,EMPTY_VALUE,EMPTY_VALUE,false,false,
                         "history_only; no_past_signals_or_fills_replayed");
   }
   bool Advance(RFrame &f,const MqlTick &q)
   {
      MqlRates bars[]; ArraySetAsSeries(bars,false); ResetLastError();
      datetime from=(datetime)(f.last_open/1000),until=(datetime)(q.time_msc/1000);
      int count=CopyRates(m_symbol,f.tf,from,until,bars);
      if(count<0) { Error(f,"new_candles_unavailable",GetLastError()); return true; }
      int latest=-1;
      for(int i=0;i<count;i++) if((long)bars[i].time*1000+(long)PeriodSeconds(f.tf)*1000<=q.time_msc) latest=i;
      for(int i=0;i<count;i++)
      {
         RBar b=Convert(bars[i],f.tf); if(b.opened<=f.last_open||b.known>q.time_msc) continue;
         RSample s; f.Step(b,m_tick,s);
         if(f.provider==R_GIMMEE && count>0)
         {
            RBar working=Convert(bars[count-1],f.tf);
            if(working.opened<=q.time_msc && working.known>q.time_msc) s.working_until=working.known;
         }
         if(!m_plans.Warning(m_symbol,s,q,m_log)) return false;
         if(i<latest && (s.buy||s.sell))
         {
            if(!m_log.Write("LATE_SOURCE_OBSERVATION",m_symbol,f.provider,s.seq,s.known,q,s.buy?1:-1,s.entry,EMPTY_VALUE,s.stop,s.target,s.atr,
                            f.provider==R_THREE_BAR,f.provider!=R_CHANNEL,"catchup_candle; missing_quote_path_not_reconstructed")) return false;
         }
         else if(!m_plans.Add(m_symbol,f.provider,s,q,m_tick,m_log)) return false;
      }
      return true;
   }
public:
   bool Init(const string symbol,const string session,const bool gold)
   {
      m_symbol=symbol; m_gold=gold; m_last_quote=-1; m_plans.Reset();
      if(_Symbol!=symbol) { PrintFormat("[AUTHOR_OBSERVER] module=Runtime event=INIT_FAILED type=wrong_chart expected=%s actual=%s",symbol,_Symbol); return false; }
      m_tick=SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_SIZE);
      if(m_tick<=0) { Print("[AUTHOR_OBSERVER] module=Runtime event=INIT_FAILED type=missing_tick_size"); return false; }
      m_frames[0].Init(gold?R_GIMMEE:R_CHANNEL); if(gold) m_frames[1].Init(R_THREE_BAR);
      if(!m_log.Open(session,symbol)) return false;
      Print("[AUTHOR_OBSERVER] event=READY authority=OBSERVE_ONLY broker_orders=false native_tradingview_parity=false"); return true;
   }
   void Tick(void)
   {
      MqlTick q; ResetLastError();
      if(!SymbolInfoTick(m_symbol,q)||q.bid<=0||q.ask<q.bid||q.time_msc<m_last_quote)
      { PrintFormat("[AUTHOR_OBSERVER] module=Runtime event=QUOTE_FAILED type=invalid_quote code=%d",GetLastError()); return; }
      m_last_quote=q.time_msc;
      // Existing observed targets/stops are checked before a newly known close warning.
      bool ok=m_plans.Tick(m_symbol,q,m_tick,m_log);
      for(int i=0;i<(m_gold?2:1)&&ok;i++)
      {
         if(!m_frames[i].ready) ok=Warm(m_frames[i],q); else ok=Advance(m_frames[i],q);
      }
      if(ok) ok=m_plans.Tick(m_symbol,q,m_tick,m_log);
      if(!ok) { Print("[AUTHOR_OBSERVER] module=Runtime event=STOPPED type=journal_failed"); ExpertRemove(); return; }
      Comment("CHỈ GHI TÍN HIỆU - KHÔNG GỬI LỆNH\n",m_gold?"Vàng: Gimmee 5 phút / Ba nến 15 phút":"BTC: Channel 1 phút",
              "\nMốc thử được ghi riêng. Kế hoạch đang theo dõi: ",m_plans.Size(),"\nChưa kiểm khớp sàn hoặc lợi nhuận giá mới.");
   }
   void Close(void) { m_log.Close(); Comment(""); }
};
#endif
