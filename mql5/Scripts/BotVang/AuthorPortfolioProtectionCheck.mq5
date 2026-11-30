#define BOTVANG_AUTHOR_PROTECTION
#define OnStart OriginalBrokerOnStart
#include "AuthorPortfolioBrokerCheck.mq5"
#undef OnStart
#include <BotVang/AuthorPortfolio/Store.mqh>
#include <BotVang/AuthorPortfolio/Panel.mqh>

DConfig ProfitConfig(void)
{
   DConfig c=Config(); c.lot=.03; c.use_breakeven=true; c.breakeven_r=c.partial_r=1; c.partial_percent=50; return c;
}
DPlan FilledPlan(const int side=1)
{
   DPlan p=Plan(1,side); p.status=D_OPEN; p.ticket=900; p.position_id=777; p.volume=.03;
   DLevels(p,101.37,.01); p.initial_stop=p.stop; p.initial_target=p.target; p.initial_volume=.03;
   p.risk_ready=true; p.protection_ready=true; return p;
}
void ProfitDecisions(void)
{
   DConfig c=ProfitConfig(); DSpec s; ZeroMemory(s); s.step=s.min_volume=.01; s.max_volume=100; s.tick=.01;
   Check(DProfitSettings(c),"valid_profit_settings");
   c.breakeven_r=0; Check(!DProfitSettings(c),"zero_trigger_refused"); c.breakeven_r=1;
   c.partial_percent=99; Check(!DProfitSettings(c),"unknown_partial_choice_refused"); c.partial_percent=50;
   Check(DPartialVolume(.01,.01,50,s)==0,"001_cannot_split_no_automatic_lot_increase");
   Check(DPartialVolume(.03,.03,30,s)==0,"003_30_percent_below_minimum");
   Check(Near(DPartialVolume(.03,.03,50,s),.01),"003_half_closes001_not0015");
   Check(Near(DPartialVolume(.03,.03,70,s),.02),"003_70_percent_closes002");
   Check(Near(DPartialVolume(.05,.05,70,s),.03),"005_70_percent_rounds_down");
   Check(DPartialVolume(.03,.01,50,s)==0,"never_leave_invalid_remainder");
   DPlan p=FilledPlan(); MqlTick q=Quote(); q.bid=103.36; q.ask=103.46;
   Check(!DBreakevenDue(c,p,q),"buy_uses_bid_below_one_r");
   q.bid=103.37; q.ask=103.47; Check(DBreakevenDue(c,p,q),"buy_one_r_from_actual_fill");
   Check(!DBreakevenDue(c,p,q,false),"unreconciled_state_cannot_arm_breakeven");
   Check(!DPartialDue(c,p,q),"partial_waits_for_breakeven_confirmation");
   p.breakeven_armed=true; p.stop=p.fill; p.protection_ready=false;
   Check(!DPartialDue(c,p,q),"accepted_stop_reply_is_not_confirmation");
   p.protection_ready=true; Check(DPartialDue(c,p,q)&&!DBreakevenDue(c,p,q),"confirmed_stop_allows_one_partial");
   Check(!DPartialDue(c,p,q,false),"unreconciled_state_cannot_send_partial");
   p.partial_done=true; Check(!DPartialDue(c,p,q),"partial_not_repeated");
   DLevels(p,p.fill,.01); Check(Near(p.stop,101.37)&&Near(p.target,107.37),"snapshot_does_not_restore_old_stop_or_shrink_target");
   q.bid=p.target; q.ask=q.bid+.1; Check(!DPartialDue(c,p,q)&&DPriceExit(p,q)==D_TARGET,"original_target_has_priority");
   p=FilledPlan(-1); q.ask=99.38; q.bid=99.28; Check(!DBreakevenDue(c,p,q),"sell_uses_ask_below_one_r");
   q.ask=99.37; q.bid=99.27; Check(DBreakevenDue(c,p,q),"sell_one_r_from_actual_fill");
   p.risk_ready=false; Check(!DBreakevenDue(c,p,q),"no_original_stop_no_invented_risk");
   p=FilledPlan(); q=Quote(); q.time_msc=p.known-1; q.bid=104; q.ask=104.1;
   Check(!DBreakevenDue(c,p,q),"future_known_time_refused");
   c.use_breakeven=false; p=FilledPlan(); q.time_msc=p.known;
   Check(DPartialDue(c,p,q),"partial_can_be_enabled_without_breakeven");
}
void PartialBroker(void)
{
   ResetFixture(); DBroker b; DConfig c=ProfitConfig(); DPlan p=FilledPlan(); Position(p,.03); History(p);
   positions[0].sl=p.fill; positions[0].tp=p.target; deals[0].volume=.03;
   p.breakeven_armed=true; p.stop=p.fill; p.status=D_EXITING; p.last_action=3; p.action_number=1;
   p.exit_sent_volume=.03; p.partial_volume=.015; p.request_ms=fixture_time;
   MqlTick q=Quote(); q.bid=104; q.ask=104.1; MqlTradeResult r; string why;
   Check(b.Send(c,p,3,q,r,why)==D_ACCEPTED&&Near(last_request.volume,.015)&&last_request.comment==DCloseToken(p),"partial_sends_only_intended_volume_with_unique_token");
   p.protection_ready=false; int before=sends;
   Check(b.Send(c,p,3,q,r,why)==D_NO_SEND&&sends==before,"unconfirmed_breakeven_never_partial_closes"); p.protection_ready=true;
   q.time_msc+=6000;
   p.partial_volume=.0005; Check(b.Send(c,p,3,q,r,why)==D_NO_SEND&&sends==before,"invalid_partial_step_no_send"); p.partial_volume=.015;
   q.time_msc+=6000; q.bid=102.37; q.ask=102.47;
   Check(b.Send(c,p,3,q,r,why)==D_NO_SEND&&sends==before,"profit_below_trigger_no_stale_partial"); q.bid=104; q.ask=104.1;
   active_order_count=1; active_orders[0].ticket=501; active_orders[0].magic=DMagic(p.provider); active_orders[0].comment=DToken(p);
   q.time_msc+=6000;
   Check(b.Send(c,p,3,q,r,why)==D_NO_SEND&&sends==before,"entry_order_still_active_no_partial"); active_order_count=0;
   bool changed,settled; double net;
   p.action_order=502; p.action_deal=702; History(p,true); deals[0].volume=.03; deals[1].volume=.01;
   positions[0].volume=.02;
   active_order_count=1; active_orders[0].ticket=502; active_orders[0].magic=DMagic(p.provider); active_orders[0].comment=DCloseToken(p);
   Check(!b.Snapshot(c,p,changed,settled,net,why)&&!p.partial_done&&p.status==D_EXITING,"partial_active_order_waits_no_resend"); active_order_count=0;
   positions[0].volume=.03;
   Check(!b.Snapshot(c,p,changed,settled,net,why)&&!p.partial_done,"partial_stale_position_waits_no_resend"); positions[0].volume=.02;
   Check(b.Snapshot(c,p,changed,settled,net,why)&&changed&&!settled&&p.partial_done&&p.status==D_OPEN&&Near(p.volume,.02),"confirmed_partial_fill_not_topped_up");
   Check(Near(p.stop,101.37)&&Near(p.target,107.37)&&p.protection_ready,"confirmed_partial_keeps_breakeven_and_final_target");
   Check(Near(p.closed_net,2.32)&&Near(net,2.32),"open_position_accounts_partial_profit_and_fees");
   Check(!DPartialDue(c,p,q),"confirmed_partial_is_permanently_one_shot");
   connected=false; Check(!b.Snapshot(c,p,changed,settled,net,why),"disconnect_does_not_clear_partial_state"); connected=true;
   positions[0].price=102;
   Check(!b.Snapshot(c,p,changed,settled,net,why)&&why=="FILL_CHANGED_AFTER_PROFIT_MANAGEMENT","changed_fill_after_management_refused");
   ResetFixture(); p=FilledPlan(); p.breakeven_armed=true; p.stop=p.fill; Position(p,.03); History(p);
   positions[0].sl=99.37; positions[0].tp=107.37;
   Check(b.Snapshot(c,p,changed,settled,net,why)&&!p.protection_ready&&Near(p.stop,p.fill),"server_old_stop_detected_without_forgetting_breakeven_intent");
   positions[0].sl=p.fill;
   Check(b.Snapshot(c,p,changed,settled,net,why)&&p.protection_ready,"server_breakeven_is_confirmed_from_position");
   positions[0].sl=p.fill+.5;
   Check(b.Snapshot(c,p,changed,settled,net,why)&&p.protection_ready&&Near(p.stop,p.fill+.5),"better_server_stop_never_loosened_by_reconciliation");
   p.stop=p.fill; positions[0].sl=p.fill+.6;
   q.time_msc+=6000;
   Check(b.Send(c,p,1,q,r,why)==D_ACCEPTED&&Near(last_request.sl,p.fill+.6),"better_server_stop_never_loosened_between_snapshot_and_send");
   ResetFixture(); DBroker uncertain; p=FilledPlan(); p.breakeven_armed=true; p.stop=p.fill; Position(p,.03);
   p.status=D_EXITING; p.last_action=3; p.exit_sent_volume=.03; p.partial_volume=.015; p.action_number=1;
   send_ok=false; send_code=TRADE_RETCODE_TIMEOUT;
   Check(uncertain.Send(c,p,3,q,r,why)==D_UNCERTAIN&&p.status==D_EXITING&&!p.partial_done,"partial_timeout_remains_pending_not_confirmed");
   ResetFixture(); p=FilledPlan(); Position(p,.02); History(p);
   Check(b.Snapshot(c,p,changed,settled,net,why)&&p.partial_done,"external_partial_disables_additional_automatic_partial");
}
void ProfitPanel(void)
{
   DPanel panel; DPanelData d; ZeroMemory(d); d.symbol="XAUUSD"; d.mode=0; d.last4=6162;
   d.lot=.03; d.methods=DAllMethods(0); d.status="Mẫu kiểm tra - không gửi lệnh";
   d.profit_settings="Dời dừng: 1.0R | Chốt trước: 50% / 1.0R";
   d.closed=12.34; d.floating=-2.1; d.balance=212.34; d.equity=210.24; d.done=5; d.wins=3; d.losses=2; d.active=1;
   panel.Draw(d);
   Check(ObjectGetString(0,"BV133.profitsettings",OBJPROP_TEXT)==d.profit_settings,"chart_shows_actual_profit_settings");
   Sleep(300);
   Check(ChartScreenShot(0,InpRun+"_profit_panel.png",960,720,ALIGN_LEFT),"profit_settings_chart_screenshot");
   panel.Close();
}
void ProfitRestart(void)
{
   DConfig c=ProfitConfig(); c.folder="ResearchSignals\\portfolio126\\checks\\"+InpRun+"\\profit_state";
   DStore a,b; DHeader h,k; DPlan plans[],back[]; bool restored=false;
   Check(a.Open(c,h,plans,restored)&&!restored,"profit_state_new_store");
   ArrayResize(plans,2); plans[0]=FilledPlan(); plans[0].breakeven_armed=true; plans[0].stop=plans[0].fill;
   plans[0].partial_done=true; plans[0].volume=.02; plans[0].closed_net=2.32;
   plans[1]=FilledPlan(-1); plans[1].known++; plans[1].status=D_EXITING; plans[1].last_action=3;
   plans[1].partial_volume=.01; plans[1].exit_sent_volume=.03; plans[1].action_number=3; plans[1].action_order=502;
   Check(a.Save(h,plans),"profit_state_saved_before_send"); a.Close();
   Check(b.Open(c,k,back,restored)&&restored&&k.version==14401&&ArraySize(back)==2,"profit_state_restart_same_settings");
   Check(back[0].breakeven_armed&&back[0].partial_done&&Near(back[0].closed_net,2.32)&&Near(back[0].initial_stop,99.37),"profit_state_keeps_original_risk_done_partial_and_cash");
   Check(back[1].status==D_EXITING&&back[1].last_action==3&&back[1].action_order==502&&Near(back[1].partial_volume,.01),"profit_state_keeps_uncertain_partial_intent"); b.Close();
   c.partial_percent=70;
   Check(!b.Open(c,k,back,restored),"restart_changed_profit_settings_refused"); b.Close();
}
void OnStart(void)
{
   if(!DSafeName(InpRun)) { if(InpCloseTerminal) TerminalClose(1); return; }
   string root="ResearchSignals\\portfolio126\\checks\\"+InpRun+"\\";
   if(FileIsExist(root+"result.csv",FILE_COMMON)) { if(InpCloseTerminal) TerminalClose(1); return; }
   output=FileOpen(root+"cases.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(output==INVALID_HANDLE) { if(InpCloseTerminal) TerminalClose(1); return; }
   FileWrite(output,"case","passed"); PInitCatalogue(); Sending(); Reconciliation(); ProfitDecisions(); PartialBroker(); ProfitRestart(); ProfitPanel();
   FileFlush(output); FileClose(output);
   int f=FileOpen(root+"result.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(f!=INVALID_HANDLE) { FileWrite(f,"pass","fail","authority"); FileWrite(f,passed,failed,"FAKE_BROKER_APIS_PROFIT_MANAGEMENT_NO_REAL_ORDERS"); FileFlush(f); FileClose(f); }
   else failed++;
   PrintFormat("[PORTFOLIO_PROTECTION_CHECK] event=TOTAL pass=%d fail=%d",passed,failed);
   if(InpCloseTerminal) TerminalClose(failed==0?0:1);
}
