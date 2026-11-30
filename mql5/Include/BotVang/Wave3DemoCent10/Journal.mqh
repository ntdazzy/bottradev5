#ifndef WAVE3_DEMO_CENT10_JOURNAL_MQH
#define WAVE3_DEMO_CENT10_JOURNAL_MQH
#include "Types.mqh"

class W3DemoJournal
  {
private:
   int m_file,m_baskets;
   string m_ids[];
   int Slot(const string id)
     {
      uint h=2166136261;for(int i=0;i<StringLen(id);i++) h=(h^(uint)StringGetCharacter(id,i))*16777619;
      int n=ArraySize(m_ids),start=(int)(h%(uint)n);
      for(int i=0;i<n;i++){int j=(start+i)%n;if(m_ids[j]=="" || m_ids[j]==id) return j;}return -1;
     }
public:
   bool healthy;
   long writes;
   string dataset_kind;
   W3DemoJournal(){m_file=INVALID_HANDLE;m_baskets=INVALID_HANDLE;healthy=true;writes=0;}
   bool Has(const string id) { if(ArraySize(m_ids)==0) return false;int slot=Slot(id);return slot>=0 && m_ids[slot]==id; }
   bool Open(const string folder)
     {
      Close();healthy=true;writes=0;ArrayResize(m_ids,65536);for(int i=0;i<ArraySize(m_ids);i++) m_ids[i]="";
       dataset_kind=MQLInfoInteger(MQL_TESTER) || StringFind(folder,"Wave3\\demo_tests\\")==0?"TEST":StringFind(folder,"Wave3\\demo_live_tests\\")==0?"LIVE_DEMO_TEST":"FORWARD_DEMO";
      m_file=FileOpen(folder+"\\execution.csv",FILE_READ|FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,0,CP_UTF8);
      if(m_file==INVALID_HANDLE){healthy=false;return false;}
      string header="version;dataset_kind;event_id;utc_ms;utc_text;event;signal_id;action;side;requested_price;actual_price;volume;sl;bid;ask;spread;slippage_price;slippage_R;order_id;deal_id;position_id;market_ms;retcode;detail;END";
      if(FileSize(m_file)==0) FileWriteString(m_file,header+"\r\n");
      else
        {
         if(FileReadString(m_file)!=header){healthy=false;return false;}
         while(!FileIsEnding(m_file))
           {
            string row=FileReadString(m_file);if(row=="" && FileIsEnding(m_file)) break;
            string fields[];int n=StringSplit(row,';',fields);
            if(n!=25 || fields[24]!="END"){healthy=false;return false;}
            int slot=Slot(fields[2]);if(slot<0 || m_ids[slot]!=""){healthy=false;return false;}m_ids[slot]=fields[2];
           }
        }
      FileSeek(m_file,0,SEEK_END);FileFlush(m_file);
      m_baskets=FileOpen(folder+"\\actual_baskets.csv",FILE_READ|FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,0,CP_UTF8);
      if(m_baskets==INVALID_HANDLE){healthy=false;return false;}
       string basket_header="version;dataset_kind;signal_id;side;position_id;entry_order;fill_ms;fill_complete_ms;deadline_ms;entry;initial_sl;initial_volume;risk_price;risk_money;hit1_ms;hit2_ms;runner_ms;exit_ms;exit_price;price_R;net_money;net_R;status;execution_issue;management;END";
      if(FileSize(m_baskets)==0) FileWriteString(m_baskets,basket_header+"\r\n");
      else
        {
         if(FileReadString(m_baskets)!=basket_header){healthy=false;return false;}
         while(!FileIsEnding(m_baskets))
           {
            string row=FileReadString(m_baskets);if(row=="" && FileIsEnding(m_baskets)) break;
             string fields[];if(StringSplit(row,';',fields)!=26 || fields[25]!="END"){healthy=false;return false;}
            string id="B|"+fields[2];int slot=Slot(id);if(slot<0 || m_ids[slot]!=""){healthy=false;return false;}m_ids[slot]=id;
           }
        }
      FileSeek(m_baskets,0,SEEK_END);FileFlush(m_baskets);return true;
     }
   bool Event(const string id,const string event,const W3DemoState &s,const W3DemoAction &a,const W3Quote &quote,const double actual=EMPTY_VALUE,const ulong order=0,const ulong deal=0,const uint retcode=0,const string detail="")
     {
      if(!healthy || m_file==INVALID_HANDLE) return false;
      int slot=Slot(id);if(slot<0){healthy=false;return false;}if(m_ids[slot]==id) return true;
       long now=W3DemoNow();double slip=actual==EMPTY_VALUE || a.price==EMPTY_VALUE?EMPTY_VALUE:(a.kind==ACT_ENTRY?1:-1)*s.side*(actual-a.price);
      string text=detail;StringReplace(text,";","|");StringReplace(text,"\r"," ");StringReplace(text,"\n"," ");
      string row=W3_DEMO_VERSION+";"+dataset_kind+";"+id+";"+(string)now+";"+W3UTC(now)+";"+event+";"+s.signal_id+";"+W3ActionName(a.kind)+";"+(s.side==0?"":W3Side(s.side));
      row+=";"+W3D(a.price)+";"+W3D(actual)+";"+W3D(a.volume)+";"+W3D(a.sl)+";"+W3D(quote.bid)+";"+W3D(quote.ask)+";"+W3D(quote.ask-quote.bid)+";"+W3D(slip)+";"+(s.risk_price>0 && slip!=EMPTY_VALUE?W3D(slip/s.risk_price):"");
      row+=";"+(string)order+";"+(string)deal+";"+(string)s.position_id+";"+(string)quote.t+";"+(string)retcode+";"+text+";END\r\n";
      ResetLastError();uint written=FileWriteString(m_file,row);FileFlush(m_file);
      if(written==0 || GetLastError()!=0){healthy=false;Print("[WAVE3_DEMO][JOURNAL_WRITE_FAILED]");return false;}
      m_ids[slot]=id;writes++;return true;
     }
   bool Basket(const W3DemoState &s,const W3DemoPosition &p)
     {
      if(!healthy || m_baskets==INVALID_HANDLE) return false;
      string id="B|"+s.signal_id;int slot=Slot(id);if(slot<0){healthy=false;return false;}if(m_ids[slot]==id) return true;
      double price_r=s.risk_price>0 && s.initial_volume>0?s.side*(p.exit_price_weighted-p.exit_volume*s.entry)/(s.initial_volume*s.risk_price):EMPTY_VALUE;
      string row=W3_DEMO_VERSION+";"+dataset_kind+";"+s.signal_id+";"+W3Side(s.side)+";"+(string)s.position_id+";"+(string)s.entry_order+";"+(string)s.fill_ms+";"+(string)s.fill_complete_ms+";"+(string)s.deadline_ms;
      row+=";"+W3D(s.entry)+";"+W3D(s.initial_sl)+";"+W3D(s.initial_volume)+";"+W3D(s.risk_price)+";"+W3D(s.risk_money)+";"+(string)s.hit1_ms+";"+(string)s.hit2_ms+";"+(string)s.runner_ms;
       row+=";"+(string)p.last_exit_ms+";"+W3D(p.last_exit_price)+";"+W3D(price_r)+";"+W3D(p.net_money)+";"+(s.risk_money>0?W3D(p.net_money/s.risk_money):"")+";"+s.status+";"+s.execution_issue+";"+(s.whole?"WHOLE":"H50")+";END\r\n";
      ResetLastError();uint written=FileWriteString(m_baskets,row);FileFlush(m_baskets);
      healthy=written>0 && GetLastError()==0;if(healthy){m_ids[slot]=id;writes++;}return healthy;
     }
    #ifdef W3_DEMO_TEST
    void TestBreakBasketWrite(){if(m_baskets!=INVALID_HANDLE) FileClose(m_baskets);m_baskets=INVALID_HANDLE;}
    #endif
    void Close(){if(m_file!=INVALID_HANDLE) FileClose(m_file);if(m_baskets!=INVALID_HANDLE) FileClose(m_baskets);m_file=INVALID_HANDLE;m_baskets=INVALID_HANDLE;}
  };
#endif
