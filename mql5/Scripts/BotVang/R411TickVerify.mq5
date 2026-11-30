// Đối chứng route R411 direct bằng tick thật MT5. Chỉ đọc dữ liệu, không gửi lệnh.
#property script_show_inputs
input string InpSymbol = "XAUUSDm";
input string InpInput = "R411\\tick_verify_input_v2.csv";
input string InpOutput = "R411\\tick_verify_result_v3.csv";
input int InpDelayMs = 0;
input double InpStopAtr = 1.0;
input double InpTargetR = 2.0;
input double InpEntryDepthAtr = 0.0;
input double InpConfirmAtr = 0.0;
input int InpConfirmWindowMs = 120000;
input double InpMaxConfirmAdverseAtr = 0.0;
input double InpBreakEvenAtR = 0.0;
input double InpRecoveryArmR = 0.0;
input bool InpSelfTest = false;
input bool InpCloseTerminal = false;

struct TickResult
  {
   int status;       // -2 no trigger, -1 missing, 0 timeout, 1 stop, 2 target
   long trigger_msc;
   double entry;
   double stop;
   double target;
   double r;
   long exit_msc;
   long hit05_msc;
   long probe_msc;
   double r_at_probe;
   double mfe_r;
   double mae_r;
   double mfe_at_probe;
   double mae_at_probe;
   double mae_before05;
   int ticks;
  };

bool QuoteOk(const MqlTick &q) { return q.bid > 0.0 && q.ask >= q.bid; }
double ExitPrice(const MqlTick &q, int dir) { return dir > 0 ? q.bid : q.ask; }
bool Crossed(double prevBid, double bid, int dir, double level)
  {
   if(dir > 0) return prevBid >= level && bid <= level;
   return prevBid <= level && bid >= level;
  }
TickResult Simulate(const MqlTick &ticks[], int dir, double level, double atr, long endMsc, bool timeEntry=false, long probeMsc=0)
  {
   TickResult z; z.status=-2; z.trigger_msc=0; z.entry=0; z.stop=0; z.target=0; z.r=0;
   z.exit_msc=0; z.hit05_msc=0; z.probe_msc=0; z.r_at_probe=0;
   z.mfe_r=0; z.mae_r=0; z.mfe_at_probe=0; z.mae_at_probe=0; z.mae_before05=0; z.ticks=ArraySize(ticks);
   double triggerLevel=level-dir*InpEntryDepthAtr*atr;
   double prevBid=0.0; int start=-1;
   for(int i=0;i<ArraySize(ticks);i++)
     {
      if(!QuoteOk(ticks[i])) continue;
      if(timeEntry) { start=i; break; }
      if(prevBid>0.0 && Crossed(prevBid,ticks[i].bid,dir,triggerLevel)) { start=i; break; }
      prevBid=ticks[i].bid;
     }
   if(start<0) return z;
   z.trigger_msc=ticks[start].time_msc;
   int fill=start;
   if(InpConfirmAtr>0.0 && !timeEntry)
     {
      double extreme=ticks[start].bid; fill=-1;
      long deadline=z.trigger_msc+InpConfirmWindowMs;
      for(int i=start;i<ArraySize(ticks);i++)
        {
         if(!QuoteOk(ticks[i]) || ticks[i].time_msc>deadline) continue;
         if(dir>0) extreme=MathMin(extreme,ticks[i].bid); else extreme=MathMax(extreme,ticks[i].bid);
         double adverse=dir>0 ? level-extreme : extreme-level;
         if(InpMaxConfirmAdverseAtr>0.0 && adverse>InpMaxConfirmAdverseAtr*atr) break;
         if(dir*(ticks[i].bid-extreme)>=InpConfirmAtr*atr) { fill=i; break; }
        }
      if(fill<0) return z;
     }
   if(InpDelayMs>0)
     {
      int firstFill=fill; fill=-1; long wanted=ticks[firstFill].time_msc+InpDelayMs;
      for(int i=firstFill;i<ArraySize(ticks);i++) if(QuoteOk(ticks[i]) && ticks[i].time_msc>=wanted) { fill=i; break; }
      if(fill<0) { z.status=-1; return z; }
     }
   z.entry=dir>0 ? ticks[fill].ask : ticks[fill].bid;
   double risk=atr*InpStopAtr;
   z.stop=z.entry-dir*risk; z.target=z.entry+dir*InpTargetR*risk;
   double activeStop=z.stop; bool breakEven=false; bool recoveryArmed=false;
   for(int i=fill;i<ArraySize(ticks);i++)
     {
      if(!QuoteOk(ticks[i])) continue;
      double p=ExitPrice(ticks[i],dir);
      double move=dir*(p-z.entry)/risk;
      z.mfe_r=MathMax(z.mfe_r,move); z.mae_r=MathMax(z.mae_r,-move);
      if(probeMsc>0 && z.probe_msc==0 && ticks[i].time_msc>=probeMsc)
        { z.probe_msc=ticks[i].time_msc; z.r_at_probe=move; z.mfe_at_probe=z.mfe_r; z.mae_at_probe=z.mae_r; }
      if(z.hit05_msc==0 && move>=0.5)
        { z.hit05_msc=ticks[i].time_msc; z.mae_before05=z.mae_r; }
      if(InpRecoveryArmR>0.0 && -move>=InpRecoveryArmR) recoveryArmed=true;
      if(dir*(p-activeStop)<=0.0)
        { z.status=1; z.r=breakEven ? move : -1.0; z.exit_msc=ticks[i].time_msc; return z; }
      if(dir*(p-z.target)>=0.0) { z.status=2; z.r=InpTargetR; z.exit_msc=ticks[i].time_msc; return z; }
      if(recoveryArmed && move>=0.0)
        { z.status=0; z.r=move; z.exit_msc=ticks[i].time_msc; return z; }
      if(!breakEven && InpBreakEvenAtR>0.0 && move>=InpBreakEvenAtR)
        { activeStop=z.entry; breakEven=true; }
      if(ticks[i].time_msc>=endMsc)
        { z.status=0; z.r=move; z.exit_msc=ticks[i].time_msc; return z; }
     }
   z.status=-1; return z;
  }

bool SelfTest()
  {
   MqlTick q[]; ArrayResize(q,5); for(int i=0;i<5;i++){ZeroMemory(q[i]);q[i].time_msc=1000+i*1000;q[i].bid=101;q[i].ask=101.2;}
   q[1].bid=100.5; q[1].ask=100.7; q[2].bid=99.9; q[2].ask=100.1; q[3].bid=98.8; q[3].ask=99.0;
   TickResult a=Simulate(q,1,100.0,1.0,6000);
   bool ok=(a.status==1 && MathAbs(a.entry-100.1)<0.0001);
   Print("[R411TickVerify] self_test ",ok?"PASS":"FAIL"); return ok;
  }
void OnStart()
  {
   if(InpSelfTest)
     { bool ok=SelfTest(); if(InpCloseTerminal) TerminalClose(ok?0:1); return; }
   if(!SymbolSelect(InpSymbol,true))
     { Print("[R411TickVerify] symbol_failed"); if(InpCloseTerminal) TerminalClose(1); return; }
   if(FileIsExist(InpOutput,FILE_COMMON))
     { Print("[R411TickVerify] output_exists ",InpOutput); if(InpCloseTerminal) TerminalClose(1); return; }
   int reader=FileOpen(InpInput,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(reader==INVALID_HANDLE)
     { Print("[R411TickVerify] input_failed err=",GetLastError()); if(InpCloseTerminal) TerminalClose(1); return; }
   string header=FileReadString(reader);
   if(header!="id;tf;bar_time;end_time;dir;level;atr;ohlc_r;road_r")
     { FileClose(reader); Print("[R411TickVerify] invalid_header=",header); if(InpCloseTerminal) TerminalClose(1); return; }
   int out=FileOpen(InpOutput,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(out==INVALID_HANDLE)
     { FileClose(reader); Print("[R411TickVerify] output_failed err=",GetLastError()); if(InpCloseTerminal) TerminalClose(1); return; }
   FileWriteString(out,"id;tf;bar_time;end_time;dir;level;atr;ohlc_r;road_r;status;ticks;trigger_msc;entry;stop;target;tick_r;exit_msc;hit05_msc;probe_msc;r_at_probe;mfe_r;mae_r;mfe_at_probe;mae_at_probe;mae_before05\r\n");
   int checked=0,missing=0,invalid=0,noTrigger=0,wins=0,losses=0,timeouts=0; double sumR=0.0;
   while(!FileIsEnding(reader))
     {
      string line=FileReadString(reader); if(line=="") continue;
      string f[]; if(StringSplit(line,';',f)!=9){invalid++;continue;}
      int id=(int)StringToInteger(f[0]); string tf=f[1]; datetime t=StringToTime(f[2]); datetime endTime=StringToTime(f[3]);
      int dir=(int)StringToInteger(f[4]); double level=StringToDouble(f[5]),atr=StringToDouble(f[6]);
      double ohlcR=StringToDouble(f[7]),roadR=StringToDouble(f[8]);
      bool timeEntry=(tf=="H1" || level<=0.0);
      if(id<=0 || t<=0 || endTime<=t || (dir!=1 && dir!=-1) || (!timeEntry && level<=0) || atr<=0){invalid++;continue;}
      long startMsc=(long)t*1000; long endMsc=(long)endTime*1000;
      MqlTick ticks[]; ResetLastError();
      int count=CopyTicksRange(InpSymbol,ticks,COPY_TICKS_ALL,(ulong)startMsc,(ulong)(endMsc+5000));
      if(count<=0)
        { missing++; FileWriteString(out,StringFormat("%d;%s;%s;%s;%d;%.3f;%.6f;%.6f;%.6f;missing;0;;;;;\r\n",id,tf,f[2],f[3],dir,level,atr,ohlcR,roadR)); continue; }
      int first=-1,last=-1;
      for(int i=0;i<count;i++) if(QuoteOk(ticks[i])) { if(first<0) first=i; last=i; }
      if(first<0 || ticks[first].time_msc-startMsc>60000)
        { missing++; FileWriteString(out,StringFormat("%d;%s;%s;%s;%d;%.3f;%.6f;%.6f;%.6f;missing;%d;;;;;\r\n",id,tf,f[2],f[3],dir,level,atr,ohlcR,roadR,count)); continue; }
      long probeMsc=startMsc+5*60*1000;
      TickResult r=Simulate(ticks,dir,level,atr,endMsc,timeEntry,probeMsc);
      string status=r.status==2?"target":r.status==1?"stop":r.status==0?"timeout":r.status==-2?"no_trigger":"missing";
      if(r.status==-2) noTrigger++; else if(r.status==2) wins++; else if(r.status==1) losses++; else if(r.status==0) timeouts++; else missing++;
      if(r.status>=0){checked++;sumR+=r.r;}
      FileWriteString(out,StringFormat("%d;%s;%s;%s;%d;%.3f;%.6f;%.6f;%.6f;%s;%d;%I64d;%.3f;%.3f;%.3f;%.6f;%I64d;%I64d;%I64d;%.6f;%.6f;%.6f;%.6f;%.6f;%.6f\r\n",
         id,tf,f[2],f[3],dir,level,atr,ohlcR,roadR,status,count,r.trigger_msc,r.entry,r.stop,r.target,r.r,r.exit_msc,r.hit05_msc,r.probe_msc,r.r_at_probe,r.mfe_r,r.mae_r,r.mfe_at_probe,r.mae_at_probe,r.mae_before05));
     }
   FileClose(reader); FileClose(out);
   double avg=checked>0?sumR/checked:0.0;
   PrintFormat("[R411TickVerify] checked=%d wins=%d losses=%d timeouts=%d no_trigger=%d missing=%d invalid=%d avgR=%.4f",
               checked,wins,losses,timeouts,noTrigger,missing,invalid,avg);
   Print("[R411TickVerify] spread=tick thật; delay_ms=",InpDelayMs,"; chưa cộng phí; horizon theo 48 nến M5 từ input");
   if(InpCloseTerminal) TerminalClose(invalid>0?1:0);
  }
