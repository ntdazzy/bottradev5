#ifndef WAVE3_DEMO_CENT10_HEALTH_MQH
#define WAVE3_DEMO_CENT10_HEALTH_MQH
#include "Runtime.mqh"

bool W3DemoQualification(const string json,const string account_key,const string source_hash)
  {
   string tested=W3JsonField(json,"symbol");
   bool symbol_ok=tested==W3_SYMBOL || (tested=="BTCUSDm" && W3JsonField(json,"target_symbol")==W3_SYMBOL && W3JsonField(json,"user_authorized_btc_mechanical_test")=="true");
   if(StringLen(source_hash)!=64 || W3JsonField(json,"version")!=W3_DEMO_VERSION ||
      W3JsonField(json,"account_key")!=account_key || W3JsonField(json,"source_hash")!=source_hash ||
      W3JsonField(json,"dataset_kind")!="LIVE_DEMO_TEST" || !symbol_ok || W3JsonField(json,"passed")!="true") return false;
   string keys[]={"restart_A","restart_B","restart_C","restart_D","restart_W","whole_target","reconnect","missing_local","missing_broker","volume_mismatch","sl_mismatch","real_guard"};
   for(int i=0;i<ArraySize(keys);i++) if(W3JsonField(json,keys[i])!="true") return false;
   return true;
  }
bool W3DemoWriteJson(const string path,const string body)
  {
   int f=FileOpen(path+".tmp",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(f==INVALID_HANDLE) return false;
   ResetLastError();uint n=FileWriteString(f,body+"\r\n");FileFlush(f);int error=GetLastError();FileClose(f);
   int tries=0;
   return n>0 && error==0 && W3DemoReplaceFile(path+".tmp",path,tries);
  }
class W3DemoHealth
  {
private:
   string m_folder,m_source,m_config,m_kind,m_masked;
   long m_last,m_start,m_enabled;
   bool m_started;
   bool Metadata(W3DemoRuntime &r)
     {
      string body="{\"version\":\""+W3_DEMO_VERSION+"\",\"dataset_kind\":\""+m_kind+"\",\"account_key\":\""+W3AccountKey()+"\",\"account_masked\":\""+m_masked+"\",\"symbol\":\""+W3_SYMBOL+"\"";
      body+=",\"mode\":\""+W3ModeName(r.execution.mode)+"\",\"risk_percent\":"+W3N(r.execution.risk_percent)+",\"max_baskets\":1,\"max_per_day\":"+(string)r.execution.daily_limit;
      body+=",\"max_risk_percent\":"+W3N(W3_DEMO_MAX_RISK_PERCENT)+",\"management\":\"H50_OR_WHOLE_1STEP\",\"first_target_R\":2,\"partial_fraction\":0.5,\"runner_fraction\":0.5";
      body+=",\"min_total_volume\":"+W3N(r.execution.spec.volume_step)+",\"unit_policy\":\"UNITS>=2_EVEN_DOWN_H50;UNITS==1_WHOLE_CLOSE_2R;UNITS==0_SKIP\"";
      body+=",\"source_hash\":\""+m_source+"\",\"config_hash\":\""+m_config+"\",\"forward_start_ms\":"+(string)m_start+",\"enabled_utc_ms\":"+(string)m_enabled+",\"complete\":true}";
      return W3DemoWriteJson(m_folder+"\\demo_metadata.json",body);
     }
public:
   W3DemoHealth(){m_last=0;m_start=0;m_enabled=0;m_started=false;}
   bool Start(W3DemoRuntime &r,const string folder,const string source_hash,const string config_hash,const string qualification)
     {
      m_folder=folder;m_source=source_hash;m_config=config_hash;m_kind=r.execution.journal.dataset_kind;
      if(r.execution.mode==EXEC_DEMO_AUTO && !MQLInfoInteger(MQL_TESTER) &&
         (StringLen(config_hash)!=64 || !W3DemoQualification(W3DemoRead(qualification),W3AccountKey(),source_hash)))
        {Print("[WAVE3_DEMO][QUALIFICATION_REQUIRED] live recovery evidence is missing or differs");return false;}
      string login=(string)AccountInfoInteger(ACCOUNT_LOGIN);m_masked="***"+StringSubstr(login,MathMax(0,StringLen(login)-4));
      m_start=W3DemoNow();
      string path=folder+"\\demo_metadata.json";
      if(FileIsExist(path,FILE_COMMON))
        {
         string old=W3DemoRead(path);
         if(W3JsonField(old,"version")!=W3_DEMO_VERSION || W3JsonField(old,"account_key")!=W3AccountKey() ||
            W3JsonField(old,"source_hash")!=m_source || W3JsonField(old,"config_hash")!=m_config ||
            W3JsonField(old,"mode")!=W3ModeName(r.execution.mode) || W3JsonField(old,"dataset_kind")!=m_kind ||
            W3JsonField(old,"complete")!="true") return false;
         m_start=StringToInteger(W3JsonField(old,"forward_start_ms"));m_enabled=StringToInteger(W3JsonField(old,"enabled_utc_ms"));
        }
      if(!Metadata(r)) return false;m_started=true;return Poll(r,true);
     }
   bool Poll(W3DemoRuntime &r,const bool force=false,const bool alive=true)
     {
      if(!m_started) return false;long now=W3DemoNow();
      long pace=MQLInfoInteger(MQL_TESTER)?(long)GetTickCount64():now;
      if(!force && pace-m_last<5000) return true;
      bool demo=AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO;
      bool permission=(bool)TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) && (bool)MQLInfoInteger(MQL_TRADE_ALLOWED);
      bool enabled=r.execution.mode==EXEC_DEMO_AUTO && demo && permission;
      if(enabled && m_enabled==0 && r.execution.synchronized && !r.execution.state.blocked && r.healthy)
        {
         m_enabled=now;
         if(!Metadata(r)) return false;
         W3DemoAction a;W3NoAction(a);W3Quote q;ZeroMemory(q);W3BrokerQuote(q);
         string detail="version="+W3_DEMO_VERSION+" account="+m_masked+" mode=DEMO symbol="+W3_SYMBOL+" risk_percent="+W3D(r.execution.risk_percent)+" start_UTC="+W3UTC(now)+" source_hash="+m_source+" config_hash="+m_config;
         if(!r.execution.journal.Event("DEMO_AUTO_ENABLED","DEMO_AUTO_ENABLED",r.execution.state,a,q,EMPTY_VALUE,0,0,0,detail)) return false;
        }
      W3DemoState s=r.execution.state;W3DemoPosition p=r.execution.position;W3Quote q;ZeroMemory(q);W3BrokerQuote(q);
      string body="{\"version\":\""+W3_DEMO_VERSION+"\",\"dataset_kind\":\""+m_kind+"\",\"utc_ms\":"+(string)now+",\"alive\":"+(string)(int)alive;
      body+=",\"mode\":\""+W3ModeName(r.execution.mode)+"\",\"account_demo\":"+(string)(int)demo+",\"account_key\":\""+W3AccountKey()+"\",\"demo_auto_enabled\":"+(string)(int)enabled;
      body+=",\"connected\":"+(string)(int)TerminalInfoInteger(TERMINAL_CONNECTED)+",\"market_open\":"+(string)(int)W3TradingSession(now/1000)+",\"quote_ms\":"+(string)q.t;
      body+=",\"runtime_healthy\":"+(string)(int)r.healthy+",\"state_healthy\":"+(string)(int)r.execution.store.healthy+",\"log_healthy\":"+(string)(int)r.execution.journal.healthy;
      body+=",\"synchronized\":"+(string)(int)r.execution.synchronized+",\"last_reconcile_ms\":"+(string)r.execution.last_reconcile_ms+",\"blocked\":"+(string)(int)s.blocked+W3DemoString("blocked_reason",s.blocked_reason);
      body+=",\"active\":"+(string)(int)s.active+",\"position_id\":"+(string)s.position_id+",\"broker_id\":"+(string)p.identifier+",\"broker_exists\":"+(string)(int)p.exists;
      body+=",\"broker_volume\":"+W3N(p.volume)+",\"broker_sl\":"+W3N(p.sl)+",\"state_sl\":"+W3N(s.broker_sl)+",\"runner_volume\":"+W3N(s.runner_volume)+",\"partial_done\":"+(string)(int)s.partial_done;
       body+=",\"hit2_ms\":"+(string)s.hit2_ms+",\"partial_attempts\":"+(string)s.partial_attempts+",\"stop_attempts\":"+(string)s.stop_attempts+",\"desired_sl\":"+W3N(s.desired_sl);
       body+=W3DemoString("management",s.active?(s.whole?"WHOLE":"H50"):"")+",\"initial_volume\":"+W3N(s.initial_volume)+",\"target_attempts\":"+(string)s.target_attempts;
       body+=W3DemoString("management_issue",W3DemoManagementIssue(s,r.execution.spec))+W3DemoString("data_status",r.status)+",\"last_processed_ms\":"+(string)r.sim_state.last_raw_ms;
      body+=",\"pending\":"+(string)s.pending+",\"xau_positions\":"+(string)p.xau_positions+",\"xau_orders\":"+(string)p.xau_orders+",\"complete\":true}";
      if(!W3DemoWriteJson(m_folder+"\\demo_health.json",body)) return false;
      m_last=pace;return true;
     }
  };
#endif
