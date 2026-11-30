#ifndef WAVE3_JOURNAL_MQH
#define WAVE3_JOURNAL_MQH
#include "Types.mqh"
#include "BuildInfo.mqh"

long W3ObservedMillis() { return (long)(MQLInfoInteger(MQL_TESTER)?TimeCurrent():TimeGMT())*1000; }
string W3Cell(string value) { StringReplace(value,";","|");StringReplace(value,"\r"," ");StringReplace(value,"\n"," ");return value; }
string W3UTCBucket(const long ms)
  { int hour=(int)((ms/3600000)%24);return hour<8?"UTC_00_08":hour<16?"UTC_08_16":"UTC_16_24"; }

class W3Journal
  {
private:
   int m_signals,m_baskets,m_events,m_heartbeat,m_warnings;
   string m_ids[];
   string ExtraHeader()
     { return forward?";version;build_id;utc_epoch;utc_text;dataset_kind;data_status":""; }
   string Extra()
     { long now=W3ObservedMillis();return forward?";"+W3_BUILD_VERSION+";"+W3_BUILD_ID+";"+(string)now+";"+W3UTC(now)+";"+dataset_kind+";"+data_status:""; }
   int Column(const string header,const string name)
     { string fields[];StringSplit(header,';',fields);for(int i=0;i<ArraySize(fields);i++) if(fields[i]==name) return i;return -1; }
   int Slot(const string id)
     {
      uint hash=2166136261;
      for(int i=0;i<StringLen(id);i++) hash=(hash^(uint)StringGetCharacter(id,i))*16777619;
      int n=ArraySize(m_ids),at=(int)(hash%(uint)n);
      for(int i=0;i<n;i++) { int k=(at+i)%n; if(m_ids[k]=="" || m_ids[k]==id) return k; }
      return -1;
     }
   bool Append(const int handle,const string key,const string row)
     {
      int slot=Slot(key); if(slot<0){ healthy=false; W3Error("Journal","CAPACITY",key); return false; }
      if(m_ids[slot]==key) return true;
      ResetLastError();
      if(FileWriteString(handle,row+";END\r\n")==0){ healthy=false; W3Error("Journal","WRITE_FAILED",key); return false; }
      FileFlush(handle); m_ids[slot]=key; writes++; return true;
     }
   int Open(const string path,const string header,const string prefix)
     {
      int h=FileOpen(path,FILE_READ|FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,0,CP_UTF8);
      if(h==INVALID_HANDLE){ W3Error("Journal","OPEN_FAILED",path); return h; }
      if(FileSize(h)==0)
        { if(FileWriteString(h,header+";END\r\n")==0){FileClose(h);W3Error("Journal","HEADER_WRITE_FAILED",path);return INVALID_HANDLE;}FileFlush(h); }
      else
        {
         if(FileReadString(h)!=header+";END"){ FileClose(h); W3Error("Journal","SCHEMA_MISMATCH",path); return INVALID_HANDLE; }
         while(!FileIsEnding(h))
           {
            string line=FileReadString(h); if(line=="" && FileIsEnding(h)) break;
            string cells[]; int n=StringSplit(line,';',cells);
            if(n<4 || cells[n-1]!="END"){ FileClose(h); W3Error("Journal","INCOMPLETE_RECORD",path); return INVALID_HANDLE; }
            string key=prefix+cells[2]; int slot=Slot(key);
            if(slot<0 || m_ids[slot]==key){ FileClose(h); W3Error("Journal","DUPLICATE_OR_FULL",path); return INVALID_HANDLE; }
            m_ids[slot]=key;
            if(forward && prefix=="S|")
              {
               raw_signals++;
               if(cells[Column(header,"family_b")]=="1" && cells[Column(header,"rsi_pass")]=="1" && cells[Column(header,"ema_pass")]=="1" && cells[Column(header,"bb_pass")]=="1" && cells[Column(header,"width_pass")]=="1") m4_signals++;
               if(cells[Column(header,"selected")]=="1") selected_signals++;
              }
            if(forward && prefix=="H|") last_heartbeat_ms=StringToInteger(cells[Column(header,"utc_epoch")]);
           }
        }
      FileSeek(h,0,SEEK_END); return h;
     }
   string PivotCells(const W3Pivot &p)
     { return ";"+(p.valid?W3D(p.price):"")+";"+(string)p.formed+";"+(string)p.known; }
public:
   bool healthy,enabled,forward;
   string dataset_kind,run_id,data_status;
   long raw_signals,m4_signals,selected_signals,quote_gap_ms,last_heartbeat_ms;
   W3Quote context_quote;
   long writes;
   W3Journal() { m_signals=INVALID_HANDLE; m_baskets=INVALID_HANDLE; m_events=INVALID_HANDLE;m_heartbeat=INVALID_HANDLE;m_warnings=INVALID_HANDLE; healthy=true; enabled=false; writes=0;forward=false;dataset_kind="";data_status="LIVE";raw_signals=0;m4_signals=0;selected_signals=0;quote_gap_ms=-1;last_heartbeat_ms=0;ZeroMemory(context_quote); }
   void ConfigureForward(const string kind)
     { forward=true;dataset_kind=kind;run_id=(string)W3ObservedMillis()+"-"+(string)GetTickCount64(); }
   void QuoteContext(const W3Quote &q,const long previous_ms,const bool restored)
     { context_quote=q;quote_gap_ms=previous_ms>0?q.t-previous_ms:-1;data_status=restored || (forward && W3ObservedMillis()-q.t>60000)?"RECOVERED":"LIVE"; }
   bool Init(const string folder)
     {
      Close(); healthy=true; writes=0;raw_signals=0;m4_signals=0;selected_signals=0;last_heartbeat_ms=0; ArrayResize(m_ids,262144); ArrayInitializeStrings();
      FolderCreate(folder,FILE_COMMON);
      m_signals=Open(folder+"\\signals.csv","schema;symbol;signal_id;side;known_time;known_utc;entry_ms;entry_utc;entry;sl;risk;canonical;family_a;family_b;waves;opposite_waves;rsi;rsi_dir;ema20;ema50;bb_low;bb_high;bb_width;bb_pos;bb_dir;atr;rsi_pass;ema_pass;bb_pass;width_pass;h1;h1_formed;h1_known;h2;h2_formed;h2_known;l1;l1_formed;l1_known;l2;l2_formed;l2_known;stop_pivot;stop_formed;stop_known;pullback_ratio;b2;pullback_status;breakout_ratio;v2;volume_status;bid;ask;spread;decision_ms;selected;reason"+ExtraHeader(),"S|");
      m_baskets=Open(folder+"\\baskets.csv","schema;symbol;signal_id;side;entry_ms;entry;initial_stop;risk;deadline_ms;hit1_ms;hit2_ms;exit_ms;status;R;remaining;realized;final_stop;mfe;mae;trail_updates;rejected_pre_entry;release_ms"+ExtraHeader(),"B|");
      m_events=Open(folder+"\\events.csv","schema;symbol;event_id;signal_id;event;time_ms;time_utc;price;stop;remaining;realized;R;status;pivot_id;bid;ask"+(forward?";record_kind;forward_event;spread;tick_ms;quote_gap_ms;delay_ms;session;detail":"")+ExtraHeader(),"E|");
      enabled=m_signals!=INVALID_HANDLE && m_baskets!=INVALID_HANDLE && m_events!=INVALID_HANDLE;
      healthy=enabled; return enabled;
     }
   bool InitHealth(const string folder)
     {
      m_heartbeat=Open(folder+"\\heartbeat.csv","schema;symbol;record_id;utc_epoch;utc_text;version;build_id;dataset_kind;alive;last_tick_ms;last_m1_close_ms;last_m5_close_ms;bid;ask;spread;active_basket;raw_signals;m4_signals;selected_baskets;log_write_ok;state_write_ok;connected;market_open;session_status;processed_quotes;terminal_trade_allowed","H|");
      m_warnings=Open(folder+"\\warnings.csv","schema;symbol;record_id;utc_epoch;utc_text;version;build_id;dataset_kind;severity;event;detail;data_status","W|");
      healthy=healthy && m_heartbeat!=INVALID_HANDLE && m_warnings!=INVALID_HANDLE;return healthy;
     }
   void ArrayInitializeStrings() { for(int i=0;i<ArraySize(m_ids);i++) m_ids[i]=""; }
   void Close()
     { if(m_signals!=INVALID_HANDLE) FileClose(m_signals); if(m_baskets!=INVALID_HANDLE) FileClose(m_baskets); if(m_events!=INVALID_HANDLE) FileClose(m_events);
       if(m_heartbeat!=INVALID_HANDLE) FileClose(m_heartbeat);if(m_warnings!=INVALID_HANDLE) FileClose(m_warnings);
       m_signals=INVALID_HANDLE; m_baskets=INVALID_HANDLE; m_events=INVALID_HANDLE;m_heartbeat=INVALID_HANDLE;m_warnings=INVALID_HANDLE; enabled=false; }
   void Audit(const string id,const string type,const long ms,const string detail="",const string signal_id="",const double price=EMPTY_VALUE,const double outcome=EMPTY_VALUE)
     {
      if(!forward || !enabled || !healthy) return;
      string row=WAVE3_VERSION+";"+W3_SYMBOL+";"+id+";"+signal_id+";"+type+";"+(string)ms+";"+W3UTC(ms)+";"+W3D(price)+";;;;"+W3D(outcome)+";AUDIT;;"+W3D(context_quote.bid)+";"+W3D(context_quote.ask);
      row+=";AUDIT;"+type+";"+W3D(context_quote.ask-context_quote.bid)+";"+(string)context_quote.t+";"+(quote_gap_ms>=0?(string)quote_gap_ms:"")+";;"+W3UTCBucket(context_quote.t)+";"+W3Cell(detail)+Extra();
      Append(m_events,"E|"+id,row);
     }
   void Operation(const string type,const string detail="")
     { long now=W3ObservedMillis();Audit("OPS|"+run_id+"|"+type+"|"+(string)now+"|"+(string)writes,type,now,detail); }
   void Warning(const string event,const string detail,const bool uncertain=false,const string severity="WARNING")
     {
      if(!forward || m_warnings==INVALID_HANDLE) return;
      long now=W3ObservedMillis();string id="WARN|"+run_id+"|"+(string)now+"|"+event+"|"+(string)writes;
      string row=WAVE3_VERSION+";"+W3_SYMBOL+";"+id+";"+(string)now+";"+W3UTC(now)+";"+W3_BUILD_VERSION+";"+W3_BUILD_ID+";"+dataset_kind+";"+severity+";"+event+";"+W3Cell(detail)+";"+(uncertain?"DATA_UNCERTAIN":data_status);
      Append(m_warnings,"W|"+id,row);Operation(severity,event+" "+detail);
     }
   void Heartbeat(const long now,const long last_tick,const long m1_close,const long m5_close,const W3Quote &quote,const bool active,const bool state_ok,const bool connected,const int market_open,const string state_status,const long processed,const bool trading_allowed,const bool alive=true)
     {
      if(!forward || m_heartbeat==INVALID_HANDLE) return;
      string id="HEARTBEAT|"+run_id+"|"+(string)now+"|"+(string)writes;
      string row=WAVE3_VERSION+";"+W3_SYMBOL+";"+id+";"+(string)now+";"+W3UTC(now)+";"+W3_BUILD_VERSION+";"+W3_BUILD_ID+";"+dataset_kind+";"+(string)(int)alive+";"+(string)last_tick+";"+(string)m1_close+";"+(string)m5_close;
      row+=";"+W3D(quote.bid)+";"+W3D(quote.ask)+";"+W3D(quote.ask-quote.bid)+";"+(string)(int)active+";"+(string)raw_signals+";"+(string)m4_signals+";"+(string)selected_signals+";"+(string)(int)healthy+";"+(string)(int)state_ok+";"+(string)(int)connected+";"+(string)(int)market_open+";"+W3Cell(state_status)+";"+(string)processed+";"+(string)(int)trading_allowed;
      Append(m_heartbeat,"H|"+id,row);
      last_heartbeat_ms=now;
     }
   void Signal(const W3Signal &s,const W3Quote &q,const long decision_ms,const bool selected,const string reason,const bool canonical)
     {
      if(!enabled || !healthy) return;
      double entry=s.side>0?q.ask:q.bid,risk=s.side*(entry-s.sl);
      string row=WAVE3_VERSION+";"+W3_SYMBOL+";"+s.id+";"+W3Side(s.side)+";"+(string)s.known+";"+W3UTC(s.known*1000)+";"+(string)q.t+";"+W3UTC(q.t)+";"+W3D(entry)+";"+W3D(s.sl)+";"+(s.anchor.valid?W3D(risk):"");
      row+=";"+(string)(int)canonical+";"+(string)(int)s.family_a+";"+(string)(int)s.family_b+";"+(string)s.waves+";"+(string)s.opposite_waves;
      row+=";"+W3D(s.v.rsi)+";"+W3D(s.directional_rsi)+";"+W3D(s.v.ema20)+";"+W3D(s.v.ema50)+";"+W3D(s.v.bb_low)+";"+W3D(s.v.bb_high)+";"+W3D(s.v.bb_width)+";"+W3D(s.v.bb_pos)+";"+W3D(s.directional_bb)+";"+W3D(s.v.atr);
      row+=";"+(string)(int)s.rsi_pass+";"+(string)(int)s.ema_pass+";"+(string)(int)s.bb_pass+";"+(string)(int)s.width_pass;
      row+=PivotCells(s.h1)+PivotCells(s.h2)+PivotCells(s.l1)+PivotCells(s.l2);
      row+=";"+W3PivotId(s.anchor)+";"+(string)s.anchor.formed+";"+(string)s.anchor.known+";"+W3D(s.pullback_ratio)+";"+(string)(int)s.b2+";"+s.pullback_status+";"+W3D(s.breakout_ratio)+";"+(string)(int)s.v2+";"+s.volume_status;
      row+=";"+W3D(q.bid)+";"+W3D(q.ask)+";"+W3D(q.ask-q.bid)+";"+(string)decision_ms+";"+(string)(int)selected+";"+reason;
      long before=writes;Append(m_signals,"S|"+s.id,row+Extra());
      if(forward && writes>before){raw_signals++;if(s.family_b && s.rsi_pass && s.ema_pass && s.bb_pass && s.width_pass) m4_signals++;if(selected) selected_signals++;}
      if(forward)
        {
         W3Pivot pivot=s.side>0?s.l2:s.h2;
         Audit(s.id+"|PIVOT_FORMED","PIVOT_FORMED",s.known*1000,"formation recorded only at confirmation: "+W3PivotId(pivot),s.id);
         Audit(s.id+"|PIVOT_CONFIRMED","PIVOT_CONFIRMED",s.known*1000,W3PivotId(pivot),s.id);
         Audit(s.id+"|SIGNAL_RAW","SIGNAL_RAW",q.t,reason,s.id);
         if(s.family_b) Audit(s.id+"|M4",s.rsi_pass && s.ema_pass && s.bb_pass && s.width_pass?"SIGNAL_M4_PASS":"SIGNAL_M4_FAIL",q.t,reason,s.id);
         string type=selected?"SIGNAL_SELECTED":reason=="ACTIVE_BASKET"?"SIGNAL_REJECT_BASKET_BUSY":!s.family_b || !canonical?"SIGNAL_INVALID":"SIGNAL_REJECTED";
         Audit(s.id+"|DECISION",type,q.t,reason,s.id);
        }
     }
   void Event(const W3Basket &p,const string type,const long ms,const double price,const W3Quote &q,const string pivot="")
     {
      if(!enabled || !healthy) return;
      string id=p.signal_id+"|"+type+(pivot!=""?"|"+pivot:"");
      string row=WAVE3_VERSION+";"+W3_SYMBOL+";"+id+";"+p.signal_id+";"+type+";"+(string)ms+";"+W3UTC(ms)+";"+W3D(price)+";"+W3D(p.stop)+";"+W3D(p.remaining)+";"+W3D(p.realized)+";"+(p.r_valid?W3D(p.r):"")+";"+p.status+";"+pivot+";"+W3D(q.bid)+";"+W3D(q.ask);
      if(forward)
        {
         string name=type=="ENTRY"?"SIM_ENTRY":type=="HIT1"?"HIT_1R":type=="TP2"?"HIT_2R":type=="RUNNER_ACTIVE"?"RUNNER_ACTIVATE":type=="RUNNER_STOP"?"RUNNER_STOP_UPDATE":type;
         if(type=="EXIT") name=StringFind(p.status,"TIMEOUT")==0?"SIM_TIMEOUT":p.hit2_ms>=0?"SIM_RUNNER_EXIT":"SIM_STOP";
         row+=";STRATEGY;"+name+";"+W3D(q.ask-q.bid)+";"+(string)q.t+";"+(quote_gap_ms>=0?(string)quote_gap_ms:"")+";;"+W3UTCBucket(q.t)+";";
        }
      Append(m_events,"E|"+id,row+Extra());
      if(forward && type=="TP2") Audit(p.signal_id+"|SIM_PARTIAL_70","SIM_PARTIAL_70",ms,"70% at 2R; credited=1.4R",p.signal_id,price);
     }
   void Basket(const W3Basket &p)
     {
      if(!enabled || !healthy) return;
      string row=WAVE3_VERSION+";"+W3_SYMBOL+";"+p.signal_id+";"+W3Side(p.side)+";"+(string)p.entry_ms+";"+W3D(p.entry)+";"+W3D(p.initial_stop)+";"+W3D(p.risk)+";"+(string)p.deadline_ms+";"+(string)p.hit1_ms+";"+(string)p.hit2_ms+";"+(string)p.exit_ms+";"+p.status+";"+(p.r_valid?W3D(p.r):"")+";"+W3D(p.remaining)+";"+W3D(p.realized)+";"+W3D(p.stop)+";"+W3D(p.mfe)+";"+W3D(p.mae)+";"+(string)p.trail_updates+";"+(string)p.rejected_pre_entry+";"+(string)p.release_ms;
      Append(m_baskets,"B|"+p.signal_id,row+Extra());
      if(forward) Audit(p.signal_id+"|BASKET_CLOSE","BASKET_CLOSE",p.exit_ms,p.status,p.signal_id,EMPTY_VALUE,p.r);
     }
  };
#endif
