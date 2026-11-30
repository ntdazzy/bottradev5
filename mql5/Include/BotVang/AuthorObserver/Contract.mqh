#ifndef BOTVANG_AUTHOR_OBSERVER_CONTRACT
#define BOTVANG_AUTHOR_OBSERVER_CONTRACT

enum RProvider { R_GIMMEE=1, R_THREE_BAR=2, R_CHANNEL=3 };
struct RBar
{
   long opened, known;
   double o,h,l,c,volume;
};
struct RSample
{
   long known, working_until;
   int seq, buy, sell, false_break, warning_owner, state, direction;
   double atr, entry, stop, target, basis, deviation, adx;
};
void RClear(RSample &s)
{
   ZeroMemory(s);
   s.warning_owner=-1;
   s.atr=s.entry=s.stop=s.target=s.basis=s.deviation=s.adx=EMPTY_VALUE;
}
bool RValid(const double x) { return x!=EMPTY_VALUE && MathIsValidNumber(x); }
double RP(const double x)
{
   if(!RValid(x) || MathAbs(x)*1e10>=9007199254740992.0) return x;
   double v=x*1e10, lo=MathFloor(v);
   return (lo+(v-lo>=0.5?1.0:0.0))/1e10;
}
bool RGt(const double a,const double b) { return RValid(a)&&RValid(b)&&a>b&&MathAbs(a-b)>=1e-10; }
bool RLt(const double a,const double b) { return RGt(b,a); }
bool RGe(const double a,const double b) { return RValid(a)&&RValid(b)&&(a>b||MathAbs(a-b)<1e-10); }
bool RLe(const double a,const double b) { return RGe(b,a); }
string RName(const RProvider p)
{
   return p==R_GIMMEE?"GIMMEE_M5":p==R_THREE_BAR?"THREE_BAR_M15":"CHANNEL_M1";
}
string RNumber(const double x) { return RValid(x)?DoubleToString(x,12):""; }

class RWindow
{
private:
   RBar m_bars[512];
   int m_total;
public:
   void Reset(void) { m_total=0; }
   int Size(void) const { return m_total; }
   void Push(const RBar &b) { m_bars[m_total%512]=b; m_total++; }
   bool At(const int index,RBar &b) const
   {
      if(index<0 || index>=m_total || index<m_total-512) return false;
      b=m_bars[index%512]; return true;
   }
};
class RAtr14
{
private:
   int m_count;
   double m_sum,m_value,m_prior;
public:
   void Reset(void) { m_count=0; m_sum=0; m_value=m_prior=EMPTY_VALUE; }
   double Step(const RBar &b)
   {
      double prior=m_count==0?b.c:m_prior;
      double tr=MathMax(b.h-b.l,MathMax(MathAbs(b.h-prior),MathAbs(b.l-prior)));
      m_count++; m_prior=b.c;
      if(m_count<=14) { m_sum+=tr; if(m_count==14) m_value=m_sum/14.0; }
      else m_value=(m_value*13.0+tr)/14.0;
      return m_value;
   }
};
#endif
