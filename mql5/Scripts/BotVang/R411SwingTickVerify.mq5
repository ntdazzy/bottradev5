// Đối chứng scalp -> swing R411 bằng tick thật. Chỉ đọc dữ liệu, không gửi lệnh.
#property script_show_inputs
input string InpSymbol = "XAUUSDm";
input string InpInput = "R411\\runner_tick_input_2026_24h.csv";
input string InpOutput = "R411\\swing_tick_result_2026.csv";
input double InpBaseTargetR = 2.0;
input int InpBaseWindowMinutes = 240;
input int InpPivotN = 3;
input double InpPivotBufferR = 0.25;
input double InpRunnerFloorR = 0.0;
input int InpEntryDelayMs = 0;
input double InpExtraSlipR = 0.0;
input bool InpCloseTerminal = false;

struct SwingResult
  {
   int status; // -2 no trigger, -1 missing, 1 stop trước scalp, 2 runner stop, 3 hết thời gian
   double entry;
   double base_r;
   double runner_r;
   double peak_r;
   long hit_base_msc;
   long exit_msc;
   int pivot_updates;
   int ticks;
  };

bool QuoteOk(const MqlTick &q) { return q.bid>0.0 && q.ask>=q.bid; }
double ExitPrice(const MqlTick &q,int dir) { return dir>0 ? q.bid : q.ask; }
bool Crossed(double prevBid,double bid,int dir,double level)
  {
   return dir>0 ? (prevBid>=level && bid<=level) : (prevBid<=level && bid>=level);
  }
bool IsPivot(const MqlRates &r[],int p,int n,int dir)
  {
   for(int k=1;k<=n;k++)
     {
      if(dir>0 && (r[p].low>=r[p-k].low || r[p].low>=r[p+k].low)) return false;
      if(dir<0 && (r[p].high<=r[p-k].high || r[p].high<=r[p+k].high)) return false;
     }
   return true;
  }

SwingResult Simulate(const MqlTick &ticks[],const MqlRates &m5[],int dir,double level,double atr,long endMsc)
  {
   SwingResult z; z.status=-2; z.entry=0; z.base_r=0; z.runner_r=0; z.peak_r=0;
   z.hit_base_msc=0; z.exit_msc=0; z.pivot_updates=0; z.ticks=ArraySize(ticks);
   double prevBid=0.0; int cross=-1,fill=-1;
   for(int i=0;i<ArraySize(ticks);i++)
     {
      if(!QuoteOk(ticks[i])) continue;
      if(prevBid>0.0 && Crossed(prevBid,ticks[i].bid,dir,level)) { cross=i; break; }
      prevBid=ticks[i].bid;
     }
   if(cross<0) return z;
   long fillAt=ticks[cross].time_msc+(long)MathMax(InpEntryDelayMs,0);
   for(int i=cross;i<ArraySize(ticks);i++)
     if(QuoteOk(ticks[i]) && ticks[i].time_msc>=fillAt) { fill=i; break; }
   if(fill<0) return z;
   double risk=MathMax(atr,1e-9);
   z.entry=(dir>0 ? ticks[fill].ask : ticks[fill].bid)+dir*InpExtraSlipR*risk;
   double stop=z.entry-dir*risk;
   double baseTarget=z.entry+dir*InpBaseTargetR*risk;
   long baseDeadline=ticks[fill].time_msc+(long)InpBaseWindowMinutes*60*1000;
   bool runner=false; int nextPivot=InpPivotN;
   for(int i=fill;i<ArraySize(ticks);i++)
     {
      if(!QuoteOk(ticks[i])) continue;
      long now=ticks[i].time_msc; double p=ExitPrice(ticks[i],dir);
      double move=dir*(p-z.entry)/risk; z.peak_r=MathMax(z.peak_r,move);
      if(!runner)
        {
         if(dir*(p-stop)<=0.0)
           { z.status=1; z.base_r=-1.0; z.runner_r=-1.0; z.exit_msc=now; return z; }
         if(dir*(p-baseTarget)>=0.0)
           { runner=true; z.hit_base_msc=now; z.base_r=InpBaseTargetR; stop=z.entry+dir*InpRunnerFloorR*risk; }
         if(!runner && now>=baseDeadline)
           { z.status=3; z.base_r=move; z.runner_r=move; z.exit_msc=now; return z; }
        }
      if(runner)
        {
         while(nextPivot<ArraySize(m5)-InpPivotN)
           {
            long confirm=((long)m5[nextPivot+InpPivotN].time+PeriodSeconds(PERIOD_M5))*1000;
            if(confirm>now) break;
            if(confirm>=z.hit_base_msc && IsPivot(m5,nextPivot,InpPivotN,dir))
              {
               double candidate=dir>0 ? m5[nextPivot].low-InpPivotBufferR*risk
                                      : m5[nextPivot].high+InpPivotBufferR*risk;
               if((dir>0 && candidate>stop) || (dir<0 && candidate<stop))
                 { stop=candidate; z.pivot_updates++; }
              }
            nextPivot++;
           }
         if(dir*(p-stop)<=0.0)
           { z.status=2; z.runner_r=move; z.exit_msc=now; return z; }
        }
      if(now>=endMsc)
        { z.status=3; z.runner_r=runner ? move : move; z.base_r=runner ? InpBaseTargetR : move; z.exit_msc=now; return z; }
     }
   z.status=-1; return z;
  }
void OnStart()
  {
   if(!SymbolSelect(InpSymbol,true))
     { Print("[R411SwingTick] symbol_failed"); if(InpCloseTerminal) TerminalClose(1); return; }
   if(FileIsExist(InpOutput,FILE_COMMON))
     { Print("[R411SwingTick] output_exists ",InpOutput); if(InpCloseTerminal) TerminalClose(1); return; }
   int reader=FileOpen(InpInput,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(reader==INVALID_HANDLE)
     { Print("[R411SwingTick] input_failed err=",GetLastError()); if(InpCloseTerminal) TerminalClose(1); return; }
   string header=FileReadString(reader);
   if(header!="id;tf;bar_time;end_time;dir;level;atr;ohlc_r;road_r")
     { FileClose(reader); Print("[R411SwingTick] invalid_header=",header); if(InpCloseTerminal) TerminalClose(1); return; }
   int out=FileOpen(InpOutput,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(out==INVALID_HANDLE)
     { FileClose(reader); Print("[R411SwingTick] output_failed err=",GetLastError()); if(InpCloseTerminal) TerminalClose(1); return; }
   FileWriteString(out,"id;tf;bar_time;dir;level;atr;road_r;status;ticks;entry;base_r;runner_r;peak_r;hit_base_msc;exit_msc;pivot_updates\r\n");
   int checked=0,missing=0,invalid=0; double sumBase=0,sumRunner=0;
   while(!FileIsEnding(reader))
     {
      string line=FileReadString(reader); if(line=="") continue;
      string f[]; if(StringSplit(line,';',f)!=9){invalid++;continue;}
      int id=(int)StringToInteger(f[0]); datetime t=StringToTime(f[2]),endTime=StringToTime(f[3]);
      int dir=(int)StringToInteger(f[4]); double level=StringToDouble(f[5]),atr=StringToDouble(f[6]),roadR=StringToDouble(f[8]);
      if(id<=0 || t<=0 || endTime<=t || (dir!=1 && dir!=-1) || level<=0 || atr<=0){invalid++;continue;}
      long startMsc=(long)t*1000,endMsc=(long)endTime*1000;
      MqlTick ticks[]; int count=CopyTicksRange(InpSymbol,ticks,COPY_TICKS_ALL,(ulong)startMsc,(ulong)(endMsc+5000));
      if(count<=0)
        { missing++; FileWriteString(out,StringFormat("%d;%s;%s;%d;%.3f;%.6f;%.6f;missing;0;;;;;;;\r\n",id,f[1],f[2],dir,level,atr,roadR)); continue; }
      int first=-1; for(int i=0;i<count;i++) if(QuoteOk(ticks[i])) { first=i; break; }
      if(first<0 || ticks[first].time_msc-startMsc>60000)
        { missing++; FileWriteString(out,StringFormat("%d;%s;%s;%d;%.3f;%.6f;%.6f;missing;%d;;;;;;;\r\n",id,f[1],f[2],dir,level,atr,roadR,count)); continue; }
      MqlRates m5[]; ArraySetAsSeries(m5,false);
      int bars=CopyRates(InpSymbol,PERIOD_M5,t-PeriodSeconds(PERIOD_M5)*10,endTime,m5);
      if(bars<InpPivotN*2+3)
        { missing++; FileWriteString(out,StringFormat("%d;%s;%s;%d;%.3f;%.6f;%.6f;missing_bars;%d;;;;;;;\r\n",id,f[1],f[2],dir,level,atr,roadR,count)); continue; }
      SwingResult r=Simulate(ticks,m5,dir,level,atr,endMsc);
      string status=r.status==1?"stop_before":r.status==2?"runner_stop":r.status==3?"timeout":r.status==-2?"no_trigger":"missing";
      if(r.status>=0){checked++;sumBase+=r.base_r;sumRunner+=r.runner_r;} else missing++;
      FileWriteString(out,StringFormat("%d;%s;%s;%d;%.3f;%.6f;%.6f;%s;%d;%.3f;%.6f;%.6f;%.6f;%I64d;%I64d;%d\r\n",
         id,f[1],f[2],dir,level,atr,roadR,status,count,r.entry,r.base_r,r.runner_r,r.peak_r,r.hit_base_msc,r.exit_msc,r.pivot_updates));
     }
   FileClose(reader); FileClose(out);
   PrintFormat("[R411SwingTick] checked=%d missing=%d invalid=%d baseAvg=%.4f runnerAvg=%.4f pivotN=%d bufferR=%.2f",
               checked,missing,invalid,checked>0?sumBase/checked:0.0,checked>0?sumRunner/checked:0.0,InpPivotN,InpPivotBufferR);
   if(InpCloseTerminal) TerminalClose(invalid>0?1:0);
  }
