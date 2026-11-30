#ifndef BOTVANG_AUTHOR_PORTFOLIO_CONTROL
#define BOTVANG_AUTHOR_PORTFOLIO_CONTROL
#include <BotVang/AuthorPortfolio/Contract.mqh>

uint DAllMethods(const int mode)
{
   uint mask=0; for(int i=0;i<26;i++) if(PDefinitions[i].mode==mode) mask|=((uint)1<<i); return mask;
}
bool DSelected(const uint mask,const int provider) { return provider>=1&&provider<=26&&(mask&((uint)1<<(provider-1)))!=0; }
bool DControlsValid(const int mode,const double lot,const uint mask)
{
   return MathIsValidNumber(lot)&&lot>=.01-1e-10&&lot<=.05+1e-10&&MathAbs(lot*100-MathRound(lot*100))<1e-8&&
      (mask&~DAllMethods(mode))==0;
}
bool DUnfinished(const DPlan &plans[])
{ for(int i=0;i<ArraySize(plans);i++) if(plans[i].status>=D_WAIT&&plans[i].status<=D_EXITING) return true; return false; }
bool DUnsignedText(const string text,const int maxlen)
{
   if(StringLen(text)<1||StringLen(text)>maxlen) return false;
   for(int i=0;i<StringLen(text);i++) if(StringGetCharacter(text,i)<'0'||StringGetCharacter(text,i)>'9') return false;
   return true;
}
struct DPreferences { long revision; double lot; uint mask; };
class DControl
{
private:
   string m_folder,m_key,m_symbol,m_seen,m_error;
   int m_mode;
   DPreferences m_applied,m_requested;
   double m_input_lot;
   uint m_input_mask;
   bool m_pending;
   ulong m_polled;
   string Body(const DPreferences &p)
   {
      return "schema,1\naccount_key,"+m_key+"\nsymbol,"+m_symbol+"\nrevision,"+(string)p.revision+
         "\nlot,"+DoubleToString(p.lot,2)+"\nmethods,"+(string)p.mask+"\n";
   }
   bool ReadText(const string path,string &text)
   {
      int file=FileOpen(path,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,0,CP_UTF8);
      if(file==INVALID_HANDLE) return false;
      if(FileSize(file)>4096) { FileClose(file); return false; }
      text=""; while(!FileIsEnding(file)) text+=FileReadString(file)+"\n"; FileClose(file); return true;
   }
   bool WriteText(const string path,const string text)
   {
      string temp=path+".ea-new";
      int file=FileOpen(temp,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
      if(file==INVALID_HANDLE) return false;
      bool ok=FileWriteString(file,text)>0; FileFlush(file); FileClose(file);
      return ok&&FileMove(temp,FILE_COMMON,path,FILE_COMMON|FILE_REWRITE);
   }
   bool Error(const string error)
   {
      if(m_error!=error) PrintFormat("[AUTHOR_DEMO] module=Control event=SETTINGS_ERROR type=%s",error);
      m_error=error; return false;
   }
   bool Commit(const DPreferences &next)
   {
      string text=Body(next)+"input_lot,"+DoubleToString(m_input_lot,2)+"\ninput_methods,"+(string)m_input_mask+"\n";
      if(!WriteText(m_folder+"\\settings.applied.csv",text+"checksum,"+DHash(text)+"\n")) return Error("SETTINGS_WRITE_FAILED");
      m_applied=next; return true;
   }
public:
   DControl(void) { m_pending=false; m_polled=0; m_error=m_seen=""; ZeroMemory(m_applied); ZeroMemory(m_requested); }
   bool Parse(const string text,DPreferences &result)
   {
      string lines[],expected[6]={"schema","account_key","symbol","revision","lot","methods"},values[6];
      if(StringSplit(text,'\n',lines)!=7||lines[6]!="") return false;
      for(int i=0;i<6;i++)
      {
         string fields[]; if(StringSplit(lines[i],',',fields)!=2||fields[0]!=expected[i]) return false; values[i]=fields[1];
      }
      if(values[0]!="1"||values[1]!=m_key||values[2]!=m_symbol||!DUnsignedText(values[3],15)||
         !DUnsignedText(values[5],8)||StringLen(values[4])!=4||StringSubstr(values[4],0,3)!="0.0"||
         StringGetCharacter(values[4],3)<'1'||StringGetCharacter(values[4],3)>'5') return false;
      result.revision=StringToInteger(values[3]); result.lot=StringToDouble(values[4]); result.mask=(uint)StringToInteger(values[5]);
      return result.revision>=0&&DControlsValid(m_mode,result.lot,result.mask);
   }
   bool Open(const DConfig &c,const double input_lot,const uint input_mask)
   {
      m_folder=c.folder; m_key=c.account_key; m_symbol=c.symbol; m_mode=c.mode;
      if(!DControlsValid(m_mode,input_lot,input_mask)) return Error("INVALID_INPUT_SETTINGS");
      m_input_lot=input_lot; m_input_mask=input_mask;
      m_applied.revision=0; m_applied.lot=.01; m_applied.mask=DAllMethods(c.mode);
      string path=m_folder+"\\settings.applied.csv",text;
      if(FileIsExist(path,FILE_COMMON))
      {
         if(!ReadText(path,text)) return Error("APPLIED_SETTINGS_UNREADABLE");
         string lines[]; if(StringSplit(text,'\n',lines)!=10) return Error("APPLIED_SETTINGS_INVALID");
         string body=""; for(int i=0;i<6;i++) body+=lines[i]+"\n";
         string check=body+lines[6]+"\n"+lines[7]+"\n";
         if(lines[8]!="checksum,"+DHash(check)||lines[9]!=""||!Parse(body,m_applied)) return Error("APPLIED_SETTINGS_CHECKSUM");
         string il[],im[];
         if(StringSplit(lines[6],',',il)!=2||il[0]!="input_lot"||StringSplit(lines[7],',',im)!=2||im[0]!="input_methods"||
            !DUnsignedText(im[1],8)||!DControlsValid(m_mode,StringToDouble(il[1]),(uint)StringToInteger(im[1]))) return Error("APPLIED_INPUT_INVALID");
         if(DoubleToString(input_lot,2)!=il[1]||(string)input_mask!=im[1])
         { if(!Request(input_lot,input_mask)) return false; }
      }
      else
      {
         // A missing settings file after use is not permission to revert to defaults.
         int log=FileOpen(m_folder+"\\events.csv",FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ|FILE_SHARE_WRITE,0,CP_UTF8);
         if(log!=INVALID_HANDLE)
         {
            bool used=false; while(!FileIsEnding(log)) if(StringFind(FileReadString(log),"SETTINGS_APPLIED,")==0) used=true;
            FileClose(log); if(used) return Error("APPLIED_SETTINGS_MISSING");
         }
         else if(FileIsExist(m_folder+"\\events.csv",FILE_COMMON)) return Error("SETTINGS_HISTORY_UNREADABLE");
         if(!Commit(m_applied)) return false;
         if(input_lot!=m_applied.lot||input_mask!=m_applied.mask) if(!Request(input_lot,input_mask)) return false;
      }
      Poll(true); return true;
   }
   bool Request(const double lot,const uint mask)
   {
      if(!DControlsValid(m_mode,lot,mask)) return Error("INVALID_REQUEST_SETTINGS");
      DPreferences next; next.lot=lot; next.mask=mask;
      next.revision=MathMax(MathMax(m_applied.revision,m_requested.revision),(long)TimeGMT()*1000)+1;
      if(!WriteText(m_folder+"\\settings.csv",Body(next))) return Error("REQUEST_WRITE_FAILED");
      m_requested=next; m_pending=true; m_seen=""; m_error=""; return true;
   }
   void Poll(const bool force=false)
   {
      if(!force&&GetTickCount64()-m_polled<1000) return; m_polled=GetTickCount64();
      string path=m_folder+"\\settings.csv",text;
      if(!FileIsExist(path,FILE_COMMON)) return;
      if(!ReadText(path,text)) { Error("REQUEST_UNREADABLE"); return; }
      if(text==m_seen) return; m_seen=text;
      DPreferences next;
      if(!Parse(text,next)) { Error("INVALID_REQUEST_SETTINGS"); return; }
      if(next.revision<m_applied.revision) { Error("OLD_REQUEST"); return; }
      if(next.revision==m_applied.revision)
      {
         if(next.lot!=m_applied.lot||next.mask!=m_applied.mask) Error("REUSED_REVISION");
         return;
      }
      m_requested=next; m_pending=true; m_error="";
   }
   bool Apply(const bool busy,bool &changed)
   {
      changed=false; if(!m_pending||busy) return true;
      if(!Commit(m_requested)) return false;
      m_pending=false; m_error=""; changed=true; return true;
   }
   double Lot(void) { return m_applied.lot; }
   uint Mask(void) { return m_applied.mask; }
   long Revision(void) { return m_applied.revision; }
   bool Pending(void) { return m_pending; }
   double RequestedLot(void) { return m_requested.lot; }
   void Reject(const string reason) { m_pending=false; Error(reason); }
   string Issue(void) { return m_error; }
};
#endif
