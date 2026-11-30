#property strict
#include <BotVang/AuthorObserver/Runtime.mqh>
input string InpBars="";
input string InpOutput="";
input string InpCase="gimmee";
input int InpMinutes=5;
input double InpTick=0.001;
input int InpLimit=0;
input bool InpCloseTerminal=true;
input string InpManifest="";

bool ExportOne(const string input_file,const string result,const string kind,const int minutes,const double tick,const int limit)
{
   if(input_file==""||result==""||minutes<1||tick<=0||FileIsExist(result,FILE_COMMON))
   { Print("[AUTHOR_EXPORT] event=FAILED type=parameters_or_existing_output"); return false; }
   RProvider provider;
   if(kind=="gimmee") provider=R_GIMMEE; else if(kind=="threebar") provider=R_THREE_BAR;
   else if(kind=="channel") provider=R_CHANNEL; else { Print("[AUTHOR_EXPORT] event=FAILED type=unknown_source"); return false; }
   int source=FileOpen(input_file,FILE_READ|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(source==INVALID_HANDLE) { PrintFormat("[AUTHOR_EXPORT] event=FAILED type=input_open code=%d",GetLastError()); return false; }
   string headers[]={"openTime","closeTime","open","high","low","close","volume"};
   for(int k=0;k<7;k++) if(FileReadString(source)!=headers[k]) { FileClose(source); Print("[AUTHOR_EXPORT] event=FAILED type=input_header"); return false; }
   int output=FileOpen(result,FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
   if(output==INVALID_HANDLE) { FileClose(source); PrintFormat("[AUTHOR_EXPORT] event=FAILED type=output_open code=%d",GetLastError()); return false; }
   FileWrite(output,"known","seq","buy","sell","false_break","warning_owner","state","direction","atr14","entry","stop","target","basis","deviation","adx");
   RFrame f; f.Init(provider); int rows=0; long previous=-1; bool passed=true;
   while(!FileIsEnding(source)&&(limit==0||rows<limit))
   {
      string opened=FileReadString(source); if(opened==""&&FileIsEnding(source)) break;
      RBar b; b.opened=StringToInteger(opened); b.known=StringToInteger(FileReadString(source));
      b.o=FileReadNumber(source); b.h=FileReadNumber(source); b.l=FileReadNumber(source); b.c=FileReadNumber(source); b.volume=FileReadNumber(source);
      if(b.known<=previous||b.known-b.opened!=(long)minutes*60000||b.h<b.l||b.volume<0)
      { PrintFormat("[AUTHOR_EXPORT] event=FAILED type=input_contract row=%d",rows); passed=false; break; }
      RSample s; f.Step(b,tick,s);
      if(FileWrite(output,s.known,s.seq,s.buy,s.sell,s.false_break,s.warning_owner,s.state,s.direction,RNumber(s.atr),RNumber(s.entry),RNumber(s.stop),RNumber(s.target),RNumber(s.basis),RNumber(s.deviation),RNumber(s.adx))==0)
      { PrintFormat("[AUTHOR_EXPORT] event=FAILED type=write row=%d code=%d",rows,GetLastError()); passed=false; break; }
      previous=b.known; rows++;
   }
   FileClose(source); FileClose(output);
   PrintFormat("[AUTHOR_EXPORT] event=%s rows=%d source=%s output=%s",passed?"DONE":"FAILED",rows,kind,result);
   return passed;
}
void OnStart(void)
{
   bool passed=true; int cases=0;
   if(InpManifest=="") { passed=ExportOne(InpBars,InpOutput,InpCase,InpMinutes,InpTick,InpLimit); cases=1; }
   else
   {
      int f=FileOpen(InpManifest,FILE_READ|FILE_CSV|FILE_ANSI|FILE_COMMON,',',CP_UTF8);
      if(f==INVALID_HANDLE) { Print("[AUTHOR_EXPORT] event=FAILED type=manifest_open"); passed=false; }
      else
      {
         string columns[]={"case","symbol","minutes","tick","input","output","limit"};
         for(int k=0;k<7;k++) if(FileReadString(f)!=columns[k]) passed=false;
         while(passed&&!FileIsEnding(f))
         {
            string kind=FileReadString(f); if(kind==""&&FileIsEnding(f)) break;
            string symbol=FileReadString(f); int minutes=(int)FileReadNumber(f); double tick=FileReadNumber(f);
            string input_file=FileReadString(f),output=FileReadString(f); int limit=(int)FileReadNumber(f);
            passed=ExportOne(input_file,output,kind,minutes,tick,limit); cases++;
         }
         FileClose(f);
      }
   }
   PrintFormat("[AUTHOR_EXPORT] event=BATCH_%s cases=%d",passed?"DONE":"FAILED",cases);
   if(InpCloseTerminal) TerminalClose(passed?0:1);
}
