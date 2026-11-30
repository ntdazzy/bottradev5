#property strict
#include <BotVang/AuthorObserver/Plans.mqh>
#include <BotVang/AuthorObserver/Contract.mqh>
input string InpSession="";
input bool InpCloseTerminal=true;
int passed=0,failed=0;
void Check(const bool condition,const string name)
{
   if(condition) passed++; else { failed++; PrintFormat("[AUTHOR_TEST] event=FAIL case=%s",name); }
}
MqlTick Quote(const long time,const double bid,const double ask)
{
   MqlTick q; ZeroMemory(q); q.time_msc=time; q.time=(datetime)(time/1000); q.bid=bid; q.ask=ask; return q;
}
RSample Signal(const int seq,const int side,const long known,const double entry,const double stop,const double target)
{
   RSample s; RClear(s); s.seq=seq; s.known=known; s.buy=side==1; s.sell=side==-1; s.direction=side;
   s.entry=entry; s.stop=stop; s.target=target; s.atr=2; return s;
}
void OnStart(void)
{
   RJournal log;
   if(!log.Open(InpSession,"SYNTHETIC_FIXTURE")) { Print("[AUTHOR_TEST] event=FAILED type=journal_open"); return; }
   RPlans plans; plans.Reset(); MqlTick q=Quote(0,100,101);
   RSample s=Signal(0,1,0,105,95,EMPTY_VALUE); s.working_until=300000;
   Check(plans.Add("FIXTURE",R_GIMMEE,s,q,0.01,log)&&plans.Size()==1,"gimmee_post_original_levels");
   q=Quote(1,104,105); Check(plans.Tick("FIXTURE",q,0.01,log)&&plans.Size()==1,"gimmee_ask_cross_observed");
   q=Quote(2,111,112); Check(plans.Tick("FIXTURE",q,0.01,log)&&plans.Size()==0,"gimmee_target3_atr_after_fill");
   plans.Reset(); q=Quote(0,100,101); s=Signal(1,1,0,105,95,EMPTY_VALUE); s.working_until=300000;
   Check(plans.Add("FIXTURE",R_GIMMEE,s,q,0.01,log),"instant_stop_setup");
   q=Quote(1,94,105); Check(plans.Tick("FIXTURE",q,0.01,log)&&plans.Size()==0,"same_quote_spread_loss_retained");
   plans.Reset(); q=Quote(0,100,101); s=Signal(2,1,0,105,95,EMPTY_VALUE); s.working_until=300000;
   Check(plans.Add("FIXTURE",R_GIMMEE,s,q,0.01,log),"expiry_setup");
   q=Quote(300000,104,105); Check(plans.Tick("FIXTURE",q,0.01,log)&&plans.Size()==0,"expiry_exclusive_before_crossing");
   plans.Reset(); q=Quote(1000000,100,101); s=Signal(3,1,0,105,95,EMPTY_VALUE); s.working_until=1300000;
   Check(plans.Add("FIXTURE",R_GIMMEE,s,q,0.01,log)&&plans.Size()==1,"gap_uses_actual_next_candle_not_known_plus5m");
   q=Quote(1000001,104,105); Check(plans.Tick("FIXTURE",q,0.01,log)&&plans.Size()==1,"gap_pending_can_cross_observed_price");
   q=Quote(1000002,94,95); Check(plans.Tick("FIXTURE",q,0.01,log)&&plans.Size()==0,"gap_original_stop");
   plans.Reset(); q=Quote(0,100,101); s=Signal(4,1,0,100,EMPTY_VALUE,110);
   Check(plans.Add("FIXTURE",R_CHANNEL,s,q,0.01,log)&&plans.Size()==1,"channel_no_fixed_price_stop");
   RSample warning; RClear(warning); warning.false_break=1; warning.warning_owner=99; warning.known=1; warning.direction=1;
   q=Quote(1,80,81); Check(plans.Tick("FIXTURE",q,0.01,log)&&plans.Size()==1,"channel_wick_or_price_drop_is_not_added_stop");
   Check(plans.Warning("FIXTURE",warning,q,log)&&plans.Size()==1,"warning_cannot_close_other_owner");
   warning.warning_owner=4; Check(plans.Warning("FIXTURE",warning,q,log)&&plans.Size()==0,"owned_close_warning");
   plans.Reset(); q=Quote(0,100,101); s=Signal(5,1,0,100,EMPTY_VALUE,110);
   Check(plans.Add("FIXTURE",R_CHANNEL,s,q,0.01,log),"target_warning_priority_setup");
   q=Quote(1,110,111); warning.warning_owner=5;
   Check(plans.Tick("FIXTURE",q,0.01,log)&&plans.Warning("FIXTURE",warning,q,log)&&plans.Size()==0,"actual_target_precedes_same_quote_warning");
   plans.Reset(); q=Quote(0,100,101); s=Signal(6,-1,0,95,105,EMPTY_VALUE); s.working_until=300000;
   Check(plans.Add("FIXTURE",R_GIMMEE,s,q,0.01,log),"sell_pending_setup");
   q=Quote(1,95,96); Check(plans.Tick("FIXTURE",q,0.01,log)&&plans.Size()==1,"sell_uses_bid_entry");
   q=Quote(2,88,89); Check(plans.Tick("FIXTURE",q,0.01,log)&&plans.Size()==0,"sell_uses_ask_target_exit");
   plans.Reset(); q=Quote(0,100,101); s=Signal(7,1,0,100,EMPTY_VALUE,EMPTY_VALUE);
   Check(plans.Add("FIXTURE",R_THREE_BAR,s,q,0.01,log)&&plans.Size()==1,"threebar_trial_levels_only");
   q=Quote(1,98,99); Check(plans.Tick("FIXTURE",q,0.01,log)&&plans.Size()==0,"threebar_trial_stop_at1point5_atr");
   plans.Reset(); q=Quote(0,106,107); s=Signal(8,1,0,105,95,EMPTY_VALUE); s.working_until=300000;
   Check(plans.Add("FIXTURE",R_GIMMEE,s,q,0.01,log)&&plans.Size()==0,"already_crossed_pending_not_market_substituted");
   q=Quote(0,100,101); s=Signal(9,1,0,100,EMPTY_VALUE,100);
   Check(plans.Add("FIXTURE",R_CHANNEL,s,q,0.01,log)&&plans.Size()==0,"already_crossed_target_not_fake_win");
   log.Close(); PrintFormat("[AUTHOR_TEST] event=TOTAL pass=%d fail=%d synthetic_not_profit=true",passed,failed);
   if(InpCloseTerminal) TerminalClose(failed==0?0:1);
}
