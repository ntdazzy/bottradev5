#property script_show_inputs
#include <BotVang/Wave3DemoCent10/Broker.mqh>
input string InpOutput="Wave3\\demo_live_tests\\preflight53\\probe.json";
input string InpSymbol="XAUUSDm";
input string InpSourceHash="";
input bool InpCloseTerminal=false;
void OnStart()
  {
   if(!W3DemoSelectTestSymbol(InpSymbol) || !SymbolSelect(InpSymbol,true)){Print("[WAVE3_PROBE] unsupported or missing symbol");return;}
   ulong until=GetTickCount64()+20000;
   while(!TerminalInfoInteger(TERMINAL_CONNECTED) && GetTickCount64()<until && !IsStopped()) Sleep(250);
   W3DemoState state;W3DemoReset(state);W3DemoPosition p;ZeroMemory(p);W3DemoSpec spec;ZeroMemory(spec);W3Quote q;ZeroMemory(q);
   bool valid_spec=W3BrokerSpec(spec),quote=W3BrokerQuote(q),snapshot=TerminalInfoInteger(TERMINAL_CONNECTED) && valid_spec && W3BrokerSnapshot(state,p,spec);
   string login=(string)AccountInfoInteger(ACCOUNT_LOGIN);login="***"+StringSubstr(login,MathMax(0,StringLen(login)-4));
   long now=W3DemoNow(),account_mode=AccountInfoInteger(ACCOUNT_TRADE_MODE);
   string body="{\"schema\":\"WAVE3-DEMO-PREFLIGHT-1\",\"utc_ms\":"+(string)now+",\"tester\":"+(string)(int)MQLInfoInteger(MQL_TESTER);
   body+=W3DemoString("version",W3_DEMO_VERSION)+W3DemoString("source_hash",InpSourceHash);
   body+=",\"account_demo\":"+(string)(int)(account_mode==ACCOUNT_TRADE_MODE_DEMO)+",\"account_mode\":"+(string)account_mode;
   body+=",\"account_masked\":\""+login+"\",\"account_key\":\""+W3AccountKey()+"\",\"symbol\":\""+W3_DEMO_SYMBOL+"\"";
   int expert_count=0;string experts="";
   for(long chart=ChartFirst();chart>=0;chart=ChartNext(chart))
     {string name=ChartGetString(chart,CHART_EXPERT_NAME);if(StringLen(name)>0){expert_count++;experts+=name+"|";}}
   body+=",\"other_experts\":"+(string)expert_count+",\"all_positions\":"+(string)PositionsTotal();
   body+=W3DemoString("expert_names",experts);
   body+=",\"connected\":"+(string)(int)TerminalInfoInteger(TERMINAL_CONNECTED)+",\"terminal_trade_allowed\":"+(string)(int)TerminalInfoInteger(TERMINAL_TRADE_ALLOWED);
   body+=",\"market_open\":"+(string)(int)W3TradingSession(now/1000)+",\"quote_valid\":"+(string)(int)quote+",\"quote_ms\":"+(string)q.t;
   body+=",\"tick_size\":"+W3N(spec.tick_size)+",\"min_volume\":"+W3N(spec.min_volume)+",\"volume_step\":"+W3N(spec.volume_step);
   body+=",\"snapshot_ok\":"+(string)(int)snapshot+",\"xau_positions\":"+(string)p.xau_positions+",\"xau_orders\":"+(string)p.xau_orders+",\"complete\":true}";
   StringReplace(body,",\"complete\":true}",",\"owned_positions\":"+(string)p.owned_positions+",\"position_id\":"+(string)p.identifier+",\"broker_sl\":"+W3N(p.sl)+",\"complete\":true}");
   int f=FileOpen(InpOutput,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   bool ok=f!=INVALID_HANDLE;
   if(ok){FileWriteString(f,body);FileFlush(f);FileClose(f);}
   Print("[WAVE3_DEMO_PROBE] ",body);
   if(InpCloseTerminal) TerminalClose(ok?0:1);
  }
