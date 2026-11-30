#ifndef WAVE3_FORWARD_HEALTH_MQH
#define WAVE3_FORWARD_HEALTH_MQH
#include "Panel.mqh"

string W3JsonEscape(string text)
  { StringReplace(text,"\\","\\\\");StringReplace(text,"\"","\\\"");StringReplace(text,"\r"," ");StringReplace(text,"\n"," ");return text; }
string W3ReadText(const string path)
  {
   int f=FileOpen(path,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,0,CP_UTF8);
   if(f==INVALID_HANDLE) return "";
   string result="";while(!FileIsEnding(f)) result+=FileReadString(f);FileClose(f);return result;
  }
string W3ISO(const long ms)
  { string date=StringSubstr(W3UTC(ms),0,10);StringReplace(date,".","-");return date+"T"+StringSubstr(W3UTC(ms),11); }
// Operational classification only. Never used by the strategy.
int W3MarketOpen(const long ms)
  {
   MqlDateTime now;TimeToStruct((datetime)(ms/1000),now);int seconds=now.hour*3600+now.min*60+now.sec;
   bool any=false,opened=false;
   for(int day=0;day<7;day++) for(uint index=0;index<16;index++)
     {
      datetime from,to;if(!SymbolInfoSessionQuote(W3_SYMBOL,(ENUM_DAY_OF_WEEK)day,index,from,to)) break;
      any=true;long begin=(long)from,end=(long)to;if(end<=begin) end+=86400;
      long at=seconds;
      if(day==(now.day_of_week+6)%7) at+=86400;
      else if(day!=now.day_of_week) continue;
      if(at>=begin && at<end) opened=true;
     }
   return any?(opened?1:0):-1;
  }

class W3ForwardHealth
  {
private:
   string m_folder,m_seed,m_kind;
   long m_last_poll,m_last_heartbeat;
   bool m_connected,m_started,m_stale_tick,m_stale_m5;
   bool StartupFailure(const string event,const string detail)
     {
      W3Error("ForwardHealth",event,detail);
      int f=FileOpen(m_folder+"\\warnings.csv",FILE_READ|FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,0,CP_UTF8);
      if(f!=INVALID_HANDLE)
        {
         if(FileSize(f)==0) FileWriteString(f,"schema;symbol;record_id;utc_epoch;utc_text;version;build_id;dataset_kind;severity;event;detail;data_status;END\r\n");
         FileSeek(f,0,SEEK_END);long now=W3ObservedMillis();
         FileWriteString(f,WAVE3_VERSION+";"+W3_SYMBOL+";STARTUP_FAILED|"+(string)now+"|"+(string)GetTickCount64()+";"+(string)now+";"+W3UTC(now)+";"+W3_BUILD_VERSION+";"+W3_BUILD_ID+";"+m_kind+";ERROR;"+event+";"+W3Cell(detail)+";DATA_UNCERTAIN;END\r\n");
         FileFlush(f);FileClose(f);
        }
      return false;
     }
   string Environment(W3Session &session)
     {
      MqlTick tick;ZeroMemory(tick);SymbolInfoTick(W3_SYMBOL,tick);
      int n=ArraySize(session.engine.series.m5);bool ready=n>0 && session.engine.series.m5[n-1].v.ready;
      string body="{\"version\":\""+W3_BUILD_VERSION+"\",\"build_id\":\""+W3_BUILD_ID+"\",\"symbol\":\""+W3JsonEscape(_Symbol)+"\",\"chart_timeframe\":\""+EnumToString((ENUM_TIMEFRAMES)_Period)+"\"";
      body+=",\"broker_server\":\""+W3JsonEscape(AccountInfoString(ACCOUNT_SERVER))+"\",\"digits\":"+(string)SymbolInfoInteger(W3_SYMBOL,SYMBOL_DIGITS)+",\"point\":"+W3N(SymbolInfoDouble(W3_SYMBOL,SYMBOL_POINT))+",\"tick_size\":"+W3N(SymbolInfoDouble(W3_SYMBOL,SYMBOL_TRADE_TICK_SIZE));
      body+=",\"tick_value_used\":false,\"bid\":"+W3N(tick.bid)+",\"ask\":"+W3N(tick.ask)+",\"spread\":"+W3N(tick.ask-tick.bid)+",\"tick_ms\":"+(string)tick.time_msc;
      body+=",\"utc_epoch\":"+(string)W3ObservedMillis()+",\"terminal_time\":"+(string)(long)TimeCurrent()+",\"server_time\":"+(string)(long)TimeTradeServer();
      body+=",\"m1_available\":"+(string)ArraySize(session.engine.series.m1)+",\"m5_available\":"+(string)n+",\"native_m1_bars\":"+(string)Bars(W3_SYMBOL,PERIOD_M1)+",\"native_m5_bars\":"+(string)Bars(W3_SYMBOL,PERIOD_M5);
      body+=",\"indicator_ready\":"+(ready?"true":"false")+",\"state_restored\":"+(session.state.restored?"true":"false")+",\"observe_only\":true,\"terminal_trade_allowed\":"+(TerminalInfoInteger(TERMINAL_TRADE_ALLOWED)?"true":"false")+"}";
      return body;
     }
public:
   W3ForwardHealth() { m_last_poll=0;m_last_heartbeat=0;m_started=false;m_stale_tick=false;m_stale_m5=false;m_connected=false; }
   bool Start(W3Session &session,const string folder,const string seed,const bool test_fixture=false,const long test_start=0,const bool native_history=true,const bool global_owner=true)
     {
      m_folder=folder;m_seed=seed;m_kind=MQLInfoInteger(MQL_TESTER) || test_fixture?"TEST":"FORWARD";
      if(!OBSERVE_ONLY || WAVE3_OBSERVE_ONLY!=1) return StartupFailure("OBSERVE_GUARD","observe-only constants must be true");
      if(_Symbol!=W3_SYMBOL) return StartupFailure("WRONG_SYMBOL",_Symbol);
      if(m_kind=="FORWARD" && (folder!="Wave3\\forward\\"+W3_BUILD_VERSION || seed!="Wave3\\observer\\seed_m1.bin"))
         return StartupFailure("CONFIG_MISMATCH","use the frozen folder and seed");
      if(m_kind=="FORWARD" && TimeTradeServer()>0 && MathAbs((long)TimeTradeServer()-(long)TimeGMT())>60)
         return StartupFailure("TIMEZONE_MISMATCH","server time must match UTC within 60 seconds");
      string build_path="Wave3\\builds\\"+W3_BUILD_VERSION+"\\build.json",build=W3ReadText(build_path);
      if(W3JsonField(build,"version")!=W3_BUILD_VERSION || W3JsonField(build,"build_id")!=W3_BUILD_ID || W3JsonField(build,"source_sha256")!=W3_BUILD_SOURCE_SHA || W3JsonField(build,"spec_sha256")!=W3_BUILD_SPEC_SHA || W3JsonField(build,"config_sha256")!=W3_BUILD_CONFIG_SHA)
         return StartupFailure("BUILD_MANIFEST_MISMATCH",build_path);
      if(m_kind=="FORWARD" && W3JsonField(build,"status")!="FROZEN") return StartupFailure("BUILD_NOT_FROZEN",build_path);
      if(m_kind=="FORWARD")
        {
         string frozen=W3JsonField(build,"frozen_utc");StringReplace(frozen,"T"," ");StringReplace(frozen,"Z","");StringReplace(frozen,"-",".");
         long freeze_ms=(long)StringToTime(frozen)*1000;
         if(freeze_ms<=0 || W3ObservedMillis()<freeze_ms) return StartupFailure("CLOCK_BEFORE_FREEZE","UTC clock is earlier than the sealed build");
        }
      if(W3FileHash("Wave3\\builds\\"+W3_BUILD_VERSION+"\\config.json")!=W3_BUILD_CONFIG_SHA)
         return StartupFailure("CONFIG_HASH_MISMATCH","frozen config.json");
      string old_metadata=W3ReadText(folder+"\\metadata.json");
      if(old_metadata!="" && (W3JsonField(old_metadata,"build_id")!=W3_BUILD_ID || W3JsonField(old_metadata,"dataset_kind")!=m_kind))
         return StartupFailure("DATASET_BUILD_MISMATCH",folder);
      if(old_metadata=="" && FileIsExist(folder+"\\signals.csv",FILE_COMMON))
         return StartupFailure("METADATA_MISSING",folder);
      session.journal.ConfigureForward(m_kind);session.state.run_version=W3_BUILD_VERSION;session.state.build_id=W3_BUILD_ID;
      long start=test_fixture?test_start:W3ObservedMillis();
      if(!session.Start(folder,seed,start,native_history,global_owner)) return StartupFailure("SESSION_START_FAILED",session.status);
      if(!session.journal.InitHealth(folder)) return StartupFailure("HEALTH_LOG_OPEN_FAILED",folder);
      if(m_kind=="FORWARD" && session.state.seed_hash!=W3_BUILD_SEED_SHA) return StartupFailure("SEED_HASH_MISMATCH",seed);
      int n=ArraySize(session.engine.series.m5);
      if(n==0 || !session.engine.series.m5[n-1].v.ready) return StartupFailure("INDICATORS_NOT_READY","closed M5 history not ready");
      if(old_metadata!="" && StringToInteger(W3JsonField(old_metadata,"forward_start_ms"))!=session.state.start_ms)
         return StartupFailure("FORWARD_START_MISMATCH",folder);
      if(old_metadata=="")
        {
         string metadata="{\"version\":\""+W3_BUILD_VERSION+"\",\"build_id\":\""+W3_BUILD_ID+"\",\"source_sha256\":\""+W3_BUILD_SOURCE_SHA+"\",\"master_spec_sha256\":\""+W3_BUILD_SPEC_SHA+"\",\"config_sha256\":\""+W3_BUILD_CONFIG_SHA+"\"";
         metadata+=",\"compile_timestamp_utc\":\""+W3JsonField(build,"compile_timestamp_utc")+"\",\"ea_version\":\""+W3JsonField(build,"ea_version")+"\",\"frozen_utc\":\""+W3JsonField(build,"frozen_utc")+"\"";
         metadata+=",\"dataset_kind\":\""+m_kind+"\",\"forward_start_ms\":"+(string)session.state.start_ms+",\"forward_start_utc\":\""+W3ISO(session.state.start_ms)+"\",\"timestamp_unit\":\"milliseconds UTC\"";
         metadata+=",\"seed_path\":\""+W3JsonEscape(seed)+"\",\"seed_sha256\":\""+session.state.seed_hash+"\",\"observe_only\":true,\"heartbeat_seconds\":300,\"checkpoints\":[25,50,100],\"B2_V2\":\"observation only\",\"startup\":"+Environment(session)+",\"complete\":true}";
         int f=FileOpen(folder+"\\metadata.json",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
         if(f==INVALID_HANDLE) return StartupFailure("METADATA_WRITE_FAILED",folder);
         uint written=FileWriteString(f,metadata+"\r\n");FileFlush(f);FileClose(f);
         if(written==0) return StartupFailure("METADATA_WRITE_FAILED",folder);
        }
      m_connected=(bool)TerminalInfoInteger(TERMINAL_CONNECTED);m_started=true;m_last_poll=W3ObservedMillis();m_last_heartbeat=0;
      MqlTick latest;ZeroMemory(latest);SymbolInfoTick(W3_SYMBOL,latest);
      W3Quote context;context.t=latest.time_msc;context.bid=latest.bid;context.ask=latest.ask;session.journal.context_quote=context;
      session.journal.Operation("STARTUP",Environment(session));
      if(session.state.restored) session.journal.Operation("STATE_RESTORE","quotes="+(string)session.state.processed+"; source replay verified");
      if(session.state.restored && session.journal.last_heartbeat_ms>0 && W3ObservedMillis()-session.journal.last_heartbeat_ms>W3_PROCESS_GAP_SECONDS*1000)
         session.journal.Warning("RESTART_GAP","no persisted heartbeat for "+(string)(W3ObservedMillis()-session.journal.last_heartbeat_ms)+" ms before restart");
      if(_Period!=PERIOD_M5) session.journal.Warning("CHART_TIMEFRAME","strategy remains M5; chart="+EnumToString((ENUM_TIMEFRAMES)_Period));
      if(!m_connected){session.journal.Operation("DISCONNECT","disconnected at startup");session.journal.Warning("DISCONNECTED_AT_START","waiting for terminal connection");}
      Poll(session,true);return session.journal.healthy;
     }
   // Public only so the native fixture can exercise the exact transition handler.
   void Connection(W3Session &session,const bool connected)
     {
      if(connected==m_connected) return;
      m_connected=connected;session.journal.Operation(connected?"RECONNECT":"DISCONNECT",connected?"request all quotes since saved timestamp":"terminal disconnected; no invented prices");
      if(!connected) session.journal.Warning("DISCONNECT","waiting for complete quote history");
     }
   void Poll(W3Session &session,const bool force=false,const bool alive=true)
     {
      if(!m_started) return;long now=W3ObservedMillis();
      if(!force && now==m_last_poll) return; // Timer/health work at most once per UTC second.
      if(m_last_poll>0 && now-m_last_poll>W3_PROCESS_GAP_SECONDS*1000)
         session.journal.Warning("PROCESS_GAP","no timer callback for "+(string)(now-m_last_poll)+" ms; cause not inferred");
      if(m_last_poll>now) session.journal.Warning("CLOCK_REGRESSION",(string)(now-m_last_poll),true,"ERROR");
      m_last_poll=now;Connection(session,(bool)TerminalInfoInteger(TERMINAL_CONNECTED));
      MqlTick tick;ZeroMemory(tick);SymbolInfoTick(W3_SYMBOL,tick);
      W3Quote q;q.t=tick.time_msc;q.bid=tick.bid;q.ask=tick.ask;
      int m1=session.engine.series.cursor,m5=ArraySize(session.engine.series.m5);
      long m1_close=m1>0?(session.engine.series.m1[m1-1].t+60)*1000:0,m5_close=m5>0?(session.engine.series.m5[m5-1].b.t+300)*1000:0;
      int open=W3MarketOpen(now);
      bool stale_tick=open==1 && (q.t<=0 || now-q.t>120000),stale_m5=open==1 && (m5_close<=0 || now-m5_close>600000);
      if(stale_tick && !m_stale_tick) session.journal.Warning("STALE_TICK","no recent quote while broker session is open");
      if(stale_m5 && !m_stale_m5) session.journal.Warning("STALE_M5","closed M5 data is late");
      m_stale_tick=stale_tick;m_stale_m5=stale_m5;
      if(force || now-m_last_heartbeat>=W3_HEARTBEAT_SECONDS*1000)
        {
         if(open<0) session.journal.Warning("SESSION_SCHEDULE_UNKNOWN","broker quote sessions unavailable");
         session.journal.Heartbeat(now,q.t,m1_close,m5_close,q,session.engine.manager.p.active,session.state.healthy,m_connected,open,session.status,session.state.processed,(bool)TerminalInfoInteger(TERMINAL_TRADE_ALLOWED),alive);
         m_last_heartbeat=now;
        }
      if(!session.journal.healthy){session.healthy=false;session.status="FORWARD_LOG_WRITE_FAILED";}
     }
   void Stop(W3Session &session,const int reason)
     { if(m_started){session.journal.Operation("SHUTDOWN","reason="+(string)reason);Poll(session,true,false);}m_started=false; }
  };
#endif
