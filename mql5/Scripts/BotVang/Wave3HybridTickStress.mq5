// Wave3HybridTickVerify.mq5 — tick verify H70 runner, research only, no orders.
#property script_show_inputs
input string InpSymbol="XAUUSDm";
input string InpInput="Wave3\\wave3_v3_hybrid_input.csv";
input string InpTrail="Wave3\\wave3_v3_trail_events.csv";
input string InpOutput="Wave3\\wave3_v3_hybrid_result.csv";
input int InpDelayMs=0;
input double InpSlipR=0.0;
input bool InpSelfTest=false;
input bool InpCloseTerminal=false;

struct HOut
  {
   string status;
   double r;
   long fill_msc,hit2_msc,exit_msc;
   double entry,spread,run_stop;
  };

bool QuoteOk(const MqlTick &q){ return q.bid>0.0 && q.ask>=q.bid; }
void Done(int code){ if(InpCloseTerminal) TerminalClose(code); }

int LowerBoundTime(const datetime &a[],datetime x)
  {
   int lo=0,hi=ArraySize(a);
   while(lo<hi){ int m=(lo+hi)/2; if(a[m]<x) lo=m+1; else hi=m; }
   return lo;
  }

HOut Simulate(const MqlTick &t[],int dir,double stop,long start_msc,long end_msc,bool use_be,
              const datetime &et[],const int &es[],const double &el[],const double &eb[])
  {
   HOut z; z.status="missing"; z.r=0; z.fill_msc=0; z.hit2_msc=0; z.exit_msc=0; z.entry=0; z.spread=0; z.run_stop=stop;
   int fill=-1; long wanted=start_msc+InpDelayMs;
   for(int i=0;i<ArraySize(t);i++) if(QuoteOk(t[i]) && t[i].time_msc>=wanted) { fill=i; break; }
   if(fill<0) return z;
   z.fill_msc=t[fill].time_msc; z.spread=t[fill].ask-t[fill].bid;
   double raw=(dir>0?t[fill].ask:t[fill].bid); double rr0=(dir>0?raw-stop:stop-raw);
   z.entry=raw+dir*InpSlipR*rr0;
   double risk=(dir>0?z.entry-stop:stop-z.entry);
   if(risk<=0){ z.status="invalid"; return z; }
   double target=z.entry+dir*2.0*risk;
   bool hit2=false; double realized=0.0;
   int ep=LowerBoundTime(et,(datetime)(z.fill_msc/1000));
   for(int i=fill;i<ArraySize(t);i++)
     {
      if(!QuoteOk(t[i])) continue;
      double p=(dir>0?t[i].bid:t[i].ask);
      if(!hit2)
        {
         if(dir*(p-stop)<=0){ z.status="stop"; z.r=dir*(p-z.entry)/risk; z.exit_msc=t[i].time_msc; return z; }
         if(dir*(p-target)>=0){ hit2=true; z.hit2_msc=t[i].time_msc; realized=1.4; z.run_stop=(use_be?z.entry:stop); continue; }
        }
      else
        {
         while(ep<ArraySize(et) && (long)et[ep]*1000<=t[i].time_msc)
           {
            if((long)et[ep]*1000>z.hit2_msc)
              {
               if(dir>0 && es[ep]<0) z.run_stop=MathMax(z.run_stop,el[ep]-eb[ep]);
               if(dir<0 && es[ep]>0) z.run_stop=MathMin(z.run_stop,el[ep]+eb[ep]);
              }
            ep++;
           }
         if(dir*(p-z.run_stop)<=0)
           {
            z.status="runner_stop"; z.r=realized+0.3*dir*(p-z.entry)/risk; z.exit_msc=t[i].time_msc; return z;
           }
        }
      if(t[i].time_msc>=end_msc)
        {
         z.status="timeout"; z.r=(hit2?realized+0.3*dir*(p-z.entry)/risk:dir*(p-z.entry)/risk); z.exit_msc=t[i].time_msc; return z;
        }
     }
   z.status="missing"; return z;
  }

bool LoadTrail(datetime &et[],int &es[],double &el[],double &eb[])
  {
   int rd=FileOpen(InpTrail,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(rd==INVALID_HANDLE) return false;
   if(FileReadString(rd)!="known_time;side;level;buffer"){ FileClose(rd); return false; }
   int n=0;
   while(!FileIsEnding(rd))
     {
      string line=FileReadString(rd); if(line=="") continue;
      string f[]; if(StringSplit(line,';',f)!=4) continue;
      datetime tm=StringToTime(f[0]); if(tm<=0) continue;
      ArrayResize(et,n+1); ArrayResize(es,n+1); ArrayResize(el,n+1); ArrayResize(eb,n+1);
      et[n]=tm; es[n]=(f[1]=="H"?1:-1); el[n]=StringToDouble(f[2]); eb[n]=StringToDouble(f[3]); n++;
     }
   FileClose(rd); return n>0;
  }

bool SelfTest()
  {
   MqlTick q[]; ArrayResize(q,5);
   for(int i=0;i<5;i++){ ZeroMemory(q[i]); q[i].time_msc=1000+i*1000; q[i].bid=100.0; q[i].ask=100.2; }
   q[1].bid=102.3; q[1].ask=102.5; q[2].bid=100.1; q[2].ask=100.3;
   datetime et[]; int es[]; double el[],eb[];
   HOut a=Simulate(q,1,99.2,1000,10000,true,et,es,el,eb);
   bool ok=(a.status=="runner_stop" && a.r<1.4 && a.r>1.3);
   PrintFormat("[W3H_TICK] selftest=%s r=%.6f",ok?"PASS":"FAIL",a.r); return ok;
  }

void OnStart()
  {
   if(InpSelfTest){ bool ok=SelfTest(); Done(ok?0:1); return; }
   if(InpOutput=="" || FileIsExist(InpOutput,FILE_COMMON)){ Print("[W3H_TICK] output missing/existing"); Done(1); return; }
   if(!SymbolSelect(InpSymbol,true)){ Done(1); return; }
   datetime et[]; int es[]; double el[],eb[];
   if(!LoadTrail(et,es,el,eb)){ Print("[W3H_TICK] trail load fail"); Done(1); return; }
   int rd=FileOpen(InpInput,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(rd==INVALID_HANDLE){ Print("[W3H_TICK] input fail"); Done(1); return; }
   string hdr=FileReadString(rd);
   if(hdr!="id;start_time;end_time;dir;stop;m1_struct_r;m1_be_r"){ Print("[W3H_TICK] bad header ",hdr); FileClose(rd); Done(1); return; }
   int wr=FileOpen(InpOutput,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(wr==INVALID_HANDLE){ FileClose(rd); Done(1); return; }
   FileWriteString(wr,"id;start_time;dir;stop;m1_struct_r;m1_be_r;ticks;struct_status;struct_r;be_status;be_r;fill_msc;entry;spread;struct_exit_msc;be_exit_msc\r\n");
   int checked=0,missing=0,errs=0,invalid=0; double ss=0,sb=0;
   while(!FileIsEnding(rd))
     {
      string line=FileReadString(rd); if(line=="") continue;
      string f[]; if(StringSplit(line,';',f)!=7){ invalid++; continue; }
      datetime st=StringToTime(f[1]), en=StringToTime(f[2]); int dir=(int)StringToInteger(f[3]); double stop=StringToDouble(f[4]);
      if(st<=0 || en<=st || (dir!=1&&dir!=-1) || stop<=0){ invalid++; continue; }
      long s_msc=(long)st*1000,e_msc=(long)en*1000; MqlTick t[]; int n=0,err=0;
      for(int a=0;a<10;a++){ ResetLastError(); n=CopyTicksRange(InpSymbol,t,COPY_TICKS_ALL,(ulong)s_msc,(ulong)(e_msc+5000)); err=GetLastError(); if(err==0) break; Sleep(1000); }
      if(err==0 && n>0 && t[n-1].time_msc<e_msc)
        {
         MqlTick tail[]; ResetLastError(); int nt=CopyTicksRange(InpSymbol,tail,COPY_TICKS_ALL,(ulong)e_msc,(ulong)(e_msc+345600000)); int er2=GetLastError();
         if(er2==0 && nt>0){ ArrayResize(t,n+1); t[n]=tail[0]; n++; } else if(er2!=0) err=er2;
        }
      HOut x,y;
      if(err!=0 || n<=0){ x.status="missing";x.r=0;y=x; missing++; if(err!=0)errs++; }
      else { x=Simulate(t,dir,stop,(long)st*1000,(long)en*1000,false,et,es,el,eb); y=Simulate(t,dir,stop,(long)st*1000,(long)en*1000,true,et,es,el,eb); if(x.status=="missing"||y.status=="missing")missing++; else if(x.status=="invalid"||y.status=="invalid")invalid++; else{checked++;ss+=x.r;sb+=y.r;} }
      FileWriteString(wr,StringFormat("%s;%s;%d;%.6f;%.9f;%.9f;%d;%s;%.9f;%s;%.9f;%I64d;%.6f;%.6f;%I64d;%I64d\r\n",
         f[0],f[1],dir,stop,StringToDouble(f[5]),StringToDouble(f[6]),n,x.status,x.r,y.status,y.r,x.fill_msc,x.entry,x.spread,x.exit_msc,y.exit_msc));
     }
   FileClose(rd); FileClose(wr);
   PrintFormat("[W3H_TICK] trail=%d checked=%d missing=%d invalid=%d errs=%d structR=%.6f beR=%.6f",
      ArraySize(et),checked,missing,invalid,errs,checked>0?ss/checked:0.0,checked>0?sb/checked:0.0);
   Done((invalid>0||errs>0)?1:0);
  }
