#property strict
#include <BotVang/AuthorDemo/Runtime.mqh>
input string InpRun="";
input bool InpCloseTerminal=true;
int passed=0,failed=0;
void Check(const bool yes,const string name)
{
   if(yes) passed++; else { failed++; PrintFormat("[AUTHOR_DEMO_TEST] event=FAIL case=%s",name); }
}
MqlTick Quote(const double bid,const double ask)
{ MqlTick q; ZeroMemory(q); q.bid=bid; q.ask=ask; q.time_msc=100000; q.time=100; return q; }
DPlan Plan(const int provider,const int side,const long known)
{
   DPlan p; ZeroMemory(p); p.provider=provider; p.seq=10; p.known=known; p.side=side; p.status=D_WAIT;
   p.source_entry=100; p.atr=2; p.stop=provider==R_CHANNEL?EMPTY_VALUE:95; p.target=110; p.volume=.01; p.fill=EMPTY_VALUE;
   return p;
}
void OnStart(void)
{
   if(!DSafeName(InpRun)) { Print("[AUTHOR_DEMO_TEST] event=FAILED type=run_required"); if(InpCloseTerminal) TerminalClose(1); return; }
   DSpec spec; ZeroMemory(spec); spec.tick=.01; spec.point=.01; spec.min_volume=.01; spec.max_volume=100; spec.step=.01;
   Check(DVolume(.01,spec),"min_lot"); Check(!DVolume(.005,spec),"below_min"); Check(!DVolume(.015,spec),"off_step");
   Check(!DSafeName("../x")&&!DSafeName("a/b")&&!DSafeName("")&&DSafeName("demo_123"),"safe_names");
   Check(DPriceGrid(105.01,spec)&&!DPriceGrid(105.005,spec),"broker_price_grid");
   DConfig c; c.mode=0; c.lot=.01; c.start_balance=200; c.last4=6162; c.enabled=true; c.symbol="FIXTURE"; c.account_key=DHash("unit_only");
   Check(StringLen(c.account_key)==64,"sha256_key");
   Check(DPermission(c,ACCOUNT_TRADE_MODE_DEMO,12346162,ACCOUNT_MARGIN_MODE_RETAIL_HEDGING,c.account_key),"authorized_demo");
   Check(!DPermission(c,ACCOUNT_TRADE_MODE_REAL,12346162,ACCOUNT_MARGIN_MODE_RETAIL_HEDGING,c.account_key),"real_account_refused");
   Check(!DPermission(c,ACCOUNT_TRADE_MODE_CONTEST,12346162,ACCOUNT_MARGIN_MODE_RETAIL_HEDGING,c.account_key),"contest_refused");
   Check(!DPermission(c,ACCOUNT_TRADE_MODE_DEMO,12346616,ACCOUNT_MARGIN_MODE_RETAIL_HEDGING,c.account_key),"wrong_login_refused");
   Check(!DPermission(c,ACCOUNT_TRADE_MODE_DEMO,12346162,ACCOUNT_MARGIN_MODE_RETAIL_NETTING,c.account_key),"netting_refused");
   Check(!DPermission(c,ACCOUNT_TRADE_MODE_DEMO,12346162,ACCOUNT_MARGIN_MODE_RETAIL_HEDGING,"wrong"),"changed_server_refused");
   c.enabled=false; Check(!DPermission(c,ACCOUNT_TRADE_MODE_DEMO,12346162,ACCOUNT_MARGIN_MODE_RETAIL_HEDGING,c.account_key),"disabled_refused");
   c.enabled=true;
   Check(DClassify(true,TRADE_RETCODE_DONE)==D_ACCEPTED&&DClassify(true,TRADE_RETCODE_PLACED)==D_ACCEPTED,"accepted_not_fill");
   Check(DClassify(false,TRADE_RETCODE_DONE)==D_UNCERTAIN,"false_api_not_fill");
   Check(DClassify(false,TRADE_RETCODE_TIMEOUT)==D_UNCERTAIN&&DClassify(false,TRADE_RETCODE_CONNECTION)==D_UNCERTAIN,"unknown_no_resend");
   Check(DClassify(true,TRADE_RETCODE_NO_MONEY)==D_NO_SEND,"money_rejection_retained");
   Check(DClassify(true,TRADE_RETCODE_DONE_PARTIAL)==D_ACCEPTED,"partial_not_topped_up");
   MqlTick q=Quote(100,101); DPlan p=Plan(R_THREE_BAR,1,0); DLevels(p,101,.01);
   Check(p.stop==98&&p.target==107,"threebar_buy_trial_from_fill");
   DPlan sell=Plan(R_THREE_BAR,-1,0); DLevels(sell,100,.01);
   Check(sell.stop==103&&sell.target==94,"threebar_sell_trial_from_fill");
   DPlan g=Plan(R_GIMMEE,1,0); DLevels(g,105,.01); Check(g.stop==95&&g.target==111,"gimmee_fixed_source_stop_trial_target");
   DPlan channel=Plan(R_CHANNEL,1,0); DLevels(channel,101,.01);
   channel.action_number=1; string one=DCloseToken(channel); channel.action_number=2;
   Check(one!=DCloseToken(channel)&&StringLen(DCloseToken(channel))<=31,"unique_close_attempt_for_lost_reply");
   Check(channel.stop==EMPTY_VALUE&&channel.target==110,"channel_no_added_stop_or_target");
   channel.status=D_OPEN; channel.position_id=123; channel.fill=101;
   RSample warning; RClear(warning); warning.false_break=1; warning.warning_owner=10; warning.known=100;
   Check(DWarningFor(channel,warning,100),"owned_warning_at_known_time");
   Check(!DWarningFor(channel,warning,99),"future_warning_refused");
   warning.warning_owner=11; Check(!DWarningFor(channel,warning,100),"other_owner_warning_refused"); warning.warning_owner=10;
   Check(DPriceExit(channel,Quote(80,81))==D_NONE,"channel_price_drop_not_added_stop");
   Check(DPriceExit(channel,Quote(110,111))==D_TARGET,"channel_target_by_bid");
   channel.exit_requested=true; channel.exit_reason=D_TARGET;
   Check(!DWarningFor(channel,warning,100),"target_exit_priority_even_when_broker_close_rejected");
   channel.exit_requested=false; channel.status=D_ENTERING; Check(DWarningFor(channel,warning,100),"warning_retained_while_entry_reply_pending");
   channel.status=D_WAIT; Check(!DWarningFor(channel,warning,100),"warning_not_applied_to_unfilled_plan");
   Check(DPriceExit(sell,Quote(93,94))==D_TARGET&&DPriceExit(sell,Quote(102,103))==D_STOP,"sell_exit_by_ask");
   channel.status=D_WAIT; Check(DValidPlan(p)&&DValidPlan(channel),"valid_plans");
   channel.stop=95; Check(!DValidPlan(channel),"channel_added_stop_invalid"); channel.stop=EMPTY_VALUE;
   Check(DProviderAllowed(c,p)&&!DProviderAllowed(c,channel),"asset_membership");
   c.mode=1; Check(DProviderAllowed(c,channel)&&!DProviderAllowed(c,p),"btc_membership"); c.mode=0;
   string why=""; Check(DPostable(p,q,spec,why),"unchanged_levels_postable");
   spec.stop_distance=5; Check(!DPostable(p,q,spec,why)&&why=="ORIGINAL_LEVELS_NOT_POSTABLE","never_widen_broker_stop"); spec.stop_distance=0;
   q=Quote(108,109); Check(!DPostable(p,q,spec,why)&&why=="TARGET_ALREADY_CROSSED","crossed_target_not_fake_win"); q=Quote(100,101);
   c.enabled=false; DBroker broker; MqlTradeResult result; p.status=D_ENTERING;
   Check(broker.Send(c,p,0,q,result,why)==D_NO_SEND&&result.order==0&&result.deal==0,"actual_send_gate_disabled_no_orders"); c.enabled=true; p.status=D_WAIT;
   c.folder="ResearchSignals\\demo123\\tests\\"+InpRun+"\\roundtrip";
   DStore first,other; DHeader h; DPlan plans[]; bool restored=false;
   Check(first.Open(c,h,plans,restored)&&!restored,"new_store");
   Check(!other.Open(c,h,plans,restored),"exclusive_owner"); other.Close();
   h.seed[0]=123000; h.last_open[0]=456000; h.seq[0]=11; h.hash[0]=42; ArrayResize(plans,2);
   plans[0]=p; plans[1]=g; plans[1].known=60000;
   Check(first.Save(h,plans),"atomic_save"); first.Close();
   DHeader back; DPlan saved[]; Check(other.Open(c,back,saved,restored)&&restored,"restart_restores");
   Check(ArraySize(saved)==2&&back.seq[0]==11&&saved[0].target==107&&saved[1].stop==95,"restored_exact_levels"); other.Close();
   DConfig wrong=c; wrong.last4=6616; Check(!other.Open(wrong,back,saved,restored),"restart_wrong_account"); other.Close();
   wrong=c; wrong.mode=1; Check(!other.Open(wrong,back,saved,restored),"restart_wrong_mode"); other.Close();
   wrong=c; wrong.lot=.02; Check(!other.Open(wrong,back,saved,restored),"restart_changed_lot"); other.Close();
   wrong=c; wrong.start_balance=800; Check(!other.Open(wrong,back,saved,restored),"restart_changed_start_balance"); other.Close();
   int file=FileOpen(c.folder+"\\state.bin",FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON);
   if(file!=INVALID_HANDLE) { FileSeek(file,80,SEEK_SET); FileWriteInteger(file,123456789,INT_VALUE); FileFlush(file); FileClose(file); }
   Check(file!=INVALID_HANDLE&&!other.Open(c,back,saved,restored),"corrupt_snapshot_refused"); other.Close();
   c.folder="ResearchSignals\\demo123\\tests\\"+InpRun+"\\duplicates";
   Check(first.Open(c,h,plans,restored),"duplicate_fixture_open"); ArrayResize(plans,2); plans[0]=p; plans[1]=p;
   Check(first.Save(h,plans),"duplicate_fixture_saved"); first.Close();
   Check(!other.Open(c,back,saved,restored),"duplicate_signal_on_restore_refused"); other.Close();
   c.folder="ResearchSignals\\demo123\\tests\\"+InpRun+"\\rejected";
   Check(first.Open(c,h,plans,restored),"rejected_fixture_open"); ArrayResize(plans,1); plans[0]=p; plans[0].status=D_REJECTED; plans[0].atr=EMPTY_VALUE;
   Check(first.Save(h,plans),"rejected_missing_atr_saved"); first.Close();
   Check(other.Open(c,back,saved,restored)&&saved[0].atr==EMPTY_VALUE,"rejected_reason_does_not_break_restart"); other.Close();
   string output="ResearchSignals\\demo123\\tests\\"+InpRun+"\\result.csv";
   file=FileOpen(output,FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(file!=INVALID_HANDLE) { FileWrite(file,"pass","fail","authority"); FileWrite(file,passed,failed,"PURE_FUNCTIONS_AND_REAL_FILES_NO_ORDERS"); FileFlush(file); FileClose(file); }
   else failed++;
   PrintFormat("[AUTHOR_DEMO_TEST] event=TOTAL pass=%d fail=%d authority=PURE_FUNCTIONS_AND_REAL_FILES_NO_ORDERS",passed,failed);
   if(InpCloseTerminal) TerminalClose(failed==0?0:1);
}
