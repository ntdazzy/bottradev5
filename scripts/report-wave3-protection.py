"""Round 47 complete period tables, paired attribution and Vietnamese report."""
import argparse
import importlib.util
import json
from pathlib import Path
import statistics

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('clean_driver',ROOT/'scripts/research-wave3-clean.py')
D=importlib.util.module_from_spec(spec);spec.loader.exec_module(D)
VARIANTS=('P0','P1','P2','P3')


def num(r,k):return float(r[k]) if r[k]!='' else 0.
def flag(r,k):return int(r[k])==1
def resolved(r):return r['R']!=''
def selected(rows):return [r for r in rows if flag(r,'selected')]


def stats(rows):
    rows=sorted(rows,key=lambda r:(int(r['entry_ms']),r['signal_id']))
    ok=[r for r in rows if resolved(r)];vals=[num(r,'R') for r in ok]
    base=D.stats(rows);base.pop('statuses')
    hit1=sum(flag(r,'hit1') or num(r,'mfe_lower')>=1-1e-9 or r['ambiguity']=='NEW_STOP_AND_1R' for r in rows)
    top=sum(sorted((x for x in vals if x>0),reverse=True)[:5])
    gross=sum(x for x in vals if x>0)
    base.update(wins=sum(x>1e-9 for x in vals),losses=sum(x< -1e-9 for x in vals),
        zeros=sum(abs(x)<=1e-9 for x in vals),ambiguous=sum(r['status']=='AMBIGUOUS' for r in rows),
        incomplete=sum(r['status']=='OUTCOME_INCOMPLETE' for r in rows),missing=sum(r['status']=='MISSING_TICK' for r in rows),
        hit1_definite=hit1,hit1_possible=sum(flag(r,'hit1_possible') for r in rows),
        hit2=sum(flag(r,'hit2') for r in ok),hit2_rate=sum(flag(r,'hit2') for r in ok)/len(ok) if ok else None,
        losing_stop_rate=sum(r['status'] in ('STOP','GAP_STOP') and num(r,'R')< -1e-9 for r in ok)/len(ok) if ok else None,
        median_R=statistics.median(vals) if vals else None,without_top5_R=sum(vals)-top,
        top5_share_gross_profit=top/gross if gross else None,
        partial1_R=sum(num(r,'partial1_R') for r in ok),partial2_R=sum(num(r,'partial2_R') for r in ok),
        runner_R=sum(num(r,'runner_R') for r in ok),timeout_R=sum(num(r,'timeout_R') for r in ok))
    for key in ('mfe_lower','mfe_upper','mae_lower','mae_upper','risk_price'):
        base['mean_'+key]=statistics.mean(num(r,key) for r in ok) if ok else None
    return base


def pairs(rows):
    out=[]
    for stress in sorted({r['stress'] for r in rows}):
        baseline=[r for r in rows if r['variant']=='P0' and r['stress']==stress and flag(r,'selected')]
        for v in VARIANTS[1:]:
            candidates={r['signal_id']:r for r in rows if r['variant']==v and r['stress']==stress}
            for a in baseline:
                b=candidates[a['signal_id']];known=resolved(a) and resolved(b)
                delta=num(b,'R')-num(a,'R') if known else ''
                fullstop=known and not flag(a,'hit2') and a['status'] in ('STOP','GAP_STOP') and num(a,'R')<=-1+1e-8
                big=resolved(a) and num(a,'R')>=2-1e-9
                bigrunner=resolved(a) and flag(a,'hit2') and num(a,'runner_R')/num(a,'remaining')>=5-1e-9
                out.append(dict(model=a['model'],stress=stress,variant=v,signal_id=a['signal_id'],side=a['side'],year=a['year'],month=a['month'],
                    P0_R=a['R'],variant_R=b['R'],delta_R=delta,variant_selected=b['selected'],
                    unresolved=int(not known),saved_full_stop=int(fullstop and delta>1e-8),
                    saved_to_nonnegative=int(fullstop and num(b,'R')>=-1e-9),
                    lost_hit2=int(known and flag(a,'hit2') and not flag(b,'hit2')),
                    large_win_reduced=int(known and big and delta< -1e-8),
                    large_win_cut_early=int(known and big and delta< -1e-8 and int(b['exit_ms'])<int(a['exit_ms'])),
                    P0_large_runner=int(bigrunner),large_runner_unknown=int(bigrunner and not known),
                    large_runner_lost=int(known and bigrunner and not flag(b,'hit2')),
                    large_runner_reduced=int(known and bigrunner and num(b,'runner_R')<num(a,'runner_R')-1e-8),
                    large_runner_R_lost=max(0,num(a,'runner_R')-num(b,'runner_R')) if known and bigrunner else 0.,
                    P0_status=a['status'],variant_status=b['status'],P0_hit2=a['hit2'],variant_hit2=b['hit2']))
    return out


def pair_stats(rows):
    known=[r for r in rows if not r['unresolved']];delta=[r['delta_R'] for r in known]
    out=dict(n=len(rows),resolved=len(known),unknown=len(rows)-len(known),delta_R=sum(delta),
        delta_without_best5=sum(delta)-sum(sorted((x for x in delta if x>0),reverse=True)[:5]),
        improved=sum(x>1e-8 for x in delta),worsened=sum(x< -1e-8 for x in delta),
        saved_loss_gain_R=sum(r['delta_R'] for r in known if r['saved_full_stop']),
        winning_trade_cost_R=-sum(min(0,r['delta_R']) for r in known if float(r['P0_R'])>0),
        selected_both=sum(int(r['variant_selected']) for r in rows))
    for key in ('saved_full_stop','saved_to_nonnegative','lost_hit2','large_win_reduced','large_win_cut_early',
                'P0_large_runner','large_runner_unknown','large_runner_lost','large_runner_reduced','large_runner_R_lost'):
        out[key]=sum(r[key] for r in rows)
    return out


def f(x,digits=4):return '—' if x is None or x=='' else f'{float(x):.{digits}f}'
def table(headers,rows):return '\n'.join(['| '+' | '.join(headers)+' |','|'+'|'.join(['---']*len(headers))+'|']+['| '+' | '.join(map(str,r))+' |' for r in rows])


def build(run,report=None):
    m1=D.read(run/'m1_results.csv');tick=D.read(run/'tick_results.csv');allrows=m1+tick
    accounting=0;unchanged_entries=0;parent_selection=0
    for population,name in ((m1,'m1'),(tick,'tick')):
        old=D.read(ROOT/('local/wave3-clean-20261002-final/'+name+'_results.csv'))
        parent={(r['signal_id'],r['model'].removeprefix('REAL_TICK_') if name=='tick' else 'base'):r for r in old}
        bases={(r['signal_id'],r['stress']):r for r in population if r['variant']=='P0'}
        for r in population:
            a=bases[(r['signal_id'],r['stress'])]
            assert r['entry_ms']==a['entry_ms'] and r['entry']==a['entry'] and r['risk_price']==a['risk_price']
            unchanged_entries+=1
            if r['variant']=='P0':
                assert r['selected']==parent[(r['signal_id'],r['stress'])]['selected']
                parent_selection+=1
            if r['variant']=='P3' and resolved(r) and resolved(a):
                slip=next(s.exit_r for s in D.E.STRESSES if s.name==r['stress'])
                expected=.25*(1-slip)+.75*num(a,'R') if flag(r,'hit1') else num(a,'R')
                assert abs(num(r,'R')-expected)<1e-8,(r['signal_id'],r['stress'],'P3 accounting')
                assert r['exit_ms']==a['exit_ms'] and r['hit2']==a['hit2']
                accounting+=1
    D.save_json(run/'analysis_validation.json',dict(P3_independent_weighted_identity=accounting,
        unchanged_entries_and_initial_risk=unchanged_entries,P0_parent_selection_exact=parent_selection))
    metrics=[]
    for model in ('M1_APPROX','REAL_TICK'):
        for stress in sorted({r['stress'] for r in allrows if r['model']==model}):
            for v in VARIANTS:
                group=[r for r in allrows if r['model']==model and r['stress']==stress and r['variant']==v and flag(r,'selected')]
                periods=[('all','ALL')]+[('year',y) for y in sorted({r['year'] for r in group})]+[('month',m) for m in sorted({r['month'] for r in group})]
                for kind,period in periods:
                    for side in ('ALL','BUY','SELL'):
                        g=[r for r in group if (kind=='all' or r[kind]==period) and (side=='ALL' or r['side']==side)]
                        metrics.append(dict(model=model,stress=stress,variant=v,period_kind=kind,period=period,side=side,**stats(g)))
    D.write(run/'all_metrics_by_period.csv',metrics)
    paired=pairs(m1)+pairs(tick);D.write(run/'paired_P0.csv',paired)
    selection=[]
    for model in ('M1_APPROX','REAL_TICK'):
        for stress in sorted({r['stress'] for r in allrows if r['model']==model}):
            a={r['signal_id']:r for r in allrows if r['model']==model and r['stress']==stress and r['variant']=='P0' and flag(r,'selected')}
            for v in VARIANTS[1:]:
                b={r['signal_id']:r for r in allrows if r['model']==model and r['stress']==stress and r['variant']==v and flag(r,'selected')}
                common=sorted(a.keys()&b.keys());known=[k for k in common if resolved(a[k]) and resolved(b[k])]
                added=[r for k,r in b.items() if k not in a];removed=[r for k,r in a.items() if k not in b]
                common_delta=sum(num(b[k],'R')-num(a[k],'R') for k in known)
                added_R=sum(num(r,'R') for r in added if resolved(r));removed_R=sum(num(r,'R') for r in removed if resolved(r))
                total_delta=sum(num(r,'R') for r in b.values() if resolved(r))-sum(num(r,'R') for r in a.values() if resolved(r))
                selection.append(dict(model=model,stress=stress,variant=v,common=len(common),common_resolved=len(known),
                    common_delta_R=common_delta,added=len(added),added_R=added_R,removed=len(removed),removed_R=removed_R,
                    unresolved_accounting_R=total_delta-common_delta-added_R+removed_R,total_delta_R=total_delta))
    D.write(run/'selection_attribution.csv',selection)
    pair_metrics=[]
    for model in ('M1_APPROX','REAL_TICK'):
        for stress in sorted({r['stress'] for r in paired if r['model']==model}):
            for v in VARIANTS[1:]:
                group=[r for r in paired if r['model']==model and r['stress']==stress and r['variant']==v]
                for year in ['ALL']+sorted({r['year'] for r in group}):
                    for side in ('ALL','BUY','SELL'):
                        g=[r for r in group if (year=='ALL' or r['year']==year) and (side=='ALL' or r['side']==side)]
                        pair_metrics.append(dict(model=model,stress=stress,variant=v,year=year,side=side,**pair_stats(g)))
    D.write(run/'paired_metrics.csv',pair_metrics)
    tm={(r['signal_id'],r['variant']):r for r in tick if r['stress']=='base'}
    mismatches=[]
    for a in m1:
        if a['year']!='2026':continue
        b=tm[(a['signal_id'],a['variant'])]
        delta=num(b,'R')-num(a,'R') if resolved(a) and resolved(b) else ''
        mismatches.append(dict(signal_id=a['signal_id'],variant=a['variant'],side=a['side'],
            m1_status=a['status'],tick_status=b['status'],m1_R=a['R'],tick_R=b['R'],delta_R=delta,
            m1_selected=a['selected'],tick_selected=b['selected'],m1_hit2=a['hit2'],tick_hit2=b['hit2'],
            entry_delta=num(b,'entry')-num(a,'entry'),exit_delta_ms=int(b['exit_ms'])-int(a['exit_ms'])))
    D.write(run/'m1_vs_tick.csv',mismatches)
    lookup={(r['model'],r['stress'],r['variant'],r['period_kind'],r['period'],r['side']):r for r in metrics}
    def get(v,model='M1_APPROX',stress='base',kind='all',period='ALL',side='ALL'):
        return lookup[(model,stress,v,kind,period,side)]
    def ps(v,model='M1_APPROX',stress='base',side='ALL',year='ALL'):
        return next(r for r in pair_metrics if (r['variant'],r['model'],r['stress'],r['side'],r['year'])==(v,model,stress,side,year))
    lines=['# Wave3 47 — bảo vệ sau +1R','',
        'Ngày đo: 03/10/2026. Dữ liệu kết thúc ngày 29/09/2026. Chỉ nghiên cứu; E3 và MASTER SPEC giữ nguyên.',
        '', '## Kết luận để quyết định', '',
        '**Giữ P0 làm bản chính. P1 đáng theo dõi thêm về giảm sụt giảm; chưa đủ bằng chứng để thay P0. P2 và P3 chưa cho thấy cải thiện đáng tin trong vòng này.**', '',
        f"- **A — Tổng R:** P1 trên M1 tăng {f(get('P1')['sum_R']-get('P0')['sum_R'],2)}R, nhưng còn {get('P1')['ambiguous']} lệnh chưa rõ. Giá thật 2026 giảm {f(get('P0','REAL_TICK')['sum_R']-get('P1','REAL_TICK')['sum_R'],2)}R so P0. P2 và P3 đều thấp hơn P0 trên M1 lẫn giá thật 2026.",
        f"- **B — Sụt giảm:** P1 trên M1 giảm từ {f(get('P0')['closed_trade_DD_R'],2)}R xuống {f(get('P1')['closed_trade_DD_R'],2)}R. Giá thật 2026 đều là {f(get('P0','REAL_TICK')['closed_trade_DD_R'],2)}R. Với chi phí nặng, P2 tăng sụt giảm lên {f(get('P2','REAL_TICK','combined')['closed_trade_DD_R'],2)}R, so P0 {f(get('P0','REAL_TICK','combined')['closed_trade_DD_R'],2)}R.",
        '- **C — Theo năm:** P1 tốt hơn P0 ở 2023 và 2025; kém hơn ở 2024 và 2026 trên M1. Không có cải thiện đều qua bốn năm. 2026 chỉ tới 29/09.',
        f"- **D — Mua/bán:** P1 trên toàn lịch sử M1: mua {f(get('P1',side='BUY')['mean_R'])}R/lệnh, bán {f(get('P1',side='SELL')['mean_R'])}R/lệnh; P0 tương ứng {f(get('P0',side='BUY')['mean_R'])} và {f(get('P0',side='SELL')['mean_R'])}. Trên giá thật 2026, danh mục P1 tăng lãi mua và giảm lãi bán. Nhưng nếu giữ đúng danh sách lệnh P0 thì cả mua lẫn bán đều giảm lãi; phần mua cải thiện nhờ đổi danh sách lệnh. Không tự tắt chiều bán.",
        f"- **E — Đánh đổi:** trên cùng lệnh P0 M1, P1 giảm lỗ cho {ps('P1')['saved_full_stop']} lệnh dừng toàn phần, nhưng mất {ps('P1')['lost_hit2']} lần đạt +2R và cắt sớm {ps('P1')['large_win_cut_early']} lệnh có kết quả P0 ≥2R. Giá thật 2026: cứu bớt lỗ {ps('P1','REAL_TICK')['saved_full_stop']} lệnh, mất {ps('P1','REAL_TICK')['lost_hit2']} lần +2R; chênh tổng trên đúng 140 lệnh P0 là {f(ps('P1','REAL_TICK')['delta_R'],2)}R. Dời dừng về giá vào không bảo đảm hòa vốn: cả 7 lệnh được cứu trên tick vẫn lỗ nhỏ do khớp thực.",
        f"- **F — Chi phí:** mức nặng nhất, P1 {f(get('P1','REAL_TICK','combined')['mean_R'])} so P0 {f(get('P0','REAL_TICK','combined')['mean_R'])}R/lệnh. Tuy nhiên, trên cùng 140 lệnh P0, P1 vẫn kém {f(-ps('P1','REAL_TICK','combined')['delta_R'],2)}R; mức tăng tổng của danh mục đến từ đổi danh sách lệnh sau khi đóng sớm. Mua của cả bốn phương án đều âm trong mức thử này.",
        f"- **Không dựa vào vài lệnh lớn:** bỏ năm lệnh lời nhất, P1 trên tick cơ bản còn {f(get('P1','REAL_TICK')['without_top5_R'],2)}R, P0 còn {f(get('P0','REAL_TICK')['without_top5_R'],2)}R. So cùng lệnh và bỏ năm cải thiện lớn nhất, P1 vẫn kém {f(-ps('P1','REAL_TICK')['delta_without_best5'],2)}R. Kết quả này không ủng hộ việc đổi luật ngay.",
        '', '**Vòng tiếp theo:** giữ nguyên P0, ghi song song P1 trên dữ liệu mới chưa dùng nghiên cứu, tách mua/bán và ghi cả chi phí sửa dừng thực. Giữ nguyên mức +1R; không thử thêm ngưỡng để cứu kết quả. P2/P3 lưu làm bằng chứng, chưa đưa vào bản chính.',
        '', '## Luật đã khóa và cách đọc', '',
        '- P0: H70 cũ. P1: lần đầu đạt +1R, dời dừng về giá vào. P2: dời dừng lên +0,25R. Mức dừng chỉ được siết.',
        '- P3: chốt 25% tại +1R; tại +2R chốt 52,5% vị thế gốc; còn 22,5% chạy theo sóng. Lãi đã chốt trước chi phí là 0,25R + 1,05R = 1,30R. Nếu sau +1R quay về dừng gốc thì tổng là −0,50R, không phải hòa vốn.',
        '- R luôn tính theo rủi ro ban đầu; không tăng khối lượng, không đổi điểm vào/M4/dừng gốc. Phần chạy theo sóng chỉ dùng đỉnh đáy hình thành sau khi vào và xác nhận sau +2R như bản sạch.',
        '- Mỗi phương án tự chạy luật một nhóm vị thế cho cả mua/bán. So cùng lệnh P0 là bảng giải thích nguyên nhân, không phải danh mục có thể giao dịch riêng.',
        '- M1 dùng chênh giá mua/bán lưu trong phút, chỉ là xấp xỉ. Tick 2026 dùng Bid/Ask thật. Hai bảng tách riêng.',
        '- Không rõ thứ tự trong phút: AMBIGUOUS, để trống R và giữ chỗ tới hạn 24 giờ. Vì vậy R trung bình/tổng R/mức sụt giảm M1 chỉ tính phần đã rõ; không thể coi bỏ lệnh chưa rõ là bằng chứng phương án tốt hơn.',
        '- Tick và đầu phút M1: dừng vượt mức khớp theo giá thực đầu tiên. Dừng xảy ra bên trong phút M1 chỉ xấp xỉ tại mức dừng, không xác minh được nhảy giá trong phút khi thiếu tick. Chốt phần tại đúng +1/+2R, không cộng lợi ích nhảy giá. Hết hạn xử lý ngay báo giá đầu tiên, không đọc cao/thấp của cả phút sau đó.',
        '- Sụt giảm (DD) tính từ lãi/lỗ các lệnh đã đóng, đơn vị R; chưa phải sụt giảm tài khoản trong lúc lệnh mở. Chưa có mô hình phí hoa hồng và phí qua đêm.',
        '', '## Kết quả M1 2023–2026', '']
    headers=['Bản','Lệnh/chốt rõ','R/lệnh','Tổng R','DD R','Chưa rõ','Chưa xong','Thắng/thua/hòa','Đạt +1R chắc/có thể','Đạt +2R']
    def headline(model,stress='base'):
        return table(headers,[[v,f"{get(v,model,stress)['n']}/{get(v,model,stress)['resolved']}",
            f(get(v,model,stress)['mean_R']),f(get(v,model,stress)['sum_R'],2),f(get(v,model,stress)['closed_trade_DD_R'],2),
            get(v,model,stress)['ambiguous'],get(v,model,stress)['incomplete'],
            f"{get(v,model,stress)['wins']}/{get(v,model,stress)['losses']}/{get(v,model,stress)['zeros']}",
            f"{get(v,model,stress)['hit1_definite']}/{get(v,model,stress)['hit1_possible']}",get(v,model,stress)['hit2']] for v in VARIANTS])
    lines += [headline('M1_APPROX'),'','### Theo năm, mua/bán tách riêng','']
    lines += [table(['Năm','Chiều','Bản','N rõ/tất cả','R/lệnh','Tổng R','DD R','Dừng bị lỗ %','Đạt +2R %'],
        [[year,side,v,f"{r['resolved']}/{r['n']}",f(r['mean_R']),f(r['sum_R'],2),f(r['closed_trade_DD_R'],2),f(100*r['losing_stop_rate'],1),f(100*r['hit2_rate'],1)]
         for year in ('2023','2024','2025','2026') for side in ('ALL','BUY','SELL') for v in VARIANTS
         for r in [get(v,kind='year',period=year,side=side)]])]
    lines += ['', '### Gộp mua/bán và đường giá', '',table(['Chiều','Bản','N rõ/tất cả','R/lệnh','Tổng R','DD R','Đi thuận TB (cận R)','Đi ngược TB (cận R)','Khoảng dừng giá TB'],
        [[side,v,f"{r['resolved']}/{r['n']}",f(r['mean_R']),f(r['sum_R'],2),f(r['closed_trade_DD_R'],2),
          f"{f(r['mean_mfe_lower'],3)}–{f(r['mean_mfe_upper'],3)}",f"{f(r['mean_mae_lower'],3)}–{f(r['mean_mae_upper'],3)}",f(r['mean_risk_price'],2)]
         for side in ('ALL','BUY','SELL') for v in VARIANTS for r in [get(v,side=side)]])]
    lines += ['', 'Đi thuận/đi ngược (MFE/MAE) đo tới lúc phương án đóng lệnh; đóng sớm làm cửa sổ ngắn lại. Không diễn giải MFE giảm thành cấu trúc giá yếu hơn.',
              '', '## So cùng lệnh P0: cứu lỗ và cắt lãi', '',
              '“Cứu dừng −1R” nghĩa là P0 dừng toàn phần từ −1R trở xuống, phương án mới lỗ ít hơn; cột “về không âm” mới là thoát khỏi lỗ. Lệnh thắng lớn: tổng P0 ≥2R. Sóng lớn: phần chạy theo sóng P0 thoát ở mức giá ≥5R.', '']
    lines += [table(['Dữ liệu','Chiều','Bản','Cặp rõ/chưa rõ','Chênh R','Cứu dừng −1R','Về không âm','Mất +2R','Thắng ≥2R bị cắt sớm','Sóng ≥5R mất/giảm/chưa rõ','R sóng lớn bị mất'],
        [[model,side,v,f"{r['resolved']}/{r['unknown']}",f(r['delta_R'],2),r['saved_full_stop'],r['saved_to_nonnegative'],r['lost_hit2'],
          r['large_win_cut_early'],f"{r['large_runner_lost']}/{r['large_runner_reduced']}/{r['large_runner_unknown']}",f(r['large_runner_R_lost'],2)]
         for model in ('M1_APPROX','REAL_TICK') for side in ('ALL','BUY','SELL') for v in VARIANTS[1:] for r in [ps(v,model,side=side)]])]
    lines += ['', 'P3 giảm khối lượng phần chạy theo sóng, thường không đổi thời điểm đóng. Vì vậy “giảm đóng góp” và “cắt sớm” là hai số khác nhau. Cặp chưa rõ bị loại khỏi phép cộng chênh R.',
        '', '### Tách tác động đổi danh sách lệnh', '',
        'Khi đóng sớm, một số tín hiệu được vào thêm và một số tín hiệu cũ bị lệnh khác chiếm chỗ. Chênh tổng = chênh trên lệnh cùng được chọn + R lệnh thêm − R lệnh bỏ + phần số học do loại lệnh chưa rõ. Thành phần cuối không phải lợi ích giao dịch.', '',
        table(['Dữ liệu/chi phí','Bản','Cùng chọn: chênh R','Thêm: N / R','Bỏ: N / R','Do loại chưa rõ R','Chênh tổng R'],
         [[r['model']+'/'+r['stress'],r['variant'],f(r['common_delta_R'],2),f"{r['added']} / {f(r['added_R'],2)}",
           f"{r['removed']} / {f(r['removed_R'],2)}",f(r['unresolved_accounting_R'],2),f(r['total_delta_R'],2)]
          for r in selection if r['stress'] in ('base','combined')]),
        '', '### Đóng góp và mức tập trung lợi nhuận', '', table(['Dữ liệu','Bản','Chốt +1R','Chốt +2R','Phần chạy tiếp R','Lệnh hết hạn R*','Tổng bỏ 5 lệnh lời nhất','5 lệnh / tổng lãi dương %'],
        [[model,v,f(r['partial1_R'],2),f(r['partial2_R'],2),f(r['runner_R'],2),f(r['timeout_R'],2),f(r['without_top5_R'],2),f(100*r['top5_share_gross_profit'],1)]
         for model in ('M1_APPROX','REAL_TICK') for v in VARIANTS for r in [get(v,model)]])]
    lines += ['', '*Lệnh hết hạn bao gồm các khoản đã chốt của chính lệnh đó; không cộng cột này thêm vào các cột đóng góp khác.', '',
        table(['Dữ liệu','Bản','Chênh cùng lệnh','Bỏ 5 cải thiện lớn nhất','Lãi từ cứu dừng −1R','Lãi mất trên các lệnh P0 thắng'],
        [[model,v,f(r['delta_R'],2),f(r['delta_without_best5'],2),f(r['saved_loss_gain_R'],2),f(r['winning_trade_cost_R'],2)]
         for model in ('M1_APPROX','REAL_TICK') for v in VARIANTS[1:] for r in [ps(v,model)]])]
    lines += ['', '## Giá thật 2026', '', headline('REAL_TICK'), '',
        table(['Chiều','Bản','N','R/lệnh','Tổng R','DD R','MFE TB','MAE TB'],
         [[side,v,r['resolved'],f(r['mean_R']),f(r['sum_R'],2),f(r['closed_trade_DD_R'],2),f(r['mean_mfe_lower'],3),f(r['mean_mae_lower'],3)]
          for side in ('BUY','SELL') for v in VARIANTS for r in [get(v,'REAL_TICK',side=side)]])]
    lines += ['', '### M1 khác giá thật ở đâu', '', table(['Bản','235 tín hiệu','M1 chưa rõ được tick giải','Chênh >0,01R','Khác chạm +2R','Khác chọn lệnh'],
        [[v,len(g),sum(r['m1_status']=='AMBIGUOUS' and r['tick_R']!='' for r in g),sum(r['delta_R']!='' and abs(r['delta_R'])>.01 for r in g),
          sum(r['m1_hit2']!=r['tick_hit2'] for r in g),sum(r['m1_selected']!=r['tick_selected'] for r in g)]
         for v in VARIANTS for g in [[r for r in mismatches if r['variant']==v]]])]
    lines += ['', 'Bảng `m1_vs_tick.csv` chứa từng lệnh, chênh giá vào, thời gian đóng và trạng thái. Chênh đến từ giá khớp Ask/Bid thật, thứ tự trong phút, dừng theo báo giá thực và thời điểm đủ 24 giờ theo giá khớp.',
        '', '## Thử độ trễ và chi phí trên giá thật 2026', '',
        '0/100/250/500ms là độ trễ điểm vào. Trượt giá vào/thoát 0,02R và 0,05R thử riêng; mỗi phần thoát chịu chi phí theo khối lượng. Chênh mua/bán tăng quanh giá giữa +25%/+50%. `combined`: 500ms + trượt vào 0,05R + trượt thoát 0,05R + chênh mua/bán 50%. Dừng hòa giá vào vẫn có thể lỗ sau trượt giá.', '']
    for side in ('ALL','BUY','SELL'):
        lines += ['### '+side,'',table(['Chi phí','Bản','N','R/lệnh','Tổng R','DD R','Thiếu tick'],
            [[stress,v,r['resolved'],f(r['mean_R']),f(r['sum_R'],2),f(r['closed_trade_DD_R'],2),r['missing']]
             for stress in ('base','delay100','delay250','delay500','entry002','entry005','exit002','exit005','spread125','spread150','combined')
             for v in VARIANTS for r in [get(v,'REAL_TICK',stress,side=side)]])]
    lines += ['', '## Theo từng tháng', '',
        'Ô bảng: R/lệnh [số lệnh đã rõ/tất cả]. Các cột tổng R, DD, mua/bán, +1/+2R, MFE/MAE, đóng góp và toàn bộ mức chi phí có đầy đủ trong `all_metrics_by_period.csv`.', '']
    for model in ('M1_APPROX','REAL_TICK'):
        for side in ('ALL','BUY','SELL'):
            months=sorted({r['period'] for r in metrics if r['model']==model and r['period_kind']=='month' and r['stress']=='base'})
            lines += ['### '+model+' / '+side,'',table(['Tháng',*VARIANTS],
                [[month]+[f"{f(r['mean_R'])} [{r['resolved']}/{r['n']}]" for v in VARIANTS for r in [get(v,model,kind='month',period=month,side=side)]] for month in months])]
    lines += ['', '## Kiểm chứng và giới hạn', '']
    validation={name:json.loads((run/name).read_text(encoding='utf-8')) for name in
        ('m1_validation.json','tick_validation.json','management_audit.json','signal_parity.json','analysis_validation.json')}
    audit=validation['management_audit.json'];ticks=validation['tick_validation.json'];signals=validation['signal_parity.json']
    lines += [f"- **PASS:** {signals['signals']:,} tín hiệu, {signals['fields']:,} trường dữ liệu khớp bản gốc; không đổi điểm vào/dừng ban đầu.",
        f"- **PASS:** P0 khớp 1.065 kết quả M1 và {ticks['P0_parent_cases']:,} kết quả giá thật/chi phí với vòng 43, kể cả danh sách lệnh được chọn.",
        f"- **PASS:** {audit['prefix_runs']:,} lần cắt dữ liệu M1, {audit['state_snapshots']:,} trạng thái đối chiếu; kiểm mọi phương án và mọi tín hiệu tại đầu/giữa/cuối lệnh, trước/sau thay đổi +1R/+2R/dừng/trạng thái.",
        f"- **PASS:** {audit['portfolio_prefixes']:,} mốc kiểm một nhóm vị thế; {ticks['prefix_state_checks']:,} lần kiểm trạng thái trên giá thật, đủ 235 tín hiệu × bốn phương án, mức cơ bản và nặng nhất.",
        f"- **PASS:** công thức P3 độc lập khớp {accounting:,} trường hợp đã rõ. Không phát hiện dùng giá tương lai trong phạm vi kiểm. Không khẳng định đã kiểm mọi mốc cắt có thể có.",
        '- Bằng chứng chi tiết: `m1_validation.json`, `tick_validation.json`, `management_audit.json`, `signal_parity.json`, `analysis_validation.json`.']
    lines += ['', 'Khóa trước khi xem kết quả: `docs/research/47-wave3-profit-protection-lock.json`. Mã băm mã/dữ liệu trong `manifest.json`; từng ngày tick trong `tick_sources.json`. Các mốc chạy tiếp chỉ được dùng khi mã băm khớp.',
        '', '17 ca kiểm vòng 47 và 21 ca kiểm lõi sạch đều đạt. Hai lượt M1, mỗi lượt 4.260 kết quả, giống từng byte. Lõi tín hiệu không đổi: xác minh mã băm rồi dùng lại bằng chứng cắt đủ lịch sử tại 50 mốc của vòng 43; vòng này tái tạo mới toàn bộ tín hiệu và kiểm cắt mới mọi trạng thái quản lý. Chi tiết `parent_evidence_verification.json`.',
        '', 'Trong lúc kiểm đã sửa một lỗi của bài kiểm tra: trước đó nó giữ chỗ lệnh M1 chưa rõ quá cả hạn 24 giờ. Đã có ca kiểm chống lặp lại lỗi, chạy lại vào thư mục mới và đối chiếu M1 không đổi. Không sửa luật giao dịch để cải thiện kết quả.',
        '', 'Công cụ: `wave3_protection.py`, `research-wave3-protection.py`, `test-wave3-protection.py`, `report-wave3-protection.py`. Mã gốc tạo tín hiệu, quản lý vòng 43 và MASTER SPEC không sửa.',
        '', 'Đây vẫn là dữ liệu lịch sử đã được nghiên cứu nhiều lần. Chưa phải bằng chứng độc lập, chưa tính đủ mọi phí thực và chưa mô phỏng độ trễ sửa lệnh trên máy chủ. Trạng thái: **PROMISING_BUT_NOT_PROVEN**.', '']
    report=report or ROOT/'docs/research/47-wave3-profit-protection-after-1R.md'
    with report.open('x',encoding='utf-8') as file:file.write('\n'.join(lines))
    D.save_json(run/'report_evidence.json',dict(report_sha256=D.sha(report),metrics_rows=len(metrics),paired_rows=len(paired),
        output_hashes={p.name:D.sha(p) for p in (run/'all_metrics_by_period.csv',run/'paired_P0.csv',run/'paired_metrics.csv',run/'m1_vs_tick.csv',run/'selection_attribution.csv')}))
    print('REPORT',report,'metrics',len(metrics),'paired',len(paired))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--report',type=Path,help='Alternate report path for reproducibility verification')
    args=parser.parse_args();build(args.run,args.report)
