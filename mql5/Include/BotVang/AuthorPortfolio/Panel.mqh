#ifndef BOTVANG_AUTHOR_PORTFOLIO_PANEL
#define BOTVANG_AUTHOR_PORTFOLIO_PANEL
#include <BotVang/AuthorPortfolio/Control.mqh>

string DMethodTitle(const int source)
{
   string names[13]={"Khoảng trống giá","Quét giá ba bước","Vùng giá được lấy lại","Phá vùng, kiểm tra lại",
      "Đảo chiều 1-2-3","Đảo chiều RSI","Co hẹp rồi bật lại","Đổi hướng SuperTrend","Phản ứng đỉnh đáy",
      "Ba nến đảo chiều","Tiếp diễn kênh giá","Vượt nến phản ứng","Vùng giá ngày trước"};
   return source>=1&&source<=13?names[source-1]:"Hệ thống";
}
string DMethodHint(const int index)
{
   PDefinition d=PDefinitions[index];
   string stop=d.stop_mode==2?"Thoát theo cảnh báo gốc, không có giá dừng cố định":
      d.stop_mode==0?"Giữ giá dừng lỗ gốc":"Dừng cách giá khớp "+DoubleToString(d.stop_ratio,1)+" lần biên độ";
   string target=d.target_mode==2?"Giữ đích giá gốc":d.target_mode==1?
      "Chốt bằng "+DoubleToString(d.target_ratio,1)+" lần khoảng dừng":"Chốt cách giá khớp "+DoubleToString(d.target_ratio,1)+" lần biên độ";
   return stop+"\n"+target;
}
struct DPanelData
{
   string symbol,status;
   int mode,last4,active,waiting,wins,losses,done;
   double lot,closed,floating,balance,equity;
   uint methods;
   bool pending;
#ifdef BOTVANG_AUTHOR_PROTECTION
   string profit_settings;
#endif
};
class DPanel
{
private:
   string m_prefix,m_notice;
   bool m_edit,m_compact,m_error;
   int m_page,m_width,m_rows;
   double m_lot;
   uint m_mask;
   color m_bg,m_text,m_muted,m_line,m_accent,m_red;
   DPanelData m_data;
   int FontSize(const int size)
   { return (int)MathMax(5,MathRound(size*96.0/MathMax(96,TerminalInfoInteger(TERMINAL_SCREEN_DPI)))); }
   bool Object(const string name,const ENUM_OBJECT type,const int x,const int y)
   {
      string id=m_prefix+name;
      if(ObjectFind(0,id)<0&&!ObjectCreate(0,id,type,0,0,0))
      { if(!m_error) PrintFormat("[AUTHOR_DEMO] module=Panel event=CREATE_FAILED type=chart_object code=%d",GetLastError()); m_error=true; return false; }
      ObjectSetInteger(0,id,OBJPROP_CORNER,CORNER_LEFT_UPPER);
      ObjectSetInteger(0,id,OBJPROP_XDISTANCE,12+x); ObjectSetInteger(0,id,OBJPROP_YDISTANCE,28+y);
      ObjectSetInteger(0,id,OBJPROP_SELECTABLE,false); ObjectSetInteger(0,id,OBJPROP_HIDDEN,true);
      ObjectSetInteger(0,id,OBJPROP_BACK,false); ObjectSetInteger(0,id,OBJPROP_ZORDER,type==OBJ_BUTTON?2:1);
      return true;
   }
   void Label(const string name,const string text,const int x,const int y,const int size,const color shade)
   {
      if(!Object(name,OBJ_LABEL,x,y)) return;
      string id=m_prefix+name; ObjectSetString(0,id,OBJPROP_FONT,"Segoe UI"); ObjectSetInteger(0,id,OBJPROP_FONTSIZE,FontSize(size));
      ObjectSetInteger(0,id,OBJPROP_COLOR,shade); ObjectSetString(0,id,OBJPROP_TEXT,text); ObjectSetString(0,id,OBJPROP_TOOLTIP,text);
   }
   void Box(const string name,const int x,const int y,const int w,const int h,const color fill)
   {
      if(!Object(name,OBJ_RECTANGLE_LABEL,x,y)) return;
      string id=m_prefix+name; ObjectSetInteger(0,id,OBJPROP_XSIZE,w); ObjectSetInteger(0,id,OBJPROP_YSIZE,h);
      ObjectSetInteger(0,id,OBJPROP_BGCOLOR,fill); ObjectSetInteger(0,id,OBJPROP_BORDER_TYPE,BORDER_FLAT);
      ObjectSetInteger(0,id,OBJPROP_COLOR,m_line);
   }
   void Button(const string name,const string text,const int x,const int y,const int w,const string tip,const bool active=false)
   {
      if(!Object(name,OBJ_BUTTON,x,y)) return;
      string id=m_prefix+name; ObjectSetInteger(0,id,OBJPROP_XSIZE,w); ObjectSetInteger(0,id,OBJPROP_YSIZE,28);
      ObjectSetInteger(0,id,OBJPROP_BGCOLOR,active?m_accent:C'243,245,247'); ObjectSetInteger(0,id,OBJPROP_COLOR,active?clrWhite:m_text);
      ObjectSetInteger(0,id,OBJPROP_BORDER_COLOR,m_line); ObjectSetInteger(0,id,OBJPROP_FONTSIZE,FontSize(9));
      ObjectSetString(0,id,OBJPROP_FONT,"Segoe UI"); ObjectSetString(0,id,OBJPROP_TEXT,text);
      ObjectSetString(0,id,OBJPROP_TOOLTIP,tip); ObjectSetInteger(0,id,OBJPROP_STATE,false);
   }
   string Money(const double value) { return (value>0?"+":"")+DoubleToString(value,2)+" USD"; }
   int Count(const uint mask) { int n=0; for(int i=1;i<=26;i++) if(DSelected(mask,i)) n++; return n; }
   void Layout(void) { ObjectsDeleteAll(0,m_prefix); }
public:
   DPanel(void)
   {
      m_prefix="BV133."; m_edit=m_compact=m_error=false; m_page=0; m_width=354; m_rows=4; m_notice="";
      m_bg=C'255,255,255'; m_text=C'28,34,42'; m_muted=C'100,109,120'; m_line=C'218,223,229';
      m_accent=C'19,125,107'; m_red=C'184,58,64';
   }
   void Draw(const DPanelData &data)
   {
      m_data=data;
      if(m_notice=="Đã gửi cài đặt - chờ bot xác nhận"&&!data.pending) m_notice="";
      int width=(int)MathMin(354,MathMax(290,ChartGetInteger(0,CHART_WIDTH_IN_PIXELS)-24));
      if(width!=m_width) { m_width=width; Layout(); }
      int rows=(int)MathMax(1,MathMin(4,(ChartGetInteger(0,CHART_HEIGHT_IN_PIXELS)-296)/33));
      if(rows!=m_rows) { m_rows=rows; m_page=0; Layout(); }
      int w=m_width;
      int extra=0;
#ifdef BOTVANG_AUTHOR_PROTECTION
      if(!m_edit) extra=32;
#endif
      Box("bg",0,0,w,m_compact?78:m_edit?268+m_rows*33:324+extra,m_bg);
      Box("accent",0,0,4,m_compact?78:m_edit?268+m_rows*33:324+extra,m_accent);
      Label("title",data.mode==0?"BOTTRADE  /  VÀNG":"BOTTRADE  /  BTC",16,12,12,m_text);
      Button("collapse",m_compact?"+":"-",w-40,8,28,m_compact?"Mở bảng":"Thu gọn bảng");
      Label("account","DEMO  ..."+(string)data.last4+"  |  "+data.symbol,16,40,9,m_muted);
      if(m_compact) { ChartRedraw(); return; }
      Label("status",data.status,16,69,9,data.pending?C'153,105,20':m_accent);
      Box("line1",16,98,w-32,1,m_line);
      if(!m_edit)
      {
      Label("closedlabel","ĐÃ CHỐT  /  TOÀN PHIÊN",16,111,9,m_muted);
      Label("closed",Money(data.closed),16,134,20,data.closed<0?m_red:m_accent);
      Label("floating","Còn mở*: "+Money(data.floating),16,171,10,data.floating<0?m_red:m_accent);
      Label("accountmoney","Số dư: "+DoubleToString(data.balance,2)+" USD",16,197,9,m_muted);
      Label("counts",StringFormat("%d đang mở  |  %d chờ  |  %d đã đóng",data.active,data.waiting,data.done),16,220,9,m_text);
      Label("wins","Thắng: "+(data.done>0?DoubleToString(100.0*data.wins/data.done,1)+"%":"chưa có lệnh đóng")+
         "  |  Lot "+DoubleToString(data.lot,2),16,242,9,m_text);
#ifdef BOTVANG_AUTHOR_PROTECTION
         Label("profitsettings",data.profit_settings,16,272,9,m_text);
         ObjectSetString(0,m_prefix+"profitsettings",OBJPROP_TOOLTIP,"1R là khoảng cách từ giá khớp đến dừng lỗ ban đầu. Đổi mục Giữ tiền lời trong thuộc tính EA. Phần chốt làm tròn xuống theo bước lot của sàn.");
#endif
         Button("settings","Cài đặt",16,276+extra,104,"Đổi khối lượng và chọn phương pháp");
         Label("enabled",(string)Count(data.methods)+" phương pháp đang bật",132,284+extra,9,m_muted);
      }
      else
      {
         Label("editlabel","CÀI ĐẶT LỆNH MỚI",16,110,10,m_text);
         Button("cancel","×",w-44,106,28,"Hủy thay đổi chưa áp dụng");
         Label("lotlabel","Khối lượng",16,148,10,m_text);
         Button("minus","-",w-148,138,28,"Giảm 0,01 lot");
         Label("lotvalue",DoubleToString(m_lot,2),w-109,146,11,m_text);
         Button("plus","+",w-52,138,28,"Tăng 0,01 lot");
         int indices[],n=0;
         for(int i=0;i<26;i++) if(PDefinitions[i].mode==data.mode) { ArrayResize(indices,++n); indices[n-1]=i; }
         for(int slot=0;slot<m_rows;slot++)
         {
            int offset=m_page*m_rows+slot;
            if(offset>=n) { ObjectDelete(0,m_prefix+"method"+(string)slot); continue; }
            int index=indices[offset]; PDefinition d=PDefinitions[index];
            Button("method"+(string)slot,(DSelected(m_mask,index+1)?"[x] ":"[ ] ")+DMethodTitle(d.source)+" / "+(string)d.minutes+"p",
               16,178+slot*33,w-32,DMethodHint(index));
         }
         int page_y=186+m_rows*33;
         Button("prev","‹",16,page_y,28,"Trang trước");
         Label("page",(string)(m_page+1)+" / "+(string)((n+m_rows-1)/m_rows)+"  |  "+(string)Count(m_mask)+" đã chọn",54,page_y+7,9,m_muted);
         Button("next","›",w-44,page_y,28,"Trang tiếp theo");
         Button("apply","Áp dụng",16,page_y+38,108,"Chờ lệnh cũ kết thúc; giữ nguyên dừng và chốt",true);
         Label("keep","Giữ nguyên dừng / chốt",136,page_y+46,9,m_muted);
      }
      if(!m_edit)
      {
         ObjectSetString(0,m_prefix+"floating",OBJPROP_TOOLTIP,"Lời/lỗ vị thế của bot, gồm phí qua đêm; chưa trừ phí đóng lệnh tương lai.");
         ObjectSetString(0,m_prefix+"accountmoney",OBJPROP_TOOLTIP,"Tổng tài sản tài khoản: "+DoubleToString(data.equity,2)+" USD");
         ObjectSetString(0,m_prefix+"wins",OBJPROP_TOOLTIP,StringFormat("%d thắng / %d thua / %d hòa. Chỉ tính lệnh đã đóng.",data.wins,data.losses,data.done-data.wins-data.losses));
      }
      ObjectSetString(0,m_prefix+"status",OBJPROP_TOOLTIP,m_notice==""?data.status:m_notice);
      if(m_notice!="") Label("status",m_notice,16,69,9,m_accent);
      ChartRedraw();
   }
   bool Click(const string name,double &lot,uint &mask)
   {
      if(StringFind(name,m_prefix)!=0) return false;
      string key=StringSubstr(name,StringLen(m_prefix));
      if(key=="collapse") { m_compact=!m_compact; Layout(); }
      else if(key=="settings") { m_edit=true; m_lot=m_data.lot; m_mask=m_data.methods; m_page=0; m_notice=""; Layout(); }
      else if(key=="cancel") { m_edit=false; Layout(); }
      else if(m_edit&&key=="minus") m_lot=MathMax(.01,NormalizeDouble(m_lot-.01,2));
      else if(m_edit&&key=="plus") m_lot=MathMin(.05,NormalizeDouble(m_lot+.01,2));
      else if(m_edit&&key=="prev") m_page=MathMax(0,m_page-1);
      else if(m_edit&&key=="next") m_page=MathMin(((m_data.mode==0?18:8)+m_rows-1)/m_rows-1,m_page+1);
      else if(m_edit&&StringFind(key,"method")==0)
      {
         int wanted=m_page*m_rows+(int)StringToInteger(StringSubstr(key,6)),n=0;
         for(int i=0;i<26;i++) if(PDefinitions[i].mode==m_data.mode) { if(n++==wanted) { m_mask^=((uint)1<<i); break; } }
      }
      else if(m_edit&&key=="apply") { lot=m_lot; mask=m_mask; return true; }
      Draw(m_data); return false;
   }
   void Submitted(const bool ok)
   { m_notice=ok?"Đã gửi cài đặt - chờ bot xác nhận":"Chưa gửi được - xem nhật ký"; if(ok) m_edit=false; Layout(); Draw(m_data); }
   void Close(void) { ObjectsDeleteAll(0,m_prefix); ChartRedraw(); }
};
#endif
