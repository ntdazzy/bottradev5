#property strict
#include <BotVang/AuthorPortfolio/Control.mqh>
#include <BotVang/AuthorPortfolio/Panel.mqh>
input string InpRun="";
input bool InpCloseTerminal=true;
int passed=0,failed=0,report=INVALID_HANDLE;
void Check(const bool ok,const string name)
{ if(ok) passed++; else failed++; FileWrite(report,name,ok?"PASS":"FAIL"); }
void Write(const string path,const string value)
{ int f=FileOpen(path,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8); if(f!=INVALID_HANDLE) { FileWriteString(f,value); FileFlush(f); FileClose(f); } }
string Read(const string path)
{ int f=FileOpen(path,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8); string s=""; if(f!=INVALID_HANDLE) { while(!FileIsEnding(f)) s+=FileReadString(f)+"\n"; FileClose(f); } return s; }
void OnStart(void)
{
   if(!DSafeName(InpRun)) return;
   string folder="ResearchSignals\\portfolio126\\checks\\"+InpRun;
   report=FileOpen(folder+"\\cases.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(report==INVALID_HANDLE) return; FileWrite(report,"case","status");
   PInitCatalogue(); DConfig c; c.mode=1; c.symbol="BTCUSD"; c.account_key=DHash("CONTROL_TEST_NOT_AN_ACCOUNT"); c.folder=folder+"\\control";
   DControl control;
   Check(control.Open(c,.01,DAllMethods(1)),"initial_open");
   Check(control.Lot()==.01&&control.Mask()==DAllMethods(1)&&control.Revision()==0&&!control.Pending(),"legacy_defaults_unchanged");
   for(int i=1;i<=5;i++) Check(DControlsValid(1,i*.01,DAllMethods(1)),"lot_grid_"+(string)i);
   Check(!DControlsValid(1,.015,DAllMethods(1)),"reject_fractional_lot");
   Check(!DControlsValid(1,.06,DAllMethods(1)),"reject_large_lot");
   Check(!DControlsValid(1,.01,DAllMethods(0)),"reject_wrong_asset");
   Check(DControlsValid(1,.01,0),"allow_no_new_methods");
   Check(control.Request(.03,(uint)1<<5),"request_write");
   bool changed=false; Check(control.Apply(true,changed)&&!changed&&control.Lot()==.01&&control.Pending(),"busy_keeps_original_lot");
   control.Poll(true);
   Check(control.Apply(false,changed)&&changed&&control.Lot()==.03&&!control.Pending(),"flat_applies_request");
   DControl restart; Check(restart.Open(c,.01,DAllMethods(1))&&restart.Lot()==.03&&!restart.Pending(),"restart_preserves_menu_settings");
   string valid=Read(c.folder+"\\settings.csv"); DPreferences parsed;
   Check(control.Parse(valid,parsed),"read_request_format");
   string bad=valid; StringReplace(bad,"BTCUSD","XAUUSD"); Check(!control.Parse(bad,parsed),"reject_wrong_symbol");
   bad=valid; StringReplace(bad,c.account_key,DHash("OTHER_ACCOUNT")); Check(!control.Parse(bad,parsed),"reject_wrong_account");
   bad=valid; StringReplace(bad,"0.03","NaN"); Check(!control.Parse(bad,parsed),"reject_nan");
   bad=valid; StringReplace(bad,"0.03","0.03x"); Check(!control.Parse(bad,parsed),"reject_numeric_suffix");
   Check(!control.Parse(valid+"extra,1\n",parsed),"reject_extra_rows");
   Check(!control.Parse(StringSubstr(valid,0,StringLen(valid)-1),parsed),"reject_partial_request");
   bad=valid; StringReplace(bad,"methods,32","methods,4294967296"); Check(!control.Parse(bad,parsed),"reject_mask_overflow");
   bad=valid; StringReplace(bad,"0.03","0.02"); Write(c.folder+"\\settings.csv",bad); control.Poll(true);
   Check(control.Issue()=="REUSED_REVISION"&&!control.Pending()&&control.Lot()==.03,"reject_reused_revision");
   Check(control.Request(.02,0),"request_disable_all");
   Check(control.Apply(false,changed)&&control.Mask()==0,"apply_disable_all");
   DControl manual; Check(manual.Open(c,.04,DAllMethods(1))&&manual.Pending()&&manual.Lot()==.02,"manual_input_queues_without_reset");
   Check(manual.Apply(false,changed)&&manual.Lot()==.04,"manual_input_applied");
   DControl manual_restart; Check(manual_restart.Open(c,.04,DAllMethods(1))&&!manual_restart.Pending(),"manual_input_restart_stable");
   DPlan plans[]; ArrayResize(plans,1); ZeroMemory(plans[0]);
   for(int status=0;status<=5;status++) { plans[0].status=status; Check(DUnfinished(plans)==(status<=3),"busy_status_"+(string)status); }
   bad=Read(c.folder+"\\settings.applied.csv"); StringReplace(bad,"lot,0.04","lot,0.05"); Write(c.folder+"\\settings.applied.csv",bad);
   DControl corrupt; Check(!corrupt.Open(c,.04,DAllMethods(1)),"corrupt_settings_fail_closed");
   FileDelete(c.folder+"\\settings.applied.csv",FILE_COMMON); Write(c.folder+"\\events.csv","SETTINGS_APPLIED,TEST\n");
   DControl missing; Check(!missing.Open(c,.01,DAllMethods(1)),"missing_settings_after_use_fail_closed");
   // Screenshot data is deliberately synthetic and isolated from all demo journals.
   DPanel panel; DPanelData data; ZeroMemory(data); data.symbol="BTCUSD / KIEM THU"; data.mode=1; data.last4=9999;
   data.lot=.01; data.methods=DAllMethods(1); data.closed=-7.51; data.floating=1.63; data.balance=792.75; data.active=2;
   data.done=12; data.wins=5; data.losses=7; data.status="Mẫu kiểm tra - không giao dịch";
   panel.Draw(data); Sleep(300);
   string image=InpRun+"_panel.png"; Check(ChartScreenShot(0,image,1100,760,ALIGN_LEFT),"panel_screenshot");
   double lot=0; uint mask=0; panel.Click("BV133.settings",lot,mask); panel.Click("BV133.plus",lot,mask);
   panel.Click("BV133.method0",lot,mask);
   Check(panel.Click("BV133.apply",lot,mask)&&lot==.02&&mask==(DAllMethods(1)^((uint)1<<5)),"native_menu_lot_and_method");
   Sleep(300); Check(ChartScreenShot(0,InpRun+"_settings.png",1100,760,ALIGN_LEFT),"settings_screenshot");
   ObjectCreate(0,"CONTROL_TEST_KEEP",OBJ_LABEL,0,0,0);
   panel.Close(); Check(ObjectFind(0,"BV133.bg")<0,"panel_removes_own_objects");
   Check(ObjectFind(0,"CONTROL_TEST_KEEP")>=0,"panel_preserves_other_chart_objects"); ObjectDelete(0,"CONTROL_TEST_KEEP");
   FileClose(report); int result=FileOpen(folder+"\\result.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(result!=INVALID_HANDLE) { FileWrite(result,"passed","failed"); FileWrite(result,passed,failed); FileClose(result); }
   PrintFormat("[CONTROL_CHECK] passed=%d failed=%d",passed,failed); Sleep(500);
   if(InpCloseTerminal) TerminalClose(failed==0?0:1);
}
