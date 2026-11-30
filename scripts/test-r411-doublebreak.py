# Kiểm tra hình học 411, không dùng dữ liệu tương lai.
import importlib.util, sys
from datetime import datetime, timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('db',ROOT/'scripts/research-r411-doublebreak.py')
db=importlib.util.module_from_spec(spec); sys.modules['db']=db; spec.loader.exec_module(db)
B=db.M.Bar; P=db.Pivot; S=db.Setup411

def bars(vals):
    t=datetime(2026,1,1)
    return [B(t+timedelta(hours=i),o,h,l,c) for i,(o,h,l,c) in enumerate(vals)]

def p(side,i,price): return P(side,i,i+1,price)

def test_shapes():
    sell=[p(-1,0,100),p(+1,1,120),p(-1,2,105),p(+1,3,118)]
    buy =[p(+1,0,120),p(-1,1,100),p(+1,2,115),p(-1,3,102)]
    s=db.find_shapes('H1',sell); b=db.find_shapes('H1',buy)
    assert len(s)==1 and s[0].direction==-1 and s[0].b.price==105
    assert len(b)==1 and b[0].direction==+1 and b[0].b.price==115

def test_sell_flow():
    x=bars([(110,112,108,111)]*9)
    x[4]=B(x[4].t,110,112,104,106)   # phá B=105
    x[5]=B(x[5].t,106,108,99,101)    # phá A=100
    x[6]=B(x[6].t,101,104,98,103)    # chưa hồi B
    x[7]=B(x[7].t,103,106,102,105)   # hồi chạm B
    s=S('H1',-1,p(-1,0,100),p(-1,2,105),p(+1,1,120),p(+1,3,118),3)
    db.advance_setups(x,[s],20)
    assert (s.break1,s.break2,s.touch)==(4,5,7)

def test_buy_flow():
    x=bars([(110,112,108,109)]*9)
    x[4]=B(x[4].t,110,116,108,114)   # phá B=115
    x[5]=B(x[5].t,114,121,112,119)   # phá A=120
    x[6]=B(x[6].t,119,122,116,118)   # chưa hồi B
    x[7]=B(x[7].t,118,119,114,116)   # hồi chạm B
    s=S('H1',+1,p(+1,0,120),p(+1,2,115),p(-1,1,100),p(-1,3,102),3)
    db.advance_setups(x,[s],20)
    assert (s.break1,s.break2,s.touch)==(4,5,7)

def test_same_bar_breaks_and_fresh():
    x=bars([(102,104,98,101)]*8)
    x[4]=B(x[4].t,102,103,99,100)    # một nến xuyên cả B và A
    x[5]=B(x[5].t,100,104,98,102)
    s=S('H1',-1,p(-1,0,100),p(-1,2,105),p(+1,1,120),p(+1,3,118),3)
    db.advance_setups(x,[s],20)
    assert s.break1==4 and s.break2==4 and s.touch<0

def test_only_one_break():
    x=bars([(110,112,108,111)]*8)
    x[4]=B(x[4].t,110,112,104,106)
    s=S('H1',-1,p(-1,0,100),p(-1,2,105),p(+1,1,120),p(+1,3,118),3)
    db.advance_setups(x,[s],20)
    assert s.break1==4 and s.break2<0 and s.touch<0

def main():
    test_shapes(); test_sell_flow(); test_buy_flow(); test_same_bar_breaks_and_fresh(); test_only_one_break()
    print('PASS 5/5 fixture 411')

if __name__=='__main__': main()

# Kiểm tra dữ liệu thật: chạy tới thời điểm T phải giống chạy toàn bộ rồi cắt tại T.
def snap(ss,T):
    out={}
    for s in ss:
        if s.ready>T: continue
        key=(s.direction,s.a.index,s.p1.index,s.b.index,s.p2.index)
        out[key]=(s.ready,
                  s.break1 if 0<=s.break1<=T else -1,
                  s.break2 if 0<=s.break2<=T else -1,
                  s.touch if 0<=s.touch<=T else -1)
    return out

def test_prefix_real():
    common=Path.home()/"AppData/Roaming/MetaQuotes/Terminal/Common/Files/R411"
    full=db.M.load_bars(common/'candles_XAUUSDm_H1.csv',4000)
    fs=db.find_shapes('H1',db.extract_pivots(full,3)); db.advance_setups(full,fs,900)
    for T in (1200,2200,3200):
        pre=full[:T+1]
        ps=db.find_shapes('H1',db.extract_pivots(pre,3)); db.advance_setups(pre,ps,900)
        assert snap(fs,T)==snap(ps,T), f'prefix lệch tại {T}'
    print('PASS prefix H1 3/3')

if __name__=='__main__':
    test_prefix_real()
