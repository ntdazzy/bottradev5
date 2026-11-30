#ifndef BOTVANG_AUTHOR_OBSERVER_PLANS
#define BOTVANG_AUTHOR_OBSERVER_PLANS
#include <BotVang/AuthorObserver/Journal.mqh>

struct RPlan
{
   RProvider provider;
   int seq,side,status;
   long known,expires;
   double source_entry,observed_entry,stop,target,atr;
   bool stop_trial,target_trial;
};
class RPlans
{
private:
   RPlan m_plans[];
   bool Save(RJournal &log,const string event,const string symbol,const RPlan &p,const MqlTick &q,const string detail)
   {
      return log.Write(event,symbol,p.provider,p.seq,p.known,q,p.side,p.source_entry,p.observed_entry,p.stop,p.target,p.atr,p.stop_trial,p.target_trial,detail);
   }
   double Rounded(const double raw,const double tick,const bool up)
   {
      double units=raw/tick,nearest=MathRound(units);
      if(MathAbs(units-nearest)<1e-8) units=nearest;
      return (up?MathCeil(units):MathFloor(units))*tick;
   }
   void SetTrialLevels(RPlan &p,const double tick)
   {
      if(p.provider==R_THREE_BAR) p.stop=Rounded(p.observed_entry-p.side*1.5*p.atr,tick,p.side==-1);
      if(p.target_trial) p.target=Rounded(p.observed_entry+p.side*3.0*p.atr,tick,p.side==1);
   }
public:
   void Reset(void) { ArrayResize(m_plans,0); }
   bool Add(const string symbol,const RProvider provider,const RSample &s,const MqlTick &q,const double tick,RJournal &log)
   {
      if(!(s.buy||s.sell)) return true;
      RPlan p; ZeroMemory(p); p.provider=provider; p.seq=s.seq; p.known=s.known; p.side=s.buy?1:-1;
      p.source_entry=s.entry; p.observed_entry=EMPTY_VALUE; p.stop=s.stop; p.target=s.target; p.atr=s.atr;
      p.stop_trial=provider==R_THREE_BAR; p.target_trial=provider!=R_CHANNEL;
      p.expires=provider==R_GIMMEE?s.working_until:0;
      if(!Save(log,"SOURCE_SIGNAL",symbol,p,q,"closed_candle; broker_order=false")) return false;
      if(q.time_msc<s.known || !RValid(p.atr) || p.atr<=0)
         return Save(log,"PLAN_UNAVAILABLE",symbol,p,q,"quote_before_known_or_missing_closed_atr");
      if(provider==R_GIMMEE)
      {
         if(p.expires==0) return Save(log,"PLAN_UNAVAILABLE",symbol,p,q,"current_working_candle_end_missing");
         if(q.time_msc>=p.expires) return Save(log,"PENDING_EXPIRED_BEFORE_OBSERVATION",symbol,p,q,"no_reconstructed_fill");
         if(p.side==1?p.source_entry<=q.ask:p.source_entry>=q.bid)
            return Save(log,"PENDING_NOT_POSTABLE",symbol,p,q,"entry_already_crossed; no_market_substitution");
         p.status=0;
      }
      else
      {
         p.observed_entry=p.side==1?q.ask:q.bid; p.status=1; SetTrialLevels(p,tick);
         double executable=p.side==1?q.bid:q.ask;
         if(p.side==1?p.target<=executable:p.target>=executable)
            return Save(log,"TARGET_ALREADY_CROSSED",symbol,p,q,"source_target_not_replaced");
         if(provider==R_THREE_BAR && (p.side==1?p.stop>=executable:p.stop<=executable))
            return Save(log,"TRIAL_STOP_NOT_POSTABLE",symbol,p,q,"same_study103_geometry; source_signal_retained");
         if(!Save(log,"OBSERVED_ENTRY",symbol,p,q,"quote_observation_not_broker_fill")) return false;
      }
      int size=ArraySize(m_plans); if(ArrayResize(m_plans,size+1)!=size+1) return false; m_plans[size]=p;
      return true;
   }
   bool Tick(const string symbol,const MqlTick &q,const double tick,RJournal &log)
   {
      for(int i=ArraySize(m_plans)-1;i>=0;i--)
      {
         RPlan p=m_plans[i]; bool done=false;
         if(p.status==0)
         {
            if(q.time_msc>=p.expires)
            { if(!Save(log,"PENDING_EXPIRED",symbol,p,q,"no_fill_observed")) return false; done=true; }
            else if(p.side==1?q.ask>=p.source_entry:q.bid<=p.source_entry)
            {
               p.observed_entry=p.side==1?q.ask:q.bid; p.status=1; SetTrialLevels(p,tick);
               if(!Save(log,"OBSERVED_ENTRY",symbol,p,q,"observed_pending_crossing_not_broker_fill")) return false;
            }
         }
         if(!done&&p.status==1)
         {
            double price=p.side==1?q.bid:q.ask;
            bool stopped=RValid(p.stop)&&(p.side==1?price<=p.stop:price>=p.stop);
            bool target=RValid(p.target)&&(p.side==1?price>=p.target:price<=p.target);
            if(stopped||target)
            {
               if(!Save(log,stopped?"OBSERVED_STOP":"OBSERVED_TARGET",symbol,p,q,"observed_exit_quote_not_broker_fill")) return false;
               done=true;
            }
         }
         if(done) ArrayRemove(m_plans,i,1); else m_plans[i]=p;
      }
      return true;
   }
   bool Warning(const string symbol,const RSample &s,const MqlTick &q,RJournal &log)
   {
      if(!s.false_break) return true;
      if(!log.Write("SOURCE_FALSE_BREAK",symbol,R_CHANNEL,s.warning_owner,s.known,q,s.direction,EMPTY_VALUE,EMPTY_VALUE,EMPTY_VALUE,EMPTY_VALUE,s.atr,false,false,"close_known_warning; no_fixed_price_stop")) return false;
      for(int i=ArraySize(m_plans)-1;i>=0;i--)
      {
         RPlan p=m_plans[i];
         if(p.provider==R_CHANNEL&&p.seq==s.warning_owner&&p.status==1&&q.time_msc>=s.known)
         {
            if(!Save(log,"OBSERVED_SOURCE_WARNING_EXIT",symbol,p,q,"warning_of_matching_source_owner")) return false;
            ArrayRemove(m_plans,i,1);
         }
      }
      return true;
   }
   int Size(void) const { return ArraySize(m_plans); }
};
#endif
