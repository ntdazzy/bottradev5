#ifndef BOTVANG_AUTHOR_PORTFOLIO_SOURCES
#define BOTVANG_AUTHOR_PORTFOLIO_SOURCES
#include <BotVang/AuthorObserver/Gimmee.mqh>
#include <BotVang/AuthorObserver/ThreeBar.mqh>
#include <BotVang/AuthorObserver/Channel.mqh>
#include <BotVang/AuthorCandidates/Reversal123.mqh>
#include <BotVang/AuthorCandidates/InstitutionalTrap.mqh>
#include <BotVang/AuthorCandidates/TrendSignals.mqh>
#include <BotVang/AuthorCandidates/SwingSignals.mqh>
#include <BotVang/AuthorCandidates/RetestBreak.mqh>
#include <BotVang/AuthorCandidates/ReclaimedBlock.mqh>
#include <BotVang/AuthorCandidates/SwingTests.mqh>
#include <BotVang/AuthorCandidates/EightyPercent.mqh>
#include <BotVang/AuthorPortfolio/Catalogue.mqh>

class PFrame
{
private:
   CInstantFvg m_fvg;
   CInstitutionalTrap m_trap;
   CReclaimedBlock m_reclaimed;
   CRetestBreak m_retest;
   CReversal123 m_reversal;
   CRsiFailure m_rsi;
   CRubberBand m_rubber;
   CSuperTrend m_trend;
   CSwingTests m_swing;
   RThreeBar m_three;
   RChannel m_channel;
   RGimmee m_gimmee;
   CEightyPercent m_eighty;
public:
   int provider,source,minutes;
   ENUM_TIMEFRAMES tf;
   bool ready;
   long last_open;
   void Init(const PDefinition &d)
   {
      provider=d.id; source=d.source; minutes=d.minutes;
      tf=minutes==60?PERIOD_H1:minutes==15?PERIOD_M15:minutes==5?PERIOD_M5:PERIOD_M1;
      ready=false; last_open=-1;
      if(source==1) m_fvg.Reset(); else if(source==2) m_trap.Reset(); else if(source==3) m_reclaimed.Reset();
      else if(source==4) m_retest.Reset(); else if(source==5) m_reversal.Reset(); else if(source==6) m_rsi.Reset();
      else if(source==7) m_rubber.Reset(); else if(source==8) m_trend.Reset(); else if(source==9) m_swing.Reset();
      else if(source==10) m_three.Reset(); else if(source==11) m_channel.Reset(); else if(source==12) m_gimmee.Reset();
      else if(source==13) m_eighty.Reset();
   }
   void Step(const RBar &b,const double tick,RSample &s)
   {
      if(source==1) m_fvg.Step(b,s); else if(source==2) m_trap.Step(b,s); else if(source==3) m_reclaimed.Step(b,s);
      else if(source==4) m_retest.Step(b,s); else if(source==5) m_reversal.Step(b,s); else if(source==6) m_rsi.Step(b,s);
      else if(source==7) m_rubber.Step(b,s); else if(source==8) m_trend.Step(b,s); else if(source==9) m_swing.Step(b,s);
      else if(source==10) m_three.Step(b,s); else if(source==11) m_channel.Step(b,s); else if(source==12) m_gimmee.Step(b,tick,s);
      else if(source==13) m_eighty.Step(b,minutes,s); else RClear(s);
      last_open=b.opened;
   }
};
#endif
