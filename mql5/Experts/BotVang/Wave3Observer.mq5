#property strict
#property version "1.02"
#property description "Wave3 Setup 1 — observe only. No order or position operations."
#include <BotVang/Wave3/ForwardHealth.mqh>
input string InpFolder="Wave3\\forward\\WAVE3-SETUP1-FWD-2";
input string InpSeed="Wave3\\observer\\seed_m1.bin";
W3Session observer;
W3ForwardHealth health;
bool busy=false;

int OnInit()
  {
   if(!health.Start(observer,InpFolder,InpSeed)) { observer.Close();return INIT_FAILED; }
   PrintFormat("[WAVE3] INIT observe_only=1 restored=%d quotes=%I64d folder=%s",(int)observer.state.restored,observer.state.processed,InpFolder);
   EventSetTimer(1);W3Panel(observer);return INIT_SUCCEEDED;
  }
void Process()
  {
   if(busy) return;busy=true;
   observer.Pump();health.Poll(observer);W3Panel(observer);busy=false;
  }
void OnTick() { Process(); }
void OnTimer() { Process(); }
void OnDeinit(const int reason)
  {
   EventKillTimer();
   PrintFormat("[WAVE3] CLOSE reason=%d healthy=%d quotes=%I64d status=%s",reason,(int)observer.healthy,observer.state.processed,observer.status);
   health.Stop(observer,reason);observer.Close();W3PanelClear();
  }
