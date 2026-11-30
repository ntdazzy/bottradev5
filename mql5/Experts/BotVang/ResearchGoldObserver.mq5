#property strict
#property version "1.00"
#property description "Signal recording only. No order placement. Not deployed."
#include <BotVang/AuthorObserver/Runtime.mqh>
input string InpSymbol="XAUUSDm";
input string InpSession="";
RRuntime observer;
int OnInit(void) { return observer.Init(InpSymbol,InpSession,true)?INIT_SUCCEEDED:INIT_PARAMETERS_INCORRECT; }
void OnTick(void) { observer.Tick(); }
void OnDeinit(const int reason) { observer.Close(); }
