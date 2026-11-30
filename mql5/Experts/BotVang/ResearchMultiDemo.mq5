#property strict
#property version "1.00"
#property description "Three researched providers, unchanged signals, demo accounts only."
#include <BotVang/AuthorDemo/Runtime.mqh>
input int InpAsset=0;
input string InpSymbol="";
input int InpAccountLast4=0;
input bool InpEnableDemo=false;
input string InpAccountKey="";
input double InpStartBalance=200;
input string InpTesterRun="";
DRuntime bot;
int OnInit(void)
{
   if(!InpEnableDemo) return INIT_PARAMETERS_INCORRECT;
   for(int i=0;i<120&&!TerminalInfoInteger(TERMINAL_CONNECTED);i++) Sleep(500);
   if(!bot.Init(InpAsset,InpSymbol,InpAccountLast4,InpEnableDemo,InpAccountKey,InpStartBalance,InpTesterRun)) return INIT_FAILED;
   // The tester drives the same price loop on each simulated tick; no weekend timer is needed.
   if(!MQLInfoInteger(MQL_TESTER)&&!EventSetTimer(1)) { bot.Close(); return INIT_FAILED; } return INIT_SUCCEEDED;
}
void OnTick(void) { bot.Tick(); }
void OnTimer(void) { bot.Tick(); }
void OnDeinit(const int reason) { EventKillTimer(); bot.Close(); }
