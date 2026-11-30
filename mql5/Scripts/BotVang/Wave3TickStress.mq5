// Wave3TickVerifyC.mq5 — tick verifier cho Wave3-v1, chỉ mô phỏng, không gửi lệnh.
#property script_show_inputs
input string InpSymbol="XAUUSDm";
input string InpInput="Wave3\\wave3_v1_tick_tp2.csv";
input string InpOutput="Wave3\\wave3_v1_tick_tp2_result.csv";
input int InpDelayMs=0;
input double InpSlipR=0.0;
input bool InpSelfTest=false;
input bool InpCloseTerminal=false;

struct WOut
  {
   string status;
   long fill_msc,exit_msc;
   double entry,stop,target,r,mfe_r,mae_r,spread;
  };

bool QuoteOk(const MqlTick &q) { return q.bid>0.0 && q.ask>=q.bid; }

WOut Simulate(const MqlTick &t[],int dir,double stop,double target_r,long start_msc,long end_msc)
  {
   WOut z; z.status="missing"; z.fill_msc=0; z.exit_msc=0; z.entry=0; z.stop=stop; z.target=0; z.r=0; z.mfe_r=0; z.mae_r=0; z.spread=0;
   int fill=-1; long wanted=start_msc+InpDelayMs;
   for(int i=0;i<ArraySize(t);i++) if(QuoteOk(t[i]) && t[i].time_msc>=wanted) { fill=i; break; }
   if(fill<0) return z;
   z.fill_msc=t[fill].time_msc; z.spread=t[fill].ask-t[fill].bid;
   double raw=(dir>0 ? t[fill].ask : t[fill].bid);
   double rawrisk=dir>0 ? raw-stop : stop-raw;
   z.entry=raw + dir*InpSlipR*rawrisk;
   double risk=dir>0 ? z.entry-stop : stop-z.entry;
   if(risk<=0.0) { z.status="invalid"; return z; }
   z.target=z.entry+dir*target_r*risk;
   for(int i=fill;i<ArraySize(t);i++)
     {
      if(!QuoteOk(t[i])) continue;
      double p=dir>0 ? t[i].bid : t[i].ask;
      double move=dir*(p-z.entry)/risk;
      z.mfe_r=MathMax(z.mfe_r,move); z.mae_r=MathMax(z.mae_r,-move);
      // Cùng tick: stop trước target, bảo thủ.
      if(dir*(p-stop)<=0.0)
        {
         z.status="stop"; z.r=move; z.exit_msc=t[i].time_msc; return z;
        }
      if(dir*(p-z.target)>=0.0)
        {
         z.status="target"; z.r=target_r; z.exit_msc=t[i].time_msc; return z;
        }
      if(t[i].time_msc>=end_msc)
        {
         z.status="timeout"; z.r=move; z.exit_msc=t[i].time_msc; return z;
        }
     }
   return z;
  }

void Done(int code) { if(InpCloseTerminal) TerminalClose(code); }

bool SelfTest()
  {
   MqlTick q[]; ArrayResize(q,4);
   for(int i=0;i<4;i++) { ZeroMemory(q[i]); q[i].time_msc=1000+i*1000; q[i].bid=100.0; q[i].ask=100.2; }
   q[1].bid=101.0; q[1].ask=101.2; q[2].bid=102.7; q[2].ask=102.9;
   WOut a=Simulate(q,1,99.0,2.0,1000,10000);
   bool ok1=(a.status=="target" && MathAbs(a.entry-100.2)<1e-9 && MathAbs(a.target-102.6)<1e-9);
   q[1].bid=98.5; q[1].ask=98.7; WOut b=Simulate(q,1,99.0,2.0,1000,10000);
   bool ok2=(b.status=="stop" && b.r<-1.0);
   PrintFormat("[W3_TICK] selftest target=%s stop_slip=%s",ok1?"PASS":"FAIL",ok2?"PASS":"FAIL");
   return ok1&&ok2;
  }

void OnStart()
  {
   if(InpSelfTest) { bool ok=SelfTest(); Done(ok?0:1); return; }
   if(InpOutput=="" || FileIsExist(InpOutput,FILE_COMMON)) { Print("[W3_TICK] output thiếu/đã tồn tại"); Done(1); return; }
   if(!SymbolSelect(InpSymbol,true)) { Print("[W3_TICK] SymbolSelect fail"); Done(1); return; }
   int rd=FileOpen(InpInput,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(rd==INVALID_HANDLE) { Print("[W3_TICK] input fail ",GetLastError()); Done(1); return; }
   string header=FileReadString(rd);
   if(header!="id;start_time;end_time;dir;stop;target_r;m1_r") { Print("[W3_TICK] header sai: ",header); FileClose(rd); Done(1); return; }
   int wr=FileOpen(InpOutput,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(wr==INVALID_HANDLE) { FileClose(rd); Done(1); return; }
   FileWriteString(wr,"id;dir;start_time;stop;target_r;m1_r;status;ticks;fill_msc;entry;target;tick_r;exit_msc;mfe_r;mae_r;spread\r\n");
   int checked=0,missing=0,invalid=0,errs=0; double sum=0.0;
   while(!FileIsEnding(rd))
     {
      string line=FileReadString(rd); if(line=="") continue;
      string f[]; if(StringSplit(line,';',f)!=7) { invalid++; continue; }
      datetime st=StringToTime(f[1]),et=StringToTime(f[2]); int dir=(int)StringToInteger(f[3]);
      double stop=StringToDouble(f[4]),tr=StringToDouble(f[5]),m1r=StringToDouble(f[6]);
      if(st<=0 || et<=st || (dir!=1&&dir!=-1) || stop<=0 || tr<=0) { invalid++; continue; }
      long s_msc=(long)st*1000,e_msc=(long)et*1000;
      MqlTick t[]; int n=0,err=0;
      for(int attempt=0;attempt<10;attempt++)
        {
         ResetLastError(); n=CopyTicksRange(InpSymbol,t,COPY_TICKS_ALL,(ulong)s_msc,(ulong)(e_msc+5000)); err=GetLastError();
         if(err==0) break; Sleep(1000);
        }
      if(err==0 && n>0 && t[n-1].time_msc<e_msc)
        {
         MqlTick tail[]; ResetLastError();
         int nt=CopyTicksRange(InpSymbol,tail,COPY_TICKS_ALL,(ulong)e_msc,(ulong)(e_msc+345600000)); int er2=GetLastError();
         if(er2==0 && nt>0) { ArrayResize(t,n+1); t[n]=tail[0]; n++; }
         else if(er2!=0) err=er2;
        }
      WOut z;
      if(err!=0 || n<=0)
        {
         z.status="missing"; z.fill_msc=0; z.entry=0; z.target=0; z.r=0; z.exit_msc=0; z.mfe_r=0; z.mae_r=0; z.spread=0; missing++;
         if(err!=0) errs++;
        }
      else
        {
         z=Simulate(t,dir,stop,tr,s_msc,e_msc);
         if(z.status=="missing") missing++; else if(z.status=="invalid") invalid++; else { checked++; sum+=z.r; }
        }
      FileWriteString(wr,StringFormat("%s;%d;%s;%.6f;%.3f;%.9f;%s;%d;%I64d;%.6f;%.6f;%.9f;%I64d;%.9f;%.9f;%.6f\r\n",
         f[0],dir,f[1],stop,tr,m1r,z.status,n,z.fill_msc,z.entry,z.target,z.r,z.exit_msc,z.mfe_r,z.mae_r,z.spread));
     }
   FileClose(rd); FileClose(wr);
   PrintFormat("[W3_TICK] checked=%d missing=%d invalid=%d errs=%d meanR=%.6f",checked,missing,invalid,errs,checked>0?sum/checked:0.0);
   Done((invalid>0||errs>0)?1:0);
  }
