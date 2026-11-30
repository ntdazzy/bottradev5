#property strict
#include <BotVang/AuthorCandidates/Reversal123.mqh>
#include <BotVang/AuthorCandidates/InstitutionalTrap.mqh>
#include <BotVang/AuthorCandidates/TrendSignals.mqh>
#include <BotVang/AuthorCandidates/SwingSignals.mqh>
#include <BotVang/AuthorCandidates/RetestBreak.mqh>
#include <BotVang/AuthorCandidates/ReclaimedBlock.mqh>
#include <BotVang/AuthorCandidates/SwingTests.mqh>
#include <BotVang/AuthorCandidates/EightyPercent.mqh>
input string InpManifest="";
input bool InpCloseTerminal=true;
bool Export(const string kind,const string input_file,const string dest,const int minutes,const int limit)
{
   if((kind!="reversal123"&&kind!="trap"&&kind!="supertrend"&&kind!="fvg"&&kind!="rsi"&&kind!="rubber"&&kind!="retest"&&kind!="reclaim"&&kind!="swingtest"&&kind!="eighty")||input_file==""||dest==""||FileIsExist(dest,FILE_COMMON)||minutes<=0) return false;
   int source=FileOpen(input_file,FILE_READ|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8); if(source==INVALID_HANDLE) return false;
   string heads[]={"openTime","closeTime","open","high","low","close","volume"};
   for(int i=0;i<7;i++) if(FileReadString(source)!=heads[i]) { FileClose(source); return false; }
   int out=FileOpen(dest,FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(out==INVALID_HANDLE) { FileClose(source); return false; }
   if(kind=="reversal123")
      FileWrite(out,"known","seq","buy","sell","author_stop","author_stop_bar","author_trigger","ref_a","ref_b","ref_c","ref_d","ref_e","ref_f","ref_g","ref_h","state_a","state_b","state_c","state_d","state_e","state_f","state_g","state_h","state_i","state_j","atr14");
   else if(kind=="trap")
      FileWrite(out,"known","seq","buy","sell","recentHigh","recentLow","longStep","longTimer","longLevel","longTriggerPrice","shortStep","shortTimer","shortLevel","shortTriggerPrice","original_longStep1","original_longStep2","original_shortStep1","original_shortStep2","original_longTrigger","original_shortTrigger","atr14");
   else if(kind=="supertrend") FileWrite(out,"known","seq","buy","sell","atr14","ref_a","ref_b","ref_c","state_a");
   else if(kind=="rsi") FileWrite(out,"known","seq","buy","sell","atr14","ref_a","ref_b","ref_c","ref_d","ref_e","state_a","state_b");
   else if(kind=="rubber") FileWrite(out,"known","seq","buy","sell","atr14","ref_a","ref_b","ref_c","ref_d","ref_e","ref_f","ref_g","state_a","state_b","state_c");
   else if(kind=="retest") FileWrite(out,"known","seq","buy","sell","atr14","ph","pl","current_sh","current_sh_bar","broken_sh","broken_sh_bar","recent_sh","last_event_bar_bull","retest_count_bull","state_bull","current_sl","current_sl_bar","broken_sl","broken_sl_bar","recent_sl","last_event_bar_bear","retest_count_bear","state_bear","totalBullSetups","completedBullSetups","totalBearSetups","completedBearSetups");
   else if(kind=="reclaim")
   {
      string columns="known,seq,buy,sell,atr14,candidate_buy,candidate_sell,retired_buy,retired_sell,bias,pivot_high,pivot_low,last_high,last_low,bull_count,bear_count";
      string fields[]={"top","bottom","originBar","state","tests","violCount","startBar","exitBar","violated","inTest","wickSeen"};
      for(int side=0;side<2;side++) for(int i=0;i<5;i++) for(int k=0;k<11;k++) columns+=","+(side==0?"bull_":"bear_")+(string)i+"_"+fields[k];
      FileWriteString(out,columns+"\r\n");
   }
   else if(kind=="swingtest") FileWrite(out,"known","seq","buy","sell","atr14","width_atr","ph","pl","bull_state","bull_price","bull_before_left","bull_after_left","bull_before_right","bull_after_right","bull_before_top","bull_after_top","bull_before_bottom","bull_after_bottom","bull_lab1_count","bull_lab1_latest","bull_lab2_count","bull_lab2_latest","bear_state","bear_price","bear_before_left","bear_after_left","bear_before_right","bear_after_right","bear_before_top","bear_after_top","bear_before_bottom","bear_after_bottom","bear_lab1_count","bear_lab1_latest","bear_lab2_count","bear_lab2_latest");
   else if(kind=="eighty") FileWrite(out,"known","seq","bull","bear","dayChange","newSession","dayCounter","lastSessionDay","priorHigh","priorPoc","priorLow","state","direction","acceptance","pocReached","hasArea","triggerNow","openAbove","openBelow","reentry","pocTouch","rotation","rejection","stopOut","sessionCount","sessionHigh","sessionLow","sessionVolume");
   else FileWrite(out,"known","seq","buy","sell","atr14");
   CReversal123 reversal; reversal.Reset(); CInstitutionalTrap trap; trap.Reset(); int n=0; bool passed=true; long previous=-1;
   CSuperTrend trend; trend.Reset(); CInstantFvg fvg; fvg.Reset();
   CRsiFailure rsi; rsi.Reset(); CRubberBand rubber; rubber.Reset();
   CRetestBreak retest; retest.Reset();
   CReclaimedBlock reclaim; reclaim.Reset(); CSwingTests swings; swings.Reset();
   CEightyPercent eighty; eighty.Reset();
   while(!FileIsEnding(source)&&(limit==0||n<limit))
   {
      string opened=FileReadString(source); if(opened==""&&FileIsEnding(source)) break;
      RBar b; b.opened=StringToInteger(opened); b.known=StringToInteger(FileReadString(source));
      b.o=FileReadNumber(source); b.h=FileReadNumber(source); b.l=FileReadNumber(source); b.c=FileReadNumber(source); b.volume=FileReadNumber(source);
      if(b.known<=previous||b.known-b.opened!=(long)minutes*60000||b.l>MathMin(b.o,b.c)||b.h<MathMax(b.o,b.c)||b.volume<0)
      { PrintFormat("[CANDIDATE_EXPORT] event=FAILED type=input row=%d",n); passed=false; break; }
      RSample s; uint written=0;
      if(kind=="reversal123")
      {
         reversal.Step(b,s);
         written=FileWrite(out,s.known,n,s.buy,s.sell,RNumber(s.stop),reversal.stop_bar<0?"":(string)reversal.stop_bar,RNumber(reversal.trigger),
            RNumber(reversal.ph),RNumber(reversal.pl),RNumber(reversal.extreme),RNumber(reversal.last_high),RNumber(reversal.last_low),
            RNumber(reversal.p1),RNumber(reversal.p2),RNumber(reversal.p3),reversal.trend,reversal.stage,reversal.side,
            reversal.b1<0?"":(string)reversal.b1,reversal.b2<0?"":(string)reversal.b2,reversal.b3<0?"":(string)reversal.b3,
            reversal.formed_buy,reversal.formed_sell,reversal.invalid_buy,reversal.invalid_sell,RNumber(s.atr));
      }
      else if(kind=="trap")
      {
         trap.Step(b,s);
         written=FileWrite(out,s.known,n,s.buy,s.sell,RNumber(trap.recent_high),RNumber(trap.recent_low),trap.bull.step,trap.bull.timer,
            RNumber(trap.bull.level),RNumber(trap.bull.trigger),trap.bear.step,trap.bear.timer,RNumber(trap.bear.level),RNumber(trap.bear.trigger),
            trap.bull_step1,trap.bull_step2,trap.bear_step1,trap.bear_step2,RNumber(trap.bull.step==2?trap.bull.trigger:EMPTY_VALUE),
            RNumber(trap.bear.step==2?trap.bear.trigger:EMPTY_VALUE),RNumber(s.atr));
      }
      else if(kind=="supertrend")
      {
         trend.Step(b,s); written=FileWrite(out,s.known,n,s.buy,s.sell,RNumber(s.atr),RNumber(trend.atr_value),RNumber(trend.upper),RNumber(trend.lower),trend.trend);
      }
      else if(kind=="rsi")
      {
         rsi.Step(b,s); written=FileWrite(out,s.known,n,s.buy,s.sell,RNumber(s.atr),RNumber(rsi.value),RNumber(rsi.ph),RNumber(rsi.pl),
            RNumber(rsi.hi),RNumber(rsi.lo),rsi.bull_stage,rsi.bear_stage);
      }
      else if(kind=="rubber")
      {
         rubber.Step(b,s); written=FileWrite(out,s.known,n,s.buy,s.sell,RNumber(s.atr),RNumber(rubber.active_high),RNumber(rubber.active_low),
            rubber.started<0?"":(string)rubber.started,rubber.swept<0?"":(string)rubber.swept,RNumber(rubber.move),RNumber(rubber.range_high),
            RNumber(rubber.range_low),rubber.state,(int)rubber.bull_condition,(int)rubber.bear_condition);
      }
      else if(kind=="retest")
      {
         retest.Step(b,s); written=FileWrite(out,s.known,n,s.buy,s.sell,RNumber(s.atr),RNumber(retest.ph),RNumber(retest.pl),
            RNumber(retest.bull.current),retest.bull.current_bar<0?"":(string)retest.bull.current_bar,RNumber(retest.bull.broken),
            retest.bull.broken_bar<0?"":(string)retest.bull.broken_bar,RNumber(retest.bull.recent),retest.bull.last<0?"":(string)retest.bull.last,retest.bull.count,retest.bull.state,
            RNumber(retest.bear.current),retest.bear.current_bar<0?"":(string)retest.bear.current_bar,RNumber(retest.bear.broken),
            retest.bear.broken_bar<0?"":(string)retest.bear.broken_bar,RNumber(retest.bear.recent),retest.bear.last<0?"":(string)retest.bear.last,retest.bear.count,retest.bear.state,
            retest.bull.total,retest.bull.completed,retest.bear.total,retest.bear.completed);
      }
      else if(kind=="reclaim")
      {
         reclaim.Step(b,s);
         string row=(string)s.known+","+(string)n+","+(string)s.buy+","+(string)s.sell+","+RNumber(s.atr)+","+(string)reclaim.candidate_buy+","+(string)reclaim.candidate_sell+","+(string)reclaim.retired_buy+","+(string)reclaim.retired_sell+","+(string)reclaim.bias+","+RNumber(reclaim.ph)+","+RNumber(reclaim.pl)+","+RNumber(reclaim.last_high)+","+RNumber(reclaim.last_low)+","+(string)reclaim.bull_count+","+(string)reclaim.bear_count;
         for(int side=0;side<2;side++) for(int i=0;i<5;i++)
         {
            if(i>=(side==0?reclaim.bull_count:reclaim.bear_count)) { row+=",,,,,,,,,,,"; continue; }
            CBlock z; if(side==0) z=reclaim.bulls[i]; else z=reclaim.bears[i];
            row+=","+RNumber(z.top)+","+RNumber(z.bottom)+","+(string)z.origin+","+(string)z.state+","+(string)z.tests+","+(string)z.viol_count+","+(string)z.start+","+(string)z.exited+","+(string)(int)z.violated+","+(string)(int)z.in_test+","+(string)(int)z.wick;
         }
         written=FileWriteString(out,row+"\r\n");
      }
      else if(kind=="swingtest")
      {
         swings.Step(b,s);
         written=FileWrite(out,s.known,n,s.buy,s.sell,RNumber(s.atr),RNumber(swings.width),RNumber(swings.ph),RNumber(swings.pl),
            swings.bull.state,RNumber(swings.bull.price),swings.before_bull.left<0?"":(string)swings.before_bull.left,swings.bull.left<0?"":(string)swings.bull.left,
            swings.before_bull.right<0?"":(string)swings.before_bull.right,swings.bull.right<0?"":(string)swings.bull.right,RNumber(swings.before_bull.top),RNumber(swings.bull.top),
            RNumber(swings.before_bull.bottom),RNumber(swings.bull.bottom),swings.bull.lab1_count,swings.bull.lab1_latest<0?"":(string)swings.bull.lab1_latest,swings.bull.lab2_count,swings.bull.lab2_latest<0?"":(string)swings.bull.lab2_latest,
            swings.bear.state,RNumber(swings.bear.price),swings.before_bear.left<0?"":(string)swings.before_bear.left,swings.bear.left<0?"":(string)swings.bear.left,
            swings.before_bear.right<0?"":(string)swings.before_bear.right,swings.bear.right<0?"":(string)swings.bear.right,RNumber(swings.before_bear.top),RNumber(swings.bear.top),
            RNumber(swings.before_bear.bottom),RNumber(swings.bear.bottom),swings.bear.lab1_count,swings.bear.lab1_latest<0?"":(string)swings.bear.lab1_latest,swings.bear.lab2_count,swings.bear.lab2_latest<0?"":(string)swings.bear.lab2_latest);
      }
      else if(kind=="eighty")
      {
         eighty.Step(b,minutes,s); written=FileWrite(out,s.known,n,s.buy,s.sell,(int)eighty.day_change,(int)eighty.new_session,eighty.days,eighty.days,
            RNumber(eighty.prior_high),RNumber(eighty.prior_poc),RNumber(eighty.prior_low),eighty.state,eighty.direction,RNumber(eighty.acceptance),
            (int)eighty.poc_reached,(int)eighty.has_area,(int)eighty.trigger_now,eighty.opened_above,eighty.opened_below,eighty.reentry,eighty.poc_touch,
            eighty.rotation,eighty.rejection,eighty.stop_out,eighty.SessionCount(),RNumber(eighty.session_high),RNumber(eighty.session_low),RNumber(eighty.session_volume));
      }
      else { fvg.Step(b,s); written=FileWrite(out,s.known,n,s.buy,s.sell,RNumber(s.atr)); }
      if(written==0) { passed=false; break; } previous=b.known; n++;
   }
   FileClose(source); FileClose(out);
   PrintFormat("[CANDIDATE_EXPORT] event=%s source=%s bars=%d",passed?"DONE":"FAILED",kind,n); return passed;
}
void OnStart(void)
{
   int f=FileOpen(InpManifest,FILE_READ|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8); bool ok=f!=INVALID_HANDLE; int cases=0;
   if(ok)
   {
      string columns[]={"case","input","output","minutes","limit"};
      for(int k=0;k<5;k++) if(FileReadString(f)!=columns[k]) ok=false;
      while(ok&&!FileIsEnding(f))
      {
         string kind=FileReadString(f); if(kind==""&&FileIsEnding(f)) break;
         string input_file=FileReadString(f),output=FileReadString(f); int minutes=(int)FileReadNumber(f),limit=(int)FileReadNumber(f);
         ok=Export(kind,input_file,output,minutes,limit); cases++;
      }
      FileClose(f);
   }
   PrintFormat("[CANDIDATE_EXPORT] event=BATCH_%s cases=%d authority=DATA_ONLY",ok?"DONE":"FAILED",cases);
   if(InpCloseTerminal) TerminalClose(ok?0:1);
}
