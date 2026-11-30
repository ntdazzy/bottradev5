#ifndef WAVE3_PANEL_MQH
#define WAVE3_PANEL_MQH
#include "Session.mqh"
void W3PanelClear() { ObjectsDeleteAll(0,"Wave3ObserverPanel_");Comment(""); }
void W3Panel(W3Session &session)
  {
   if(MQLInfoInteger(MQL_TESTER) && !MQLInfoInteger(MQL_VISUAL_MODE)) return;
   W3Basket p=session.engine.manager.p;W3Signal s=session.engine.last_signal;
   string state=!session.healthy?"DỪNG: THIẾU / LỖI DỮ LIỆU":session.status=="OBSERVING"?"ĐANG QUAN SÁT":"CHỜ DỮ LIỆU / BÁO GIÁ MỚI";
   string text="WAVE3 XAUUSDm — CHỈ QUAN SÁT\nKhông gửi lệnh thật hoặc demo\n\n"+state+"\n";
   if(session.journal.forward) text+="Bản: "+W3_BUILD_VERSION+"\n";
   if(s.id!="")
     {
      text+="Lần kiểm: "+W3T(s.known)+" UTC\nĐiều kiện cho lệnh mới:\n";
      text+="Cấu trúc: "+(s.family_b?(s.side>0?"đáy cao hơn + đỉnh cao hơn":"đỉnh thấp hơn + đáy thấp hơn"):"chưa đủ")+"\n";
      text+="RSI: "+(s.rsi_pass?"ĐẠT":"CHƯA ĐẠT")+" | EMA: "+(s.ema_pass?"ĐẠT":"CHƯA ĐẠT")+"\n";
      text+="Bollinger: "+(s.bb_pass?"ĐẠT":"CHƯA ĐẠT")+" | Độ mở: "+(s.width_pass?"ĐẠT":"CHƯA ĐẠT")+"\n";
     }
   if(p.active)
     { text+="\nLệnh mô phỏng: "+(p.side>0?"MUA":"BÁN")+"\nGiá vào: "+DoubleToString(p.entry,3)+"\nDừng: "+DoubleToString(p.stop,3)+"\n";
       text+="Phần giữ theo sóng: "+(p.hit2_ms>=0?"ĐANG GIỮ 30%":"CHƯA KÍCH HOẠT")+"\n"; }
   else text+="\nChưa có lệnh mô phỏng đang mở.\n";
   text+="\nB2 / V2 chỉ ghi nhận, không loại tín hiệu.";
   if(!session.healthy) text+=session.journal.forward?"\nCần kiểm warnings.csv trong thư mục forward":"\nCần kiểm nhật ký: Wave3/observer_errors.csv";
   static string last_text="";
   if(text==last_text) return;
   string lines[];int count=StringSplit(text,'\n',lines);
   string background="Wave3ObserverPanel_background";bool ok=true;
   if(ObjectFind(0,background)<0) ok=ObjectCreate(0,background,OBJ_RECTANGLE_LABEL,0,0,0);
   if(!ok){W3Error("Panel","CREATE_FAILED",background);return;}
   ObjectSetInteger(0,background,OBJPROP_XDISTANCE,8);ObjectSetInteger(0,background,OBJPROP_YDISTANCE,25);
   ObjectSetInteger(0,background,OBJPROP_XSIZE,460);ObjectSetInteger(0,background,OBJPROP_YSIZE,18+count*24);
   ObjectSetInteger(0,background,OBJPROP_BGCOLOR,C'18,24,32');ObjectSetInteger(0,background,OBJPROP_COLOR,C'76,87,99');
   ObjectSetInteger(0,background,OBJPROP_BORDER_TYPE,BORDER_FLAT);ObjectSetInteger(0,background,OBJPROP_BACK,false);
   ObjectSetInteger(0,background,OBJPROP_SELECTABLE,false);ObjectSetInteger(0,background,OBJPROP_HIDDEN,true);
   for(int i=0;i<24;i++)
     {
      string name="Wave3ObserverPanel_line"+(string)i;
      if(i>=count || lines[i]==""){if(ObjectFind(0,name)>=0) ObjectDelete(0,name);continue;}
      if(ObjectFind(0,name)<0 && !ObjectCreate(0,name,OBJ_LABEL,0,0,0)){ok=false;continue;}
      ObjectSetInteger(0,name,OBJPROP_XDISTANCE,20);ObjectSetInteger(0,name,OBJPROP_YDISTANCE,33+i*24);
      ObjectSetInteger(0,name,OBJPROP_ANCHOR,ANCHOR_LEFT_UPPER);ObjectSetInteger(0,name,OBJPROP_BACK,false);
      ObjectSetInteger(0,name,OBJPROP_COLOR,i==0?C'127,224,183':clrWhite);
      ObjectSetInteger(0,name,OBJPROP_FONTSIZE,i==0?9:8);ObjectSetString(0,name,OBJPROP_FONT,"Segoe UI");
      ObjectSetInteger(0,name,OBJPROP_SELECTABLE,false);ObjectSetInteger(0,name,OBJPROP_HIDDEN,true);
      ObjectSetString(0,name,OBJPROP_TEXT,lines[i]);
     }
   if(!ok) W3Error("Panel","CREATE_FAILED","text labels");
   else last_text=text;
   Comment("");ChartRedraw();
  }
#endif
