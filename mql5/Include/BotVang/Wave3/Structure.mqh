#ifndef WAVE3_STRUCTURE_MQH
#define WAVE3_STRUCTURE_MQH
#include "Types.mqh"
class W3Structure
  {
public:
   W3Pivot highs[],lows[],last;
   void Reset() { ArrayResize(highs,0); ArrayResize(lows,0); ZeroMemory(last); }
   bool Accept(const W3Pivot &p)
     {
      bool replace=last.valid && last.kind==p.kind;
      if(replace && (p.kind>0?p.price<last.price:p.price>last.price)) return false;
      if(p.kind>0)
        { int n=ArraySize(highs); if(!replace) ArrayResize(highs,++n,128); highs[n-1]=p; }
      else
        { int n=ArraySize(lows); if(!replace) ArrayResize(lows,++n,128); lows[n-1]=p; }
      last=p; return true;
     }
   int Count(const W3Pivot &a[],const bool up)
     {
      int n=ArraySize(a); if(n==0) return 0; int count=1;
      for(int i=n-1;i>0;i--)
        { if(up?a[i].price>a[i-1].price:a[i].price<a[i-1].price) count++; else break; }
      return count;
     }
   void Snapshot(const W3Pivot &p,W3Signal &s)
     {
      ZeroMemory(s); s.side=p.kind<0?1:-1; s.known=p.known;
      s.id=W3Side(s.side)+"|"+W3T(p.formed)+"|"+W3T(p.known);
      int h=ArraySize(highs),l=ArraySize(lows);
      if(h>=1) s.h2=highs[h-1]; if(h>=2) s.h1=highs[h-2];
      if(l>=1) s.l2=lows[l-1]; if(l>=2) s.l1=lows[l-2];
      s.waves=s.side>0?Count(lows,true):Count(highs,false);
      s.opposite_waves=s.side>0?Count(highs,true):Count(lows,false);
      s.family_a=s.waves>=2; s.family_b=s.family_a && s.opposite_waves>=2;
      s.anchor=s.side>0?s.l1:s.h1;
     }
  };
#endif
