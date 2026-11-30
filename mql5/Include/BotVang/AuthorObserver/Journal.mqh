#ifndef BOTVANG_AUTHOR_OBSERVER_JOURNAL
#define BOTVANG_AUTHOR_OBSERVER_JOURNAL
#include <BotVang/AuthorObserver/Contract.mqh>

class RJournal
{
private:
   int m_file;
public:
   RJournal(void) { m_file=INVALID_HANDLE; }
   bool Open(const string session,const string symbol)
   {
      if(session==""||StringFind(session,"..")>=0||StringFind(session,"\\")>=0||StringFind(session,"/")>=0||StringFind(session,":")>=0)
      { Print("[AUTHOR_OBSERVER] module=Journal event=OPEN_FAILED type=invalid_session"); return false; }
      string file="ResearchSignals\\observer\\"+session+"_"+symbol+".csv";
      if(FileIsExist(file,FILE_COMMON)) { Print("[AUTHOR_OBSERVER] module=Journal event=OPEN_FAILED type=output_exists"); return false; }
      ResetLastError(); m_file=FileOpen(file,FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
      if(m_file==INVALID_HANDLE) { PrintFormat("[AUTHOR_OBSERVER] module=Journal event=OPEN_FAILED type=file_api code=%d",GetLastError()); return false; }
      FileWrite(m_file,"authority","event","symbol","provider","source_seq","known_ms","observed_ms","side","source_entry","observed_entry","stop","target","atr14","bid","ask","stop_trial","target_trial","detail");
      FileFlush(m_file); PrintFormat("[AUTHOR_OBSERVER] event=JOURNAL_READY file=%s authority=OBSERVE_ONLY",file); return true;
   }
   bool Write(const string event,const string symbol,const RProvider provider,const int seq,const long known,const MqlTick &q,
              const int side,const double source_entry,const double observed_entry,const double stop,const double target,const double atr,
              const bool stop_trial,const bool target_trial,const string detail)
   {
      if(m_file==INVALID_HANDLE) return false;
      ResetLastError(); uint bytes=FileWrite(m_file,"OBSERVE_ONLY",event,symbol,RName(provider),seq,known,q.time_msc,side,
                                           RNumber(source_entry),RNumber(observed_entry),RNumber(stop),RNumber(target),RNumber(atr),
                                           RNumber(q.bid),RNumber(q.ask),stop_trial,target_trial,detail);
      if(bytes==0) { PrintFormat("[AUTHOR_OBSERVER] module=Journal event=WRITE_FAILED type=file_api code=%d",GetLastError()); return false; }
      FileFlush(m_file); return true;
   }
   void Close(void) { if(m_file!=INVALID_HANDLE) FileClose(m_file); m_file=INVALID_HANDLE; }
};
#endif
