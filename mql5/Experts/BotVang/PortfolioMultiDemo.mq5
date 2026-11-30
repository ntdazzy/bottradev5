#property strict
#ifdef BOTVANG_AUTHOR_PROTECTION
#property version "1.03"
#else
#property version "1.02"
#endif
#property description "Frozen26 researched configurations; demo-only, experimental exits labelled."
#include <BotVang/AuthorPortfolio/Runtime.mqh>
#include <BotVang/AuthorPortfolio/Panel.mqh>
enum DAssetChoice { D_GOLD=0, D_BITCOIN=1 };
input group "1. Giao dịch - chỉ tài khoản demo đã xác nhận"
input DAssetChoice InpAsset=D_GOLD; // Vàng (0) hoặc Bitcoin (1)
input string InpSymbol=""; // Mã giao dịch đúng trên sàn
input double InpLot=.01; // Khối lượng lệnh mới: 0,01 đến 0,05
input bool InpShowPanel=true; // Hiện bảng và menu cài đặt trên biểu đồ
input group "2. Phương pháp - vàng"
input bool InpMethod01=true; // Khoảng trống giá / 5 phút
input bool InpMethod02=true; // Khoảng trống giá / 1 giờ
input bool InpMethod03=true; // Quét giá ba bước / 5 phút
input bool InpMethod04=true; // Quét giá ba bước / 1 giờ
input bool InpMethod05=true; // Vùng giá được lấy lại / 1 phút
input bool InpMethod07=true; // Phá vùng, kiểm tra lại / 1 giờ
input bool InpMethod09=true; // Đảo chiều 1-2-3 / 15 phút
input bool InpMethod10=true; // Đảo chiều RSI / 1 giờ
input bool InpMethod13=true; // Đổi hướng SuperTrend / 5 phút
input bool InpMethod14=true; // Đổi hướng SuperTrend / 1 giờ
input bool InpMethod15=true; // Phản ứng đỉnh đáy / 1 giờ
input bool InpMethod17=true; // Ba nến đảo chiều / 15 phút
input bool InpMethod18=true; // Ba nến đảo chiều / 1 giờ
input bool InpMethod19=true; // Tiếp diễn kênh giá / 5 phút
input bool InpMethod22=true; // Vượt nến phản ứng / 5 phút
input bool InpMethod24=true; // Vùng giá ngày trước / 1 phút
input bool InpMethod25=true; // Vùng giá ngày trước / 5 phút
input bool InpMethod26=true; // Vùng giá ngày trước / 15 phút
input group "3. Phương pháp - Bitcoin"
input bool InpMethod06=true; // Phá vùng, kiểm tra lại / 15 phút
input bool InpMethod08=true; // Đảo chiều 1-2-3 / 5 phút
input bool InpMethod11=true; // Co hẹp rồi bật lại / 15 phút
input bool InpMethod12=true; // Co hẹp rồi bật lại / 1 giờ
input bool InpMethod16=true; // Ba nến đảo chiều / 1 giờ
input bool InpMethod20=true; // Tiếp diễn kênh giá / 1 phút
input bool InpMethod21=true; // Tiếp diễn kênh giá / 5 phút
input bool InpMethod23=true; // Vượt nến phản ứng / 1 giờ
input group "4. Liên kết tài khoản - giữ bản đã xác nhận"
input int InpAccountLast4=0; // Bốn số cuối tài khoản demo
input bool InpEnableDemo=false; // Cho phép dùng demo đã xác nhận
input string InpAccountKey=""; // Mã liên kết, không phải mật khẩu
input double InpStartBalance=200; // Số dư đầu phiên đã được xác nhận
input string InpTesterRun=""; // Tên lượt máy thử, để trống trên demo
#ifdef BOTVANG_AUTHOR_PROTECTION
enum DPartialChoice { D_PARTIAL_OFF=0,D_PARTIAL_30=30,D_PARTIAL_50=50,D_PARTIAL_70=70 };
input group "5. Giữ tiền lời - bản thử thêm quản lý lệnh"
input bool InpBreakeven=true; // Dời dừng lỗ về giá vào khi đủ mức lời
input double InpBreakevenR=1.0; // Mức lời để dời dừng / khoảng dừng ban đầu
input DPartialChoice InpPartialPercent=D_PARTIAL_50; // Phần chốt trước, làm tròn xuống theo sàn
input double InpPartialR=1.0; // Mức lời để chốt trước / khoảng dừng ban đầu
#endif
DRuntime bot;
DPanel panel;
bool ready=false;
uint InputMethods(void)
{
   bool chosen[26]={InpMethod01,InpMethod02,InpMethod03,InpMethod04,InpMethod05,InpMethod06,InpMethod07,InpMethod08,
      InpMethod09,InpMethod10,InpMethod11,InpMethod12,InpMethod13,InpMethod14,InpMethod15,InpMethod16,InpMethod17,
      InpMethod18,InpMethod19,InpMethod20,InpMethod21,InpMethod22,InpMethod23,InpMethod24,InpMethod25,InpMethod26};
   PInitCatalogue(); uint mask=0; for(int i=0;i<26;i++) if(chosen[i]&&PDefinitions[i].mode==(int)InpAsset) mask|=((uint)1<<i); return mask;
}
void Display(void)
{
   if(!ready||!InpShowPanel||(MQLInfoInteger(MQL_TESTER)&&!MQLInfoInteger(MQL_VISUAL_MODE))) return;
   DPanelData data; ZeroMemory(data); data.symbol=InpSymbol; data.mode=(int)InpAsset; data.last4=InpAccountLast4;
   data.lot=bot.Lot(); data.methods=bot.Methods(); data.pending=bot.SettingsPending(); data.status=bot.StatusText();
#ifdef BOTVANG_AUTHOR_PROTECTION
   data.profit_settings=bot.ProfitSettingsText();
#endif
   data.balance=AccountInfoDouble(ACCOUNT_BALANCE); data.equity=AccountInfoDouble(ACCOUNT_EQUITY);
   bot.Totals(data.closed,data.floating,data.wins,data.losses,data.done,data.active,data.waiting); panel.Draw(data);
}
int OnInit(void)
{
   if(!InpEnableDemo) return INIT_PARAMETERS_INCORRECT;
   for(int i=0;i<120&&!TerminalInfoInteger(TERMINAL_CONNECTED);i++) Sleep(500);
   if(!bot.Init((int)InpAsset,InpSymbol,InpAccountLast4,InpEnableDemo,InpAccountKey,InpStartBalance,InpTesterRun,InpLot,InputMethods()
#ifdef BOTVANG_AUTHOR_PROTECTION
      ,InpBreakeven,InpBreakevenR,(int)InpPartialPercent,InpPartialR
#endif
      )) return INIT_FAILED;
   if(!MQLInfoInteger(MQL_TESTER)&&!EventSetTimer(1)) { bot.Close(); return INIT_FAILED; }
   ready=true; Display(); return INIT_SUCCEEDED;
}
void OnTick(void) { bot.Tick(); }
void OnTimer(void) { bot.Tick(); Display(); }
void OnChartEvent(const int id,const long &lparam,const double &dparam,const string &sparam)
{
   if(!ready||!InpShowPanel) return;
   if(id==CHARTEVENT_OBJECT_CLICK)
   { double lot=0; uint mask=0; if(panel.Click(sparam,lot,mask)) panel.Submitted(bot.ChangeSettings(lot,mask)); }
   if(id==CHARTEVENT_CHART_CHANGE) Display();
}
void OnDeinit(const int reason) { EventKillTimer(); panel.Close(); bot.Close(); }
