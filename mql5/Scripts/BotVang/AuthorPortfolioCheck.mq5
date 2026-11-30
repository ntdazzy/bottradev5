#property strict
#include <BotVang/AuthorPortfolio/Runtime.mqh>
input string InpRun="";
input string InpManifest="";
input string InpLevels="";
input bool InpCloseTerminal=true;
int passed=0,failed=0,case_file=INVALID_HANDLE;
void Check(const bool yes,const string name)
{
   if(yes) passed++; else { failed++; PrintFormat("[PORTFOLIO_CHECK] event=FAIL case=%s",name); }
   if(case_file!=INVALID_HANDLE) FileWrite(case_file,name,(int)yes);
}
MqlTick Quote(const double bid,const double ask)
{ MqlTick q; ZeroMemory(q); q.bid=bid; q.ask=ask; q.time_msc=1791676800000; return q; }
DPlan Plan(const int provider,const int side,const long known)
{
   DPlan p; ZeroMemory(p); p.provider=provider; p.seq=10; p.side=side; p.known=known; p.status=D_WAIT;
   p.source_entry=100; p.atr=2; p.stop=PDefinitions[provider-1].stop_mode==2?EMPTY_VALUE:side==1?95:105;
   p.target=side==1?110:90; p.fill=EMPTY_VALUE; p.volume=.01; return p;
}
void Units(void)
{
   DSpec spec; ZeroMemory(spec); spec.tick=spec.point=.01; spec.min_volume=spec.step=.01; spec.max_volume=100;
   Check(DVolume(.01,spec)&&!DVolume(.005,spec)&&!DVolume(.015,spec),"fixed_lot_and_step");
   Check(DPriceGrid(105.01,spec)&&!DPriceGrid(105.005,spec),"exact_broker_grid");
   Check(DSafeName("unit_126")&&!DSafeName("../x")&&!DSafeName("a/b")&&!DSafeName(""),"safe_names");
   Check(DHistoryFloor(1791676800000)==1785542400000&&DHistoryFloor(1778880000000)==0,"live_history_excludes_unopened_july");
   Check(DColdFrom(1791676800000,1,11)==1791676800000-360000000,"short_frame_request_does_not_fetch_whole_august_to_october");
   Check(DColdFrom(1791676800000,1,13)==1791676800000-604800000,"full_utc_sessions_for_eighty_bootstrap");
   Check(DColdFrom(1791676800000,60,8)==1785542400000,"hour_frame_never_requests_forbidden_july");
   DConfig c; c.mode=0; c.symbol="FIXTURE"; c.account_key=DHash("unit_only_126");
   c.last4=6162; c.lot=.01; c.start_balance=809.66; c.enabled=true;
   Check(DPermission(c,ACCOUNT_TRADE_MODE_DEMO,12346162,ACCOUNT_MARGIN_MODE_RETAIL_HEDGING,c.account_key),"authorized_existing_demo");
   Check(!DPermission(c,ACCOUNT_TRADE_MODE_REAL,12346162,ACCOUNT_MARGIN_MODE_RETAIL_HEDGING,c.account_key),"real_refused");
   Check(!DPermission(c,ACCOUNT_TRADE_MODE_CONTEST,12346162,ACCOUNT_MARGIN_MODE_RETAIL_HEDGING,c.account_key),"contest_refused");
   Check(!DPermission(c,ACCOUNT_TRADE_MODE_DEMO,12346616,ACCOUNT_MARGIN_MODE_RETAIL_HEDGING,c.account_key),"wrong_login_refused");
   Check(!DPermission(c,ACCOUNT_TRADE_MODE_DEMO,12346162,ACCOUNT_MARGIN_MODE_RETAIL_NETTING,c.account_key),"netting_refused");
   Check(!DPermission(c,ACCOUNT_TRADE_MODE_DEMO,12346162,ACCOUNT_MARGIN_MODE_RETAIL_HEDGING,"wrong"),"wrong_server_key_refused");
   c.enabled=false; Check(!DPermission(c,ACCOUNT_TRADE_MODE_DEMO,12346162,ACCOUNT_MARGIN_MODE_RETAIL_HEDGING,c.account_key),"disabled_refused"); c.enabled=true;
   Check(DClassify(true,TRADE_RETCODE_DONE)==D_ACCEPTED&&DClassify(true,TRADE_RETCODE_DONE_PARTIAL)==D_ACCEPTED,"accepted_and_partial_not_assumed_full");
   Check(DClassify(false,TRADE_RETCODE_DONE)==D_UNCERTAIN&&DClassify(false,TRADE_RETCODE_TIMEOUT)==D_UNCERTAIN,"lost_reply_no_resend");
   Check(DClassify(true,TRADE_RETCODE_NO_MONEY)==D_NO_SEND,"insufficient_money_retained");
   int gold=0,btc=0;
   for(int i=0;i<26;i++)
   {
      PDefinition d=PDefinitions[i]; string tag="provider_"+(string)d.id;
      Check(d.id==i+1&&d.source>=1&&d.source<=13,"catalogue_id_"+tag);
      PFrame frame; frame.Init(d); Check(PeriodSeconds(frame.tf)==d.minutes*60,"native_timeframe_"+tag);
      Check(!DCandleDue(1000,d.minutes,1000+(long)d.minutes*120000-1)&&DCandleDue(1000,d.minutes,1000+(long)d.minutes*120000),"next_closed_boundary_"+tag);
      DPlan p=Plan(d.id,1,1791676800000),sell=Plan(d.id,-1,p.known); DLevels(p,101,.01); DLevels(sell,100,.01);
      Check(DProviderAllowed(c,p)==(d.mode==0),"asset_membership_"+tag);
      Check(DValidPlan(p)&&DValidPlan(sell),"valid_both_directions_"+tag);
      Check(DRecoveryRejects(p)==(d.source!=12),"recovery_does_not_send_old_market_signal_"+tag);
      p.status=D_ENTERING; Check(!DRecoveryRejects(p),"uncertain_entry_is_reconciled_not_rejected_"+tag); p.status=D_WAIT;
      Check(DToken(p)!=DToken(sell)&&StringLen(DToken(p))<=31&&StringLen(DToken(sell))<=31,"direction_identity_"+tag);
      p.action_number=123456; Check(StringLen(DCloseToken(p))<=31,"close_identity_length_"+tag);
      if(d.mode==0) gold++; else btc++;
      if(d.stop_mode==2) Check(p.stop==EMPTY_VALUE&&p.target==110&&DPriceExit(p,Quote(50,51))==D_NONE,"no_added_stop_"+tag);
      if(d.stop_mode==0) Check(p.stop==95&&sell.stop==105,"original_stop_unchanged_"+tag);
      if(d.target_mode==1) Check(p.target==101+6*d.target_ratio&&sell.target==100-5*d.target_ratio,"risk_from_actual_fill_"+tag);
   }
   Check(gold==18&&btc==8,"exact_18_gold_8_btc");
   DPlan channel=Plan(20,1,100),eighty=Plan(24,1,100); channel.status=eighty.status=D_OPEN;
   channel.position_id=eighty.position_id=123; channel.fill=eighty.fill=101;
   RSample s; RClear(s); s.false_break=1; s.warning_owner=10; s.known=100;
   Check(DWarningFor(channel,s,100,20)&&DWarningFor(eighty,s,100,24),"owned_warning_for_original_sources");
   Check(!DWarningFor(channel,s,99,20),"future_warning_refused");
   Check(!DWarningFor(channel,s,100,21)&&!DWarningFor(eighty,s,100,25),"other_timeframe_warning_refused");
   s.warning_owner=11; Check(!DWarningFor(channel,s,100,20),"other_signal_warning_refused"); s.warning_owner=10;
   channel.exit_requested=true; channel.exit_reason=D_TARGET;
   Check(!DWarningFor(channel,s,100,20),"target_priority_even_after_rejected_close");
   channel.exit_requested=false; channel.status=D_ENTERING; Check(DWarningFor(channel,s,100,20),"warning_during_uncertain_entry");
   channel.status=D_WAIT; Check(!DWarningFor(channel,s,100,20),"warning_not_for_waiting_plan");
   DPlan p=Plan(1,1,0); DLevels(p,101,.01); string why=""; MqlTick q=Quote(100,101);
   Check(DPostable(p,q,spec,why),"trial_levels_postable");
   spec.stop_distance=5; Check(!DPostable(p,q,spec,why)&&why=="ORIGINAL_LEVELS_NOT_POSTABLE","never_widen_levels"); spec.stop_distance=0;
   Check(!DPostable(p,Quote(107,108),spec,why)&&why=="TARGET_ALREADY_CROSSED","crossed_target_not_fake_win");
   DPlan bad=p; bad.provider=0; Check(!DPostable(bad,q,spec,why),"invalid_provider_not_array_access");
   bad=p; bad.side=0; Check(!DPostable(bad,q,spec,why),"invalid_side_refused");
   c.enabled=false; DBroker broker; MqlTradeResult reply; p.status=D_ENTERING;
   Check(broker.Send(c,p,0,q,reply,why)==D_NO_SEND&&reply.order==0&&reply.deal==0,"disabled_actual_send_gate_no_orders"); c.enabled=true;
   c.folder="ResearchSignals\\portfolio126\\checks\\"+InpRun+"\\state";
   DStore first,other; DHeader h,back; DPlan plans[],saved[]; bool restored=false;
   Check(first.Open(c,h,plans,restored)&&!restored,"new_store");
   Check(!other.Open(c,back,saved,restored),"exclusive_process_owner"); other.Close();
   ArrayResize(plans,6);
   for(int i=0;i<6;i++)
   {
      plans[i]=Plan(1,1,i*60000); DLevels(plans[i],101,.01); plans[i].status=i;
      if(i==D_OPEN||i==D_EXITING) { plans[i].position_id=123+i; plans[i].ticket=321+i; }
      else plans[i].fill=EMPTY_VALUE;
      if(i==D_ENTERING||i==D_EXITING) { plans[i].request_ms=999; plans[i].action_number=4; plans[i].action_order=55; }
      h.seed[i]=123000+i; h.last_open[i]=456000+i; h.seq[i]=11+i; h.hash[i]=42+i;
   }
   Check(first.Save(h,plans),"save_all_six_lifecycle_states"); first.Close();
   Check(other.Open(c,back,saved,restored)&&restored,"restart_restores_all_states");
   Check(ArraySize(saved)==6&&back.version==12601&&back.seed[5]==123005&&saved[3].action_order==55&&saved[1].request_ms==999,"uncertain_requests_preserved_on_restart"); other.Close();
   DConfig wrong=c; wrong.last4=6616; Check(!other.Open(wrong,back,saved,restored),"restore_wrong_account_refused"); other.Close();
   wrong=c; wrong.mode=1; Check(!other.Open(wrong,back,saved,restored),"restore_wrong_asset_refused"); other.Close();
   wrong=c; wrong.lot=.02; Check(!other.Open(wrong,back,saved,restored),"restore_changed_lot_refused"); other.Close();
   wrong=c; wrong.start_balance=200; Check(!other.Open(wrong,back,saved,restored),"restore_changed_authorized_balance_refused"); other.Close();
   int f=FileOpen(c.folder+"\\state.bin",FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON);
   if(f!=INVALID_HANDLE) { FileSeek(f,80,SEEK_SET); FileWriteInteger(f,123456789,INT_VALUE); FileFlush(f); FileClose(f); }
   Check(f!=INVALID_HANDLE&&!other.Open(c,back,saved,restored),"corrupt_state_refused"); other.Close();
   c.folder="ResearchSignals\\portfolio126\\checks\\"+InpRun+"\\both_directions";
   Check(first.Open(c,h,plans,restored),"both_direction_store_open"); ArrayResize(plans,2); plans[0]=Plan(1,1,0); plans[1]=Plan(1,-1,0);
   DLevels(plans[0],101,.01); DLevels(plans[1],100,.01);
   Check(first.Save(h,plans),"both_directions_saved"); first.Close();
   Check(other.Open(c,back,saved,restored)&&ArraySize(saved)==2&&saved[0].side==1&&saved[1].side==-1,"both_directions_restored_not_filtered"); other.Close();
   c.folder="ResearchSignals\\portfolio126\\checks\\"+InpRun+"\\duplicate";
   Check(first.Open(c,h,plans,restored),"duplicate_fixture_open"); ArrayResize(plans,2); plans[0]=Plan(1,1,0); plans[1]=plans[0];
   Check(first.Save(h,plans),"duplicate_fixture_saved"); first.Close();
   Check(!other.Open(c,back,saved,restored),"duplicate_same_direction_refused"); other.Close();
   c.folder="ResearchSignals\\portfolio126\\checks\\"+InpRun+"\\rejected";
   Check(first.Open(c,h,plans,restored),"rejected_fixture_open"); ArrayResize(plans,1); plans[0]=Plan(1,1,0); plans[0].status=D_REJECTED; plans[0].atr=EMPTY_VALUE;
   Check(first.Save(h,plans),"rejected_missing_atr_saved"); first.Close();
   Check(other.Open(c,back,saved,restored)&&saved[0].atr==EMPTY_VALUE,"rejected_source_does_not_break_restart"); other.Close();
}
double Optional(const string text) { return text==""?EMPTY_VALUE:StringToDouble(text); }
bool Levels(void)
{
   int reader=FileOpen(InpLevels,FILE_READ|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8); if(reader==INVALID_HANDLE) return false;
   string fields[]={"provider","side","atr","fill","tick","stop","target","expected_stop","expected_target"};
   for(int i=0;i<9;i++) if(FileReadString(reader)!=fields[i]) { FileClose(reader); return false; }
   int out=FileOpen("ResearchSignals\\portfolio126\\checks\\"+InpRun+"\\levels_actual.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(out==INVALID_HANDLE) { FileClose(reader); return false; } FileWrite(out,"row","provider","side","stop","target");
   int n=0; bool ok=true;
   while(!FileIsEnding(reader))
   {
      string text=FileReadString(reader); if(text==""&&FileIsEnding(reader)) break;
      int provider=(int)StringToInteger(text),side=(int)FileReadNumber(reader);
      if(provider<1||provider>26||side*side!=1) { ok=false; break; }
      DPlan p=Plan(provider,side,0); p.atr=FileReadNumber(reader); double fill=FileReadNumber(reader),tick=FileReadNumber(reader);
      p.stop=Optional(FileReadString(reader)); p.target=Optional(FileReadString(reader));
      double stop=Optional(FileReadString(reader)),target=Optional(FileReadString(reader)); DLevels(p,fill,tick);
      Check((p.stop==EMPTY_VALUE&&stop==EMPTY_VALUE)||(RValid(p.stop)&&RValid(stop)&&MathAbs(p.stop-stop)<1e-9),"decimal_stop_"+(string)n);
      Check((p.target==EMPTY_VALUE&&target==EMPTY_VALUE)||(RValid(p.target)&&RValid(target)&&MathAbs(p.target-target)<1e-9),"decimal_target_"+(string)n);
      FileWrite(out,n,provider,side,RNumber(p.stop),RNumber(p.target)); n++;
   }
   FileFlush(out); FileClose(out); FileClose(reader); Check(n>100,"levels_sample_size"); return ok;
}
bool Export(const int provider,const double tick,const string input_file,const string dest,const int limit,const bool copied)
{
   if(provider<1||provider>26||FileIsExist(dest,FILE_COMMON)) return false;
   int f=FileOpen(input_file,FILE_READ|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8); if(f==INVALID_HANDLE) return false;
   string heads[]={"openTime","closeTime","open","high","low","close","volume"};
   for(int i=0;i<7;i++) if(FileReadString(f)!=heads[i]) { FileClose(f); return false; }
   int out=FileOpen(dest,FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8); if(out==INVALID_HANDLE) { FileClose(f); return false; }
   FileWrite(out,"known","seq","buy","sell","atr14","entry","stop","target","false_break","warning_owner");
   PFrame frame; frame.Init(PDefinitions[provider-1]); int n=0; long previous=-1; bool ok=true; ulong start=GetMicrosecondCount();
   while(!FileIsEnding(f)&&(limit==0||n<limit))
   {
      string opened=FileReadString(f); if(opened==""&&FileIsEnding(f)) break;
      RBar b; b.opened=StringToInteger(opened); b.known=StringToInteger(FileReadString(f));
      b.o=FileReadNumber(f); b.h=FileReadNumber(f); b.l=FileReadNumber(f); b.c=FileReadNumber(f); b.volume=FileReadNumber(f);
      if(b.known<=previous||b.known-b.opened!=(long)frame.minutes*60000) { ok=false; break; }
      RSample s;
      if(copied) { PFrame copy=frame; copy.Step(b,tick,s); frame=copy; } else frame.Step(b,tick,s);
      FileWrite(out,s.known,s.seq,s.buy,s.sell,RNumber(s.atr),RNumber(s.entry),RNumber(s.stop),RNumber(s.target),s.false_break,s.warning_owner);
      n++; previous=b.known;
   }
   FileFlush(out); FileClose(out); FileClose(f);
   PrintFormat("[PORTFOLIO_CHECK] event=SOURCE provider=%d bars=%d copied=%d elapsed_us=%I64u",provider,n,(int)copied,GetMicrosecondCount()-start);
   return ok;
}
bool Sources(void)
{
   int f=FileOpen(InpManifest,FILE_READ|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8); if(f==INVALID_HANDLE) return false;
   string heads[]={"provider","tick","input","output","limit","copied"};
   for(int i=0;i<6;i++) if(FileReadString(f)!=heads[i]) { FileClose(f); return false; }
   bool ok=true; int count=0;
   while(ok&&!FileIsEnding(f))
   {
      string text=FileReadString(f); if(text==""&&FileIsEnding(f)) break;
      int provider=(int)StringToInteger(text); double tick=FileReadNumber(f);
      string input_file=FileReadString(f),dest=FileReadString(f); int limit=(int)FileReadNumber(f); bool copied=(bool)FileReadNumber(f);
      ok=Export(provider,tick,input_file,dest,limit,copied); count++;
   }
   FileClose(f); Check(count==78,"all_26_sources_full_prefix_copy"); return ok;
}
void IdleCost(void)
{
   PFrame frame; frame.Init(PDefinitions[23]); RSample s;
   for(int i=0;i<1000;i++)
   {
      RBar b; b.opened=1791676800000+(long)i*60000; b.known=b.opened+60000;
      b.o=b.c=2000; b.h=2001; b.l=1999; b.volume=100; frame.Step(b,.001,s);
   }
   const int calls=5000; long old_sum=0,new_sum=0; ulong start=GetMicrosecondCount();
   for(int i=0;i<calls;i++) { PFrame copy=frame; old_sum+=copy.last_open; }
   ulong before=GetMicrosecondCount()-start; start=GetMicrosecondCount();
   for(int i=0;i<calls;i++)
   {
      if(DCandleDue(frame.last_open,frame.minutes,frame.last_open+60000)) { PFrame copy=frame; new_sum+=copy.last_open; }
      else new_sum+=frame.last_open;
   }
   ulong after=GetMicrosecondCount()-start;
   Check(old_sum==new_sum,"idle_guard_same_closed_state");
   int f=FileOpen("ResearchSignals\\portfolio126\\checks\\"+InpRun+"\\idle_cost.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(f!=INVALID_HANDLE) { FileWrite(f,"calls","before_us","after_us","same_state"); FileWrite(f,calls,before,after,(int)(old_sum==new_sum)); FileFlush(f); FileClose(f); }
   else Check(false,"idle_cost_file");
}
void PlanScanCost(void)
{
   DPlan plans[]; const int size=20000,calls=250; ArrayResize(plans,size);
   for(int i=0;i<size;i++)
   {
      plans[i]=Plan(1,1,(long)i*60000); plans[i].seq=i;
      plans[i].status=i%1000==0?D_OPEN:i%2==0?D_DONE:D_REJECTED;
   }
   int file=FileOpen("ResearchSignals\\portfolio126\\checks\\"+InpRun+"\\plan_scan_cost.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(file==INVALID_HANDLE) { Check(false,"plan_scan_cost_file"); return; }
   FileWrite(file,"round","plans","calls","before_us","after_us","same_result");
   for(int round=0;round<5;round++)
   {
      long before_sum=0,after_sum=0; ulong start=GetMicrosecondCount();
      for(int call=0;call<calls;call++) for(int i=0;i<size;i++)
      {
         DPlan p=plans[i];
         if(p.status==D_WAIT||p.status==D_OPEN) before_sum+=p.seq+p.side;
      }
      ulong before=GetMicrosecondCount()-start; start=GetMicrosecondCount();
      for(int call=0;call<calls;call++) for(int i=0;i<size;i++)
      {
         if(plans[i].status!=D_WAIT&&plans[i].status!=D_OPEN) continue;
         DPlan p=plans[i]; after_sum+=p.seq+p.side;
      }
      ulong after=GetMicrosecondCount()-start;
      Check(before_sum==after_sum&&after_sum>0,"plan_scan_preserves_live_order_"+(string)round);
      FileWrite(file,round,size,calls,before,after,(int)(before_sum==after_sum));
   }
   FileFlush(file); FileClose(file);
}
void OnStart(void)
{
   if(!DSafeName(InpRun)) { if(InpCloseTerminal) TerminalClose(1); return; }
   PInitCatalogue(); string root="ResearchSignals\\portfolio126\\checks\\"+InpRun+"\\";
   case_file=FileOpen(root+"cases.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(case_file==INVALID_HANDLE) { if(InpCloseTerminal) TerminalClose(1); return; } FileWrite(case_file,"case","passed");
   Units(); Check(Levels(),"levels_file_processed"); Check(Sources(),"source_files_processed"); IdleCost(); PlanScanCost();
   FileFlush(case_file); FileClose(case_file);
   int f=FileOpen(root+"result.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(f!=INVALID_HANDLE) { FileWrite(f,"pass","fail","authority"); FileWrite(f,passed,failed,"PURE_FILES_AND_FROZEN_BARS_NO_ORDERS"); FileFlush(f); FileClose(f); }
   else failed++;
   PrintFormat("[PORTFOLIO_CHECK] event=TOTAL pass=%d fail=%d",passed,failed);
   if(InpCloseTerminal) TerminalClose(failed==0?0:1);
}
