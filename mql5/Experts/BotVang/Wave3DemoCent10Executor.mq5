#property strict
#property version "1.04"
#property description "Wave3 demo execution CENT10: risk up to 10% of balance; a one-step lot closes whole at +2R. Defaults to observation; real/contest accounts cannot dispatch. Never runs together with the H50 Wave3DemoExecutor (shared XAU owner lock)."
#include <BotVang/Wave3DemoCent10/Health.mqh>

input W3ExecutionMode ExecutionMode=EXEC_OBSERVE_ONLY;
input double RiskPercent=10.0;
input int MaxConcurrentBasket=1;
input int MaxNewBasketPerDay=5;
input string InpFolder="Wave3\\demo\\WAVE3-SETUP1-DEMO-5-CENT10";
input string InpSeed="Wave3\\observer\\seed_m1.bin";
input string InpSourceHash="";
input string InpConfigHash="";
input string InpQualification="";
W3DemoRuntime runtime;
W3DemoHealth health;
bool processing=false;

int OnInit()
  {
   if(MaxConcurrentBasket!=1){Print("[WAVE3_DEMO] one basket is frozen; MaxConcurrentBasket must be 1");return INIT_PARAMETERS_INCORRECT;}
   if(!MathIsValidNumber(RiskPercent) || RiskPercent<=0 || RiskPercent>W3_DEMO_MAX_RISK_PERCENT)
     {PrintFormat("[WAVE3_DEMO][RISK_PERCENT_INVALID] RiskPercent=%.4f; allowed >0 and <=%.2f",RiskPercent,W3_DEMO_MAX_RISK_PERCENT);return INIT_PARAMETERS_INCORRECT;}
   if(!runtime.Start(InpFolder,InpSeed,ExecutionMode,RiskPercent,MaxNewBasketPerDay))
     {runtime.Close();Print("[WAVE3_DEMO] START_FAILED ",runtime.status);return INIT_FAILED;}
   if(!health.Start(runtime,InpFolder,InpSourceHash,InpConfigHash,InpQualification))
     {runtime.Close();Print("[WAVE3_DEMO] MONITOR_OR_QUALIFICATION_FAILED");return INIT_FAILED;}
   PrintFormat("[WAVE3_DEMO] START mode=%s demo_account=%d tester=%d",W3ModeName(ExecutionMode),(int)(AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO),(int)MQLInfoInteger(MQL_TESTER));
   EventSetTimer(1);return INIT_SUCCEEDED;
  }
string W3PercentText(const double value){string text=DoubleToString(value,2);StringReplace(text,".",",");return text;}
void Run()
  {
   if(processing) return;processing=true;runtime.Pump();
   if(!health.Poll(runtime)){runtime.healthy=false;runtime.status="HEALTH_WRITE_FAILED";}
   W3DemoState s=runtime.execution.state;
    string issue=W3DemoManagementIssue(s,runtime.execution.spec);
    string warning=issue=="TARGET_RETRY_LIMIT"?"LỖI: Chưa đóng được lệnh 0,01 ở +2R sau 3 lần thử":
                   issue=="PARTIAL_RETRY_LIMIT"?"LỖI: Chưa chốt được 50% sau 3 lần thử":issue=="STOP_RETRY_LIMIT"?"LỖI: Chưa nâng được dừng lỗ sau 3 lần thử":"";
    string refusal=runtime.execution.Refusal();W3ActionKind refused=runtime.execution.RefusalKind();
    if(warning=="" && refusal!="")
       warning=refused==ACT_PARTIAL?"CHỜ: Đã tới +2R, chưa gửi được lệnh chốt 50% ("+refusal+"); bot thử lại mỗi giây":
               refused==ACT_STOP?"CHỜ: Chưa gửi được lệnh nâng dừng lỗ ("+refusal+"); bot thử lại mỗi giây":
               "CHỜ: Lệnh 0,01 đã tới +2R, chưa gửi được lệnh đóng ("+refusal+"); bot thử lại mỗi giây";
    string plan=!s.active?"Lot từ 0,02: chốt 50% ở +2R, giữ 50% theo sóng\nLot 0,01: đóng hết ở +2R; dưới 0,01: bỏ lệnh":
                s.whole?"Lệnh 0,01: đóng hết ở +2R":"Chốt 50% ở +2R; giữ theo sóng 50%";
   Comment("WAVE3 — "+W3ModeName(ExecutionMode)+"\n"+runtime.status+
           "\nTài khoản demo: "+(AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO?"CÓ":"KHÔNG — CẤM GỬI LỆNH")+
            "\nRủi ro yêu cầu: "+W3PercentText(RiskPercent)+"% số dư hiện tại\n"+plan+"\nVị thế demo: "+(s.active?"ĐANG MỞ":"KHÔNG")+
            "\n"+s.blocked_reason+
            "\n"+warning);
   processing=false;
  }
void OnTick(){Run();}
void OnTimer(){Run();}
void OnTradeTransaction(const MqlTradeTransaction &transaction,const MqlTradeRequest &request,const MqlTradeResult &result)
  {
   if(transaction.symbol!=W3_SYMBOL || processing) return;
   W3Quote q;if(W3BrokerQuote(q)) runtime.execution.Reconcile(q);
  }
void OnDeinit(const int reason){EventKillTimer();health.Poll(runtime,true,false);runtime.Close();Comment("");Print("[WAVE3_DEMO] CLOSE reason=",reason);}
