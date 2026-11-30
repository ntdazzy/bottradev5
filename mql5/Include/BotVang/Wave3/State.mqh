#ifndef WAVE3_STATE_MQH
#define WAVE3_STATE_MQH
#include "Engine.mqh"

string W3JsonField(const string json,const string key)
  {
   int p=StringFind(json,"\""+key+"\":"); if(p<0) return ""; p+=StringLen(key)+3;
   while(p<StringLen(json) && StringGetCharacter(json,p)==' ') p++;
   if(StringGetCharacter(json,p)=='"') { int end=StringFind(json,"\"",p+1); return end<0?"":StringSubstr(json,p+1,end-p-1); }
   int end=p; while(end<StringLen(json) && StringGetCharacter(json,end)!=',' && StringGetCharacter(json,end)!='}') end++;
   return StringSubstr(json,p,end-p);
  }
string W3FileHash(const string path)
  {
   int f=FileOpen(path,FILE_READ|FILE_BIN|FILE_COMMON|FILE_SHARE_READ); if(f==INVALID_HANDLE) return "";
   ulong n=FileSize(f); if(n>2147483647){ FileClose(f); return ""; }
   uchar data[],key[],hash[]; ArrayResize(data,(int)n);
   uint read=n>0?FileReadArray(f,data):0; FileClose(f);
   if(read!=(uint)n || CryptEncode(CRYPT_HASH_SHA256,data,key,hash)<=0) return "";
   string result=""; for(int i=0;i<ArraySize(hash);i++) result+=StringFormat("%02x",(int)hash[i]); return result;
  }
string W3Fingerprint(W3Engine &engine)
  {
   W3Basket p=engine.manager.p; int n=ArraySize(engine.series.m5);
   string s=p.signal_id+"|"+p.status+"|"+(string)(int)p.active+"|"+(string)(int)p.unresolved+"|"+(string)p.entry_ms+"|"+(string)p.deadline_ms+"|"+(string)p.hit1_ms+"|"+(string)p.hit2_ms+"|"+(string)p.exit_ms+"|"+(string)p.release_ms;
   s+="|"+W3D(p.entry)+"|"+W3D(p.initial_stop)+"|"+W3D(p.stop)+"|"+W3D(p.risk)+"|"+W3D(p.remaining)+"|"+W3D(p.realized)+"|"+W3D(p.r)+"|"+W3D(p.mfe)+"|"+W3D(p.mae)+"|"+(string)p.trail_updates+"|"+(string)p.rejected_pre_entry;
   s+="|"+(string)p.side+"|"+(string)p.last_quote_ms+"|"+(string)(int)p.r_valid;
   s+="|"+(string)engine.series.cursor+"|"+(string)n+"|"+W3PivotId(engine.structure.last);
   W3Signal snapshot;engine.structure.Snapshot(engine.structure.last,snapshot);
   s+="|"+W3PivotId(snapshot.h1)+"|"+W3D(snapshot.h1.price)+"|"+W3PivotId(snapshot.h2)+"|"+W3D(snapshot.h2.price);
   s+="|"+W3PivotId(snapshot.l1)+"|"+W3D(snapshot.l1.price)+"|"+W3PivotId(snapshot.l2)+"|"+W3D(snapshot.l2.price);
   s+="|"+(string)snapshot.waves+"|"+(string)snapshot.opposite_waves+"|"+(string)ArraySize(engine.pending);
   if(n>0) { W3Values v=engine.series.m5[n-1].v; s+="|"+W3D(v.atr)+"|"+W3D(v.ema20)+"|"+W3D(v.ema50)+"|"+W3D(v.rsi)+"|"+W3D(v.sum)+"|"+W3D(v.sum2)+"|"+W3D(v.up)+"|"+W3D(v.down); }
   W3Bar b=engine.series.current.b;
   s+="|"+(string)(int)engine.series.pending+"|"+(string)b.t+"|"+W3D(b.o)+"|"+W3D(b.h)+"|"+W3D(b.l)+"|"+W3D(b.c)+"|"+W3D(b.volume);
   return s;
  }

class W3State
  {
private:
   int m_owner;
   string Read(const string path)
     { int f=FileOpen(path,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8); if(f==INVALID_HANDLE) return "";
       string s=""; while(!FileIsEnding(f)) s+=FileReadString(f); FileClose(f); return s; }
public:
   string folder,seed_hash,checkpoint,run_version,build_id;
   long start_ms,processed,last_raw_ms,same_ms_count;
   bool healthy,restored;
   W3State() { m_owner=INVALID_HANDLE; healthy=true; restored=false; start_ms=0; processed=0; last_raw_ms=0; same_ms_count=0; }
   bool Open(const string path,const string seed,const long initial_start,const bool global_owner=true)
     {
      folder=path; FolderCreate(folder,FILE_COMMON); healthy=true;
      if(global_owner)
        {
         m_owner=FileOpen("Wave3\\forward\\XAUUSDm.owner",FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON);
         if(m_owner==INVALID_HANDLE){ W3Error("State","OBSERVER_ALREADY_RUNNING",folder); return false; }
        }
      seed_hash=W3FileHash(seed); if(seed_hash==""){ W3Error("State","SEED_HASH_FAILED",seed); return false; }
      bool exists=FileIsExist(folder+"\\state.json",FILE_COMMON);
      string json=exists?Read(folder+"\\state.json"):"";
      if(exists)
        {
         if(run_version!="" && (W3JsonField(json,"version")!=run_version || W3JsonField(json,"build_id")!=build_id))
           { W3Error("State","BUILD_CHANGED",folder);return false; }
         if(W3JsonField(json,"schema")!=WAVE3_VERSION || W3JsonField(json,"seed_sha256")!=seed_hash || W3JsonField(json,"complete")!="true")
           { W3Error("State","INVALID_CHECKPOINT",folder); return false; }
         start_ms=StringToInteger(W3JsonField(json,"start_ms")); processed=StringToInteger(W3JsonField(json,"processed_quotes"));
         last_raw_ms=StringToInteger(W3JsonField(json,"last_raw_ms")); same_ms_count=StringToInteger(W3JsonField(json,"same_ms_count"));
         checkpoint=W3JsonField(json,"fingerprint");restored=true;
         if(start_ms<=0 || processed<0 || checkpoint==""){ W3Error("State","MISSING_CHECKPOINT_FIELDS",folder); return false; }
        }
      else
        {
         if(FileIsExist(folder+"\\quotes.bin",FILE_COMMON) || FileIsExist(folder+"\\signals.csv",FILE_COMMON))
           { W3Error("State","STATE_MISSING_FOR_EXISTING_RUN",folder); return false; }
         start_ms=initial_start;processed=0;last_raw_ms=0;same_ms_count=0;restored=false;
        }
      return true;
     }
   bool Save(W3Engine &engine)
     {
      W3Basket p=engine.manager.p;
      string body="{\"schema\":\""+WAVE3_VERSION+"\",\"symbol\":\""+W3_SYMBOL+"\",\"timezone\":\"UTC\",\"observe_only\":true";
      if(run_version!="") body+=",\"version\":\""+run_version+"\",\"build_id\":\""+build_id+"\"";
      body+=",\"seed_sha256\":\""+seed_hash+"\",\"start_ms\":"+(string)start_ms+",\"processed_quotes\":"+(string)processed+",\"last_raw_ms\":"+(string)last_raw_ms+",\"same_ms_count\":"+(string)same_ms_count;
      body+=",\"fingerprint\":\""+W3Fingerprint(engine)+"\",\"basket\":{\"signal_id\":\""+p.signal_id+"\",\"status\":\""+p.status+"\",\"active\":"+(p.active?"true":"false")+",\"unresolved\":"+(p.unresolved?"true":"false");
      body+=",\"entry_ms\":"+(string)p.entry_ms+",\"entry\":"+W3N(p.entry)+",\"initial_stop\":"+W3N(p.initial_stop)+",\"stop\":"+W3N(p.stop)+",\"risk\":"+W3N(p.risk)+",\"deadline_ms\":"+(string)p.deadline_ms;
      body+=",\"hit1_ms\":"+(string)p.hit1_ms+",\"hit2_ms\":"+(string)p.hit2_ms+",\"remaining\":"+W3N(p.remaining)+",\"realized\":"+W3N(p.realized)+",\"R\":"+(p.r_valid?W3N(p.r):"null")+"},\"complete\":true}";
      string tmp=folder+"\\state.tmp.json";
      int f=FileOpen(tmp,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
      if(f==INVALID_HANDLE){ healthy=false; W3Error("State","WRITE_OPEN_FAILED",folder); return false; }
      uint written=FileWriteString(f,body+"\r\n"); FileFlush(f); FileClose(f);
      if(written==0 || !FileMove(tmp,FILE_COMMON,folder+"\\state.json",FILE_COMMON|FILE_REWRITE))
        { healthy=false; W3Error("State","SAVE_FAILED",folder); return false; }
      checkpoint=W3Fingerprint(engine);healthy=true;return true;
     }
   void Close() { if(m_owner!=INVALID_HANDLE) FileClose(m_owner); m_owner=INVALID_HANDLE; }
  };
#endif
