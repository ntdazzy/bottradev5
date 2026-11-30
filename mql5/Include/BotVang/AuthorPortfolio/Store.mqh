#ifndef BOTVANG_AUTHOR_PORTFOLIO_STORE
#define BOTVANG_AUTHOR_PORTFOLIO_STORE
#include <BotVang/AuthorPortfolio/Contract.mqh>
#ifdef BOTVANG_AUTHOR_PROTECTION
const int D_STATE_VERSION=14401;
#else
const int D_STATE_VERSION=12601;
#endif

class DStore
{
private:
   int m_owner,m_log;
   string m_folder,m_key;
   bool Error(const string event,const string kind)
   { PrintFormat("[AUTHOR_DEMO] module=Store event=%s type=%s code=%d",event,kind,GetLastError()); return false; }
   bool Digest(const string path,uchar &out[])
   {
      int file=FileOpen(path,FILE_READ|FILE_BIN|FILE_ANSI|FILE_COMMON); if(file==INVALID_HANDLE) return Error("HASH_FAILED","open");
      long size=(long)FileSize(file); uchar bytes[],key[];
      if(size<0||size>100000000||ArrayResize(bytes,(int)size)!=(int)size) { FileClose(file); return Error("HASH_FAILED","size"); }
      uint read=FileReadArray(file,bytes); FileClose(file);
      if((long)read!=size||CryptEncode(CRYPT_HASH_SHA256,bytes,key,out)!=32) return Error("HASH_FAILED","digest"); return true;
   }
public:
   DStore(void) { m_owner=m_log=INVALID_HANDLE; }
   bool Open(const DConfig &c,DHeader &header,DPlan &plans[],bool &restored)
   {
      m_folder=c.folder; m_key=c.account_key; restored=false;
      if(!DSafeName(m_key)||StringFind(m_folder,"..")>=0) return Error("OPEN_FAILED","path");
      m_owner=FileOpen(m_folder+"\\owner.lock",FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON);
      if(m_owner==INVALID_HANDLE) return Error("OPEN_FAILED","already_owned_or_lock_unavailable");
      string path=m_folder+"\\state.bin";
      if(FileIsExist(path,FILE_COMMON))
      {
         int file=FileOpen(path,FILE_READ|FILE_BIN|FILE_ANSI|FILE_COMMON); if(file==INVALID_HANDLE) return Error("RESTORE_FAILED","open");
         long size=(long)FileSize(file); uchar bytes[],key[],hash[],expected[];
         if(size<96||size>100000000) { FileClose(file); return Error("RESTORE_FAILED","length"); }
         ArrayResize(bytes,(int)size-32); ArrayResize(expected,32);
         bool ok=FileReadArray(file,bytes,0,(int)size-32)==size-32&&FileReadArray(file,expected,0,32)==32;
         ok=ok&&CryptEncode(CRYPT_HASH_SHA256,bytes,key,hash)==32;
         for(int i=0;i<32&&ok;i++) ok=hash[i]==expected[i];
         if(!ok) { FileClose(file); return Error("RESTORE_FAILED","checksum"); }
         FileSeek(file,0,SEEK_SET); string stored_key=FileReadString(file,64);
         if(FileReadStruct(file,header)!=sizeof(DHeader)||stored_key!=m_key||header.version!=D_STATE_VERSION||header.mode!=c.mode||
            header.last4!=c.last4||header.lot!=c.lot||header.start_balance!=c.start_balance||header.count<0||header.count>100000||
            size!=64+sizeof(DHeader)+(long)header.count*sizeof(DPlan)+32)
         { FileClose(file); return Error("RESTORE_FAILED","identity_or_schema"); }
#ifdef BOTVANG_AUTHOR_PROTECTION
         if(header.use_breakeven!=c.use_breakeven||header.breakeven_r!=c.breakeven_r||
            header.partial_r!=c.partial_r||header.partial_percent!=c.partial_percent)
         { FileClose(file); return Error("RESTORE_FAILED","profit_settings_changed"); }
#endif
         if(ArrayResize(plans,header.count)!=header.count) { FileClose(file); return Error("RESTORE_FAILED","memory"); }
         for(int i=0;i<header.count;i++)
         {
            if(FileReadStruct(file,plans[i])!=sizeof(DPlan)||!DValidPlan(plans[i])||!DProviderAllowed(c,plans[i]))
            { FileClose(file); return Error("RESTORE_FAILED","plan"); }
            for(int j=0;j<i;j++) if(plans[i].provider==plans[j].provider&&plans[i].known==plans[j].known&&plans[i].side==plans[j].side)
            { FileClose(file); return Error("RESTORE_FAILED","duplicate_signal"); }
         }
         FileClose(file); restored=true;
      }
      else
      {
         ZeroMemory(header); header.version=D_STATE_VERSION; header.mode=c.mode; header.last4=c.last4; header.lot=c.lot; header.start_balance=c.start_balance;
#ifdef BOTVANG_AUTHOR_PROTECTION
         header.use_breakeven=c.use_breakeven; header.breakeven_r=c.breakeven_r;
         header.partial_r=c.partial_r; header.partial_percent=c.partial_percent;
#endif
         for(int i=0;i<26;i++) { header.seed[i]=header.last_open[i]=-1; header.seq[i]=-1; header.hash[i]=2166136261; }
         ArrayResize(plans,0);
      }
      string log=m_folder+"\\events.csv"; bool exists=FileIsExist(log,FILE_COMMON);
      m_log=FileOpen(log,FILE_READ|FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,',',CP_UTF8);
      if(m_log==INVALID_HANDLE) return Error("OPEN_FAILED","journal");
      if(!exists) FileWrite(m_log,"event","symbol","provider","known_ms","quote_ms","side","source_entry","fill","stop","target","volume","status","position_id","retcode","bid","ask","stop_trial","target_trial","detail","atr","seq","expires_ms","request_ms","action","attempt","token","exit_reason");
      FileSeek(m_log,0,SEEK_END); return true;
   }
   bool Save(DHeader &header,const DPlan &plans[])
   {
      header.count=ArraySize(plans); string temp=m_folder+"\\state.new",dest=m_folder+"\\state.bin";
      int file=FileOpen(temp,FILE_WRITE|FILE_BIN|FILE_ANSI|FILE_COMMON); if(file==INVALID_HANDLE) return Error("SAVE_FAILED","open");
      bool ok=FileWriteString(file,m_key,64)==64&&FileWriteStruct(file,header)==sizeof(DHeader);
      for(int i=0;i<header.count&&ok;i++) ok=FileWriteStruct(file,plans[i])==sizeof(DPlan);
      FileFlush(file); FileClose(file); if(!ok) return Error("SAVE_FAILED","write");
      uchar hash[]; if(!Digest(temp,hash)) return false;
      file=FileOpen(temp,FILE_READ|FILE_WRITE|FILE_BIN|FILE_ANSI|FILE_COMMON); if(file==INVALID_HANDLE) return Error("SAVE_FAILED","append_open");
      FileSeek(file,0,SEEK_END); ok=FileWriteArray(file,hash)==32; FileFlush(file); FileClose(file);
      if(!ok||!FileMove(temp,FILE_COMMON,dest,FILE_COMMON|FILE_REWRITE)) return Error("SAVE_FAILED","atomic_replace"); return true;
   }
   bool Log(const string event,const DConfig &c,const DPlan &p,const MqlTick &q,const string detail)
   {
      if(m_log==INVALID_HANDLE) return false;
      ResetLastError(); uint count=FileWrite(m_log,event,c.symbol,DName(p.provider),p.known,q.time_msc,p.side,
         RNumber(p.source_entry),RNumber(p.fill),RNumber(p.stop),RNumber(p.target),p.volume,p.status,p.position_id,p.retcode,
         RNumber(q.bid),RNumber(q.ask),DStopTrial(p.provider),DTargetTrial(p.provider),detail,RNumber(p.atr),p.seq,p.expires,p.request_ms,p.last_action,p.action_number,DToken(p),DExitName(p.exit_reason));
      if(count==0) return Error("LOG_FAILED","write"); FileFlush(m_log); return true;
   }
   void Close(void)
   { if(m_log!=INVALID_HANDLE) FileClose(m_log); if(m_owner!=INVALID_HANDLE) FileClose(m_owner); m_log=m_owner=INVALID_HANDLE; }
};
#endif
