// Read-only real-quote exporter for the frozen Wave3 clean study. No orders.
#property script_show_inputs
input string InpSymbol="XAUUSDm";
input string InpFolder="Wave3\\clean_20261002_v1";
input bool InpSelfTest=false;
input bool InpCloseTerminal=false;

struct CleanQuote { long t; double bid; double ask; };

void Done(int code) { if(InpCloseTerminal) TerminalClose(code); }

bool SelfTest()
  {
   string path=InpFolder+"\\binary_selftest.bin";
   FolderCreate(InpFolder,FILE_COMMON);
   int f=FileOpen(path,FILE_WRITE|FILE_BIN|FILE_COMMON);
   if(f==INVALID_HANDLE) return false;
   CleanQuote q[]; ArrayResize(q,2);
   q[0].t=1790812800123; q[0].bid=4000.25; q[0].ask=4000.47;
   q[1].t=1790812800456; q[1].bid=4000.30; q[1].ask=4000.52;
   uint written=FileWriteArray(f,q); ulong bytes=FileTell(f); FileClose(f);
   bool ok=(written==2 && bytes==48);
   PrintFormat("[W3_CLEAN_EXPORT] selftest=%s records=%u bytes=%I64u",ok?"PASS":"FAIL",written,bytes);
   return ok;
  }

void OnStart()
  {
   if(InpSelfTest){ bool ok=SelfTest(); Done(ok?0:1); return; }
   if(!SymbolSelect(InpSymbol,true)){ PrintFormat("[W3_CLEAN_EXPORT] symbol error=%d",GetLastError()); Done(1); return; }
   FolderCreate(InpFolder,FILE_COMMON);
   int rd=FileOpen(InpFolder+"\\tick_days.txt",FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(rd==INVALID_HANDLE){ PrintFormat("[W3_CLEAN_EXPORT] input error=%d",GetLastError()); Done(1); return; }
   int manifest=FileOpen(InpFolder+"\\tick_manifest.csv",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(manifest==INVALID_HANDLE){ FileClose(rd); Done(1); return; }
   FileWriteString(manifest,"day;status;quotes;invalid;first_msc;last_msc;error\r\n");
   int days=0,failed=0;
   while(!FileIsEnding(rd))
     {
      string day=FileReadString(rd); if(day=="") continue;
      datetime start=StringToTime(day+" 00:00:00");
      if(start<=0){ Print("[W3_CLEAN_EXPORT] bad day ",day); failed++; continue; }
      string name=day; StringReplace(name,".","");
      string bin=InpFolder+"\\"+name+".bin", okfile=InpFolder+"\\"+name+".ok";
      if(FileIsExist(bin,FILE_COMMON) && FileIsExist(okfile,FILE_COMMON))
        {
         int old=FileOpen(okfile,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
         if(old!=INVALID_HANDLE){ FileWriteString(manifest,FileReadString(old)+"\r\n"); FileClose(old); days++; continue; }
        }
      MqlTick ticks[]; int n=-1,err=0;
      for(int attempt=0;attempt<4;attempt++)
        {
         ResetLastError();
         n=CopyTicksRange(InpSymbol,ticks,COPY_TICKS_ALL,(ulong)start*1000,(ulong)(start+86400)*1000-1);
         err=GetLastError(); if(err==0) break; Sleep(1000);
        }
      if(err!=0 || n<0)
        {
         FileWriteString(manifest,StringFormat("%s;MISSING_TICK;0;0;0;0;%d\r\n",day,err));
         PrintFormat("[W3_CLEAN_EXPORT] day=%s missing n=%d err=%d",day,n,err); failed++; FileFlush(manifest); continue;
        }
      CleanQuote q[]; ArrayResize(q,n); int used=0,bad=0;
      for(int i=0;i<n;i++)
        {
         if(ticks[i].bid<=0 || ticks[i].ask<ticks[i].bid){ bad++; continue; }
         q[used].t=ticks[i].time_msc; q[used].bid=ticks[i].bid; q[used].ask=ticks[i].ask; used++;
        }
      ArrayResize(q,used);
      int fh=FileOpen(bin,FILE_WRITE|FILE_BIN|FILE_COMMON);
      if(fh==INVALID_HANDLE){ PrintFormat("[W3_CLEAN_EXPORT] file error=%d",GetLastError()); failed++; continue; }
      uint count=used>0?FileWriteArray(fh,q):0; ulong bytes=FileTell(fh); FileClose(fh);
      if(count!=(uint)used || bytes!=(ulong)used*24){ Print("[W3_CLEAN_EXPORT] short write ",day); failed++; continue; }
      long first=used>0?q[0].t:0,last=used>0?q[used-1].t:0;
      string row=StringFormat("%s;OK;%d;%d;%I64d;%I64d;0",day,used,bad,first,last);
      int marker=FileOpen(okfile,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
      if(marker==INVALID_HANDLE){ failed++; continue; }
      FileWriteString(marker,row); FileClose(marker);
      FileWriteString(manifest,row+"\r\n"); FileFlush(manifest); days++;
      if(days%10==0) PrintFormat("[W3_CLEAN_EXPORT] days=%d latest=%s quotes=%d",days,day,used);
     }
   FileClose(rd); FileClose(manifest);
   PrintFormat("[W3_CLEAN_EXPORT] DONE days=%d failed=%d",days,failed);
   Done(failed>0?1:0);
  }
