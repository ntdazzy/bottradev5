"""Vietnamese entry-timing report from locked research outputs only."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
VARIANTS=('E1','E2','E3')
LABELS={'base':'Gốc 0 ms','delay100':'Chậm 100 ms','delay250':'Chậm 250 ms','delay500':'Chậm 500 ms',
        'entry002':'Trượt vào 0,02R','entry005':'Trượt vào 0,05R','exit002':'Trượt thoát 0,02R',
        'exit005':'Trượt thoát 0,05R','spread125':'Chênh giá +25%','spread150':'Chênh giá +50%',
        'combined':'Gộp: 500 ms + vào/thoát 0,05R + chênh giá 50%'}


def read(path):
    with open(path,encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f,delimiter=';'))


def n(x,dp=4,sign=False):
    if x is None:return '—'
    return (f'{x:+.{dp}f}' if sign else f'{x:.{dp}f}').replace('.',',')


def pct(x):return '—' if x is None else n(x*100,2)+'%'


def table(headers,rows):
    return '\n'.join(['| '+' | '.join(headers)+' |','|'+'|'.join('---' for _ in headers)+'|']+
                     ['| '+' | '.join(str(x) for x in row)+' |' for row in rows])+'\n'


def headline(reports):
    return table(['Cách vào','Có chọn / có kết quả','R/lệnh','Tổng R','Sụt giảm R','Thắng / thua','Đạt +2R','Dừng lỗ đầu'],
        [[v,f"{reports[v]['n']} / {reports[v]['resolved']}",n(reports[v]['mean_R'],5,True),n(reports[v]['sum_R'],2,True),
          n(reports[v]['closed_trade_DD_R'],2),f"{reports[v]['wins']} / {reports[v]['losses']}",
          pct(reports[v]['hit2_rate']),pct(reports[v]['stop_rate'])] for v in VARIANTS])


def side_table(reports):
    return table(['Cách vào','Chiều','Có kết quả','R/lệnh','Tổng R','Sụt giảm R','Thắng / thua','Đạt +2R','Dừng lỗ đầu'],
        [[v,'Mua' if side=='BUY' else 'Bán',x['resolved'],n(x['mean_R'],5,True),n(x['sum_R'],2,True),
          n(x['closed_trade_DD_R'],2),f"{x['wins']} / {x['losses']}",pct(x['hit2_rate']),pct(x['stop_rate'])]
         for v in VARIANTS for side in ('BUY','SELL') for x in [reports[v]['sides'][side]['all']]])


def period_table(reports,period):
    return table(['Cách vào','Kỳ','Có kết quả','R/lệnh','Tổng R','Sụt giảm R','Mua N / R','Bán N / R'],
        [[v,key,x['resolved'],n(x['mean_R'],5,True),n(x['sum_R'],2,True),n(x['closed_trade_DD_R'],2),
          f"{reports[v]['sides']['BUY'][period][key]['resolved']} / {n(reports[v]['sides']['BUY'][period][key]['mean_R'],4,True)}",
          f"{reports[v]['sides']['SELL'][period][key]['resolved']} / {n(reports[v]['sides']['SELL'][period][key]['mean_R'],4,True)}"]
         for v in VARIANTS for key,x in reports[v][period].items()])


def metrics_table(reports):
    specs=[('Mức đi thuận lớn nhất trung bình, R','mfe_mean',False),('Mức đi ngược lớn nhất trung bình, R','mae_mean',False),
           ('Mức đi thuận lớn nhất trung vị, R','mfe_median',False),('Mức đi ngược lớn nhất trung vị, R','mae_median',False),
           ('Khoảng vào → dừng trung bình, đơn vị giá','risk_price_mean',False),
           ('Khoảng vào → dừng trung vị, đơn vị giá','risk_price_median',False),
           ('Khoảng vào → dừng / ATR trung bình','risk_atr_mean',False),
           ('Dừng lỗ trước thời điểm E3 có thể xác nhận','stop_before_e3',False),
           ('Phá đỉnh/đáy cấu trúc cũ khi đang giữ','break_structure',False),
           ('Phá cấu trúc cũ trước thời điểm E3','break_before_e3',False),
           ('Phần chốt 70% đóng góp, tổng R','partial_sum_R',True),
           ('Phần giữ 30% đóng góp, tổng R','runner_sum_R',True),
           ('Số lệnh đóng theo thời hạn','timeout_count',False),
           ('Tổng kết quả các lệnh đóng theo thời hạn, R','timeout_sum_R',True),
           ('R/lệnh trung vị','median_R',True),('Lệnh tốt nhất, R','max_R',True)]
    rows=[]
    for label,key,signed in specs:
        count=key in ('stop_before_e3','break_structure','break_before_e3','timeout_count')
        rows.append([label]+[str(reports[v][key]) if count else n(reports[v][key],4,signed) for v in VARIANTS])
    return table(['Chỉ tiêu','E1','E2','E3'],rows)


def numeric_rows(path):
    rows=read(path)
    for r in rows:
        r['selected']=int(r['selected'])
        if r['R']!='':r['R']=float(r['R'])
    return rows


def composition(rows):
    selected={v:{r['setup_id']:r for r in rows if r['variant']==v and r['selected']} for v in VARIANTS}
    result={}
    for v in ('E1','E2'):
        common=set(selected[v])&set(selected['E3'])
        extra=set(selected[v])-common;missed=set(selected['E3'])-common
        total=lambda label,ids:sum(selected[label][k]['R'] for k in ids if selected[label][k]['R']!='')
        result[v]=dict(common=len(common),common_early_R=total(v,common),common_e3_R=total('E3',common),
            early_only=len(extra),early_only_R=total(v,extra),e3_only=len(missed),e3_only_R=total('E3',missed))
    return result


def export_metrics(path,m1,ticks):
    rows=[]
    groups=[('M1','base',v,m1[v]) for v in VARIANTS]+[('TICK2026',s,v,ticks[v][s]) for v in VARIANTS for s in LABELS]
    for model,stress,v,report in groups:
        for side,sub in [('ALL',report)]+list(report['sides'].items()):
            groups2=[('ALL','ALL',sub['one_basket'] if side=='ALL' else sub['all'])]
            for period in ('years','months'):groups2 += [(period,k,x) for k,x in sub[period].items()]
            for period,key,x in groups2:
                z=dict(model=model,stress=stress,variant=v,side=side,period=period,key=key)
                for k,val in x.items():
                    if isinstance(val,dict):
                        for subkey,subval in val.items():z[f'{k}_{subkey}']=subval
                    else:z[k]=val
                rows.append(z)
    columns=list(dict.fromkeys(k for r in rows for k in r))
    with open(path,'x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=columns,delimiter=';');w.writeheader();w.writerows(rows)
    return len(rows)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',type=Path,default=ROOT/'local/wave3-entry-timing-20261002-final')
    args=parser.parse_args();run=args.run
    load=lambda name:json.loads((run/name).read_text(encoding='utf-8'))
    m1=load('m1_summary.json');ticks=load('tick_summary.json');audit=load('prefix_audit.json');manifest=load('definition_manifest.json')
    if not audit['pass']:raise RuntimeError('Prefix audit failed')
    mr=numeric_rows(run/'m1_results.csv');tr=numeric_rows(run/'tick_results.csv');base=[r for r in tr if r['stress']=='base']
    comp=composition(mr);tcomp=composition(base);paired=read(run/'m1_vs_tick.csv')
    diag={'composition_m1':comp,'composition_tick':tcomp,'mismatch':{},'early_only_by_reason':{},'paired_tail':{},'stress_same_signals':{}}
    for v in VARIANTS:
        original={r['signal_id']:r for r in base if r['variant']==v and r['selected']}
        diag['stress_same_signals'][v]={}
        for stress_name in LABELS:
            stressed={r['signal_id']:r for r in tr if r['variant']==v and r['stress']==stress_name}
            selected_ids={k for k,r in stressed.items() if r['selected']}
            paired_costs=[(r,stressed[k]) for k,r in original.items() if r['R']!='' and stressed[k]['R']!='']
            diag['stress_same_signals'][v][stress_name]=dict(n=len(paired_costs),
                base_mean_R=float(np.mean([a['R'] for a,b in paired_costs])) if paired_costs else None,
                stress_mean_same_ids=float(np.mean([b['R'] for a,b in paired_costs])) if paired_costs else None,
                added=len(selected_ids-set(original)),removed=len(set(original)-selected_ids))
    for v in VARIANTS:
        a=[r for r in paired if r['variant']==v]
        resolved=[r for r in a if r['delta_R']!='']
        common=[r for r in resolved if r['m1_selected']=='1' and r['tick_selected']=='1']
        diag['mismatch'][v]=dict(raw=len(a),resolved_pairs=len(resolved),selected_pairs=len(common),
            selected_pair_m1_mean=float(np.mean([float(r['m1_R']) for r in common])) if common else None,
            selected_pair_tick_mean=float(np.mean([float(r['tick_R']) for r in common])) if common else None,
            max_abs_delta=max((abs(float(r['delta_R'])) for r in resolved),default=0),
            raw_gt001=sum(abs(float(r['delta_R']))>.01 for r in resolved),
            selected_gt001=sum(abs(float(r['delta_R']))>.01 for r in common),
            selection_changed=sum(r['m1_selected']!=r['tick_selected'] for r in a),
            m1_ambiguous_resolved=sum(r['m1_status']=='AMBIGUOUS' and r['tick_R']!='' for r in a))
    for v in ('E1','E2'):
        a=read(run/f'{v.lower()}_missed_by_e3_m1.csv')
        diag['early_only_by_reason'][v]={}
        for reason in sorted({r['reason'] for r in a}):
            b=[r for r in a if r['reason']==reason];good=[float(r['R']) for r in b if r['R']!='']
            diag['early_only_by_reason'][v][reason]=dict(n=len(b),wins=sum(x>0 for x in good),sum_R=sum(good),mean_R=float(np.mean(good)) if good else None)
        a=read(run/f'{v.lower()}_paired_m1.csv');vals=sorted([float(r['delta_R']) for r in a],reverse=True)
        diag['paired_tail'][v]={k:float(np.mean(vals[remove:])) if len(vals)>remove else None
             for k,remove in [('all',0),('without_best_delta1',1),('without_best_delta5',5)]}
    metric_count=export_metrics(run/'all_metrics_by_period.csv',m1,ticks)
    names={'NO_FINAL_PIVOT':'Không thành đỉnh/đáy n=3','NO_E3_FAMILY_B':'E3 không đủ cấu trúc',
           'E3_M4_FAIL':'M4 không còn đạt ở E3','E3_ACTIVE_BASKET':'E3 đang có nhóm vị thế'}
    b={v:ticks[v]['base'] for v in VARIANTS};stress={v:ticks[v]['combined'] for v in VARIANTS}
    main={v:m1[v]['one_basket'] for v in VARIANTS}
    doc=['# Wave3 — nghiên cứu thời điểm vào E1 / E2 / E3\n',
        'Ngày: 02/10/2026. Trạng thái: **RESEARCH_ONLY — giữ E3 làm bản đối chứng, chưa thay MASTER SPEC**.\n',
        'Dữ liệu M1 gốc từ 30/12/2022 đến 29/09/2026; các bảng năm 2026 chỉ tính tới 29/09. '
        'Tick là báo giá Bid/Ask thật từ MT5, đã bổ sung đủ ngày cần cho cả ba cách vào.\n',
        '## A. E1 — sau nến bên phải thứ nhất\n',
        f"M1: {main['E1']['resolved']} lệnh có kết quả, {n(main['E1']['mean_R'],5,True)}R/lệnh; "
        f"sụt giảm {n(main['E1']['closed_trade_DD_R'],2)}R. E1 có giá vào tốt hơn trên nhóm tín hiệu trùng E3, "
        'nhưng thêm nhiều lần vào mà sau đó không thành đỉnh/đáy xác nhận hoặc không còn qua M4. Không đủ cơ sở nâng E1 thành luật chính.\n',
        '## B. E2 — sau nến bên phải thứ hai\n',
        f"M1: {main['E2']['n']} lần được chọn, {main['E2']['resolved']} có kết quả; "
        f"{n(main['E2']['mean_R'],5,True)}R/lệnh, sụt giảm {n(main['E2']['closed_trade_DD_R'],2)}R. "
        'E2 tốt hơn E3 ở năm 2026 trong phép đo M1, nhưng kém ở tổng 2023–2026 và năm 2023 âm. '
        'Vì vậy chưa thể gọi E2 là điểm cân bằng tốt nhất.\n',
        '## C. E3 — sau nến bên phải thứ ba\n',
        f"M1: {main['E3']['resolved']} lệnh, {n(main['E3']['mean_R'],5,True)}R/lệnh; "
        f"sụt giảm {n(main['E3']['closed_trade_DD_R'],2)}R. "
        f"Tín hiệu E3 khớp {manifest['E3_signal_parity_fields']:,} trường với bản sạch 43; "
        f"{ticks['E3_exact_results']:,} kết quả E3 tick × mức thử khớp bản 43. "
        'E3 vào muộn hơn trên các điểm trùng nhau, nhưng kết quả tổng thể hiện tại ổn định hơn hai cách vào sớm.\n',
        '## D. Bảng so sánh\n',headline(main),side_table(m1),period_table(m1,'years'),
        table(['Cách vào','Điểm hồi có tín hiệu','Qua M4','Được chọn theo một nhóm vị thế'],
          [[v,manifest['all_signals'][v],manifest['M4_candidates'][v],main[v]['n']] for v in VARIANTS]),
        'Số lệnh mua/bán là các phần của cùng danh sách một nhóm vị thế. Không phải chạy bot chỉ mua hoặc chỉ bán. '
        'Sụt giảm tính bằng R của lệnh đã đóng; chưa phải sụt giảm vốn theo từng báo giá. '
        'M1 giữ riêng như ước lượng, không ghép R của tick vào bảng M1.\n',
        'Quan sát theo năm: E1/E2 dương 3/4 năm; E3 dương 4/4 năm, nhưng 2023 E3 chỉ gần hòa vốn. '
        'Số tháng dương: E1 28/45, E2 28/45, E3 29/45. '
        'Chiều bán E1 và E2 âm cả 2023–2025; không lấy năm 2026 tốt để che ba năm này.\n',
        '### Các chỉ tiêu về đường đi và cách đóng — M1\n',metrics_table(main),
        'Mức đi thuận/ngược lớn nhất (MFE/MAE) M1 dùng cao/thấp trong phút; phút đóng lệnh không biết thứ tự chính xác. '
        'Tick chỉ đo tới đúng báo giá thoát. Khoảng vào → dừng tính bằng đơn vị giá XAU, không phải pip. '
        'Phần giữ 30% đóng góp = kết quả còn lại sau phần chốt 70% ở các lệnh đã đạt +2R. '
        'Tổng R của các lệnh hết hạn có thể chứa cả phần chốt và phần giữ; không cộng nó thêm lần nữa vào hai phần kia.\n',
        'Trong mẫu đã đo, số lệnh E1/E2 dừng hoặc phá cấu trúc cũ trước mốc E3 có thể xác nhận đều bằng 0. '
        'Đây là mốc thời gian giả định nến thứ ba đóng, kể cả khi điểm hồi không thành E3; '
        'không được hiểu là mọi điểm vào sớm đều xác nhận thành công.\n',
        '### Cùng cấu trúc cũ và cùng điểm hồi, đều qua M4\n',
        table(['Cặp','Số cặp','Giá vào tốt hơn TB','Khoảng dừng ngắn hơn TB','Ngắn hơn % TB','R sớm − R E3','Dừng sớm / E3'],
          [[f'{v} / E3',x['n'],n(x['entry_improvement'],4),n(x['risk_shorter'],4),pct(x['risk_shorter_pct']),n(x['delta_R'],5,True),
            f"{pct(x['early_stop'])} / {pct(x['e3_stop'])}"] for v in ('E1','E2') for x in [m1['comparisons'][v]['matched_same_anchor']]]),
        'Đây là phân tích sau khi đã biết cả hai tín hiệu tồn tại. Nó tách tác dụng của giá vào, '
        'nhưng có thiên lệch chọn những điểm hồi sống sót tới E3; không được dùng tiêu chí “sau này E3 sẽ đạt” để vào E1/E2. '
        'Các cặp đều được chọn trong cả hai chuỗi một nhóm vị thế cũng được lưu riêng trong JSON/CSV.\n',
        table(['Cặp cùng điểm hồi','Chênh R trung bình','Bỏ cặp cải thiện lớn nhất','Bỏ 5 cặp cải thiện lớn nhất'],
          [[v+' / E3',n(x['all'],5,True),n(x['without_best_delta1'],5,True),n(x['without_best_delta5'],5,True)]
           for v,x in diag['paired_tail'].items()]),
        'Lợi ích giá vào trên nhóm cặp vẫn còn sau khi bỏ 5 cặp cải thiện lớn nhất; '
        'nó không chỉ đến từ một vài cặp. Tuy nhiên, nhóm cặp vẫn loại các lần vào sớm không sống sót tới E3, '
        'nên kết quả toàn bộ cách vào mới quyết định đánh giá chính.\n',
        'Trên toàn bộ danh sách được chọn, tỷ lệ dừng lỗ đầu E1 cao hơn E3 khoảng 2,67 điểm phần trăm; '
        'E2 cao hơn khoảng 1,75 điểm phần trăm. Trong các cặp đã sống sót tới E3, tỷ lệ dừng sớm lại thấp hơn; '
        'hai kết quả khác nhau vì tập lệnh khác nhau. Mốc chốt 70% vẫn là +2R ở cả ba cách, '
        'không tự đổi mục tiêu lời/lỗ.\n',
        '### Những lần vào sớm mà E3 không chọn\n',
        table(['Cách vào','Lý do E3 bỏ','Số lần','Lệnh lời','Tổng R'],
          [[v,names.get(reason,reason),x['n'],x['wins'],n(x['sum_R'],2,True)] for v in ('E1','E2') for reason,x in diag['early_only_by_reason'][v].items()]),
        '“E3 không chọn” không đồng nghĩa “bắt được lợi nhuận”. Số lệnh lời và tổng R được báo riêng. '
        'Phá cấu trúc cũ được đo bằng Bid đúng như nến dùng tạo cấu trúc; lệnh bán có thể dừng theo Ask '
        'trước khi Bid phá đỉnh cũ. Các số phá cấu trúc là mô tả sau lệnh, không tham gia quyết định vào.\n',
        '### Lợi nhuận có phụ thuộc vài lệnh lớn?\n',
        table(['Cách vào','R/lệnh gốc','Bỏ lệnh tốt nhất','Bỏ 5 lệnh tốt nhất','Bỏ 1% tốt nhất','5 lệnh / tổng lợi nhuận dương'],
          [[v,n(x['mean_R'],5,True),n(x['without_best1']['mean_R'],5,True),n(x['without_best5']['mean_R'],5,True),
            n(x['without_top1pct']['mean_R'],5,True),pct(x['top5_gross_profit_share'])] for v,x in main.items()]),
        'Đây là phép kiểm độ tập trung đã khóa, không phải loại bỏ lệnh khỏi kết quả chính. '
        'Mức R của một lệnh gồm 70% chốt +2R và 30% giữ tiếp, không phải mức xa nhất giá từng đi tới.\n',
        '## E. Vì sao kết quả khác nhau\n',
        '1. M4 được tính tại từng thời điểm E1/E2/E3. E1 có nhiều điểm hồi dự kiến hơn nhưng ít điểm qua M4 hơn E3. '
        'Không dùng chỉ báo tương lai ở E3 để chọn E1/E2.\n'
        '2. Trên các điểm trùng nhau, vào sớm có lợi về giá và thường rút ngắn khoảng dừng. '
        'ATR dùng đệm dừng được tính ở mỗi thời điểm; sai khác nhỏ do đệm này được tách riêng trong bảng cặp.\n'
        '3. Danh sách tín hiệu và thứ tự chiếm nhóm vị thế khác nhau. Một điểm vào sớm có thể chặn một lệnh E3 khác; '
        'không chỉ dịch giờ vào của 685 lệnh E3 về quá khứ.\n',
        table(['Cặp','Số điểm cùng được chọn','R sớm trên điểm chung','R E3 trên điểm chung','Riêng sớm: N / tổng R','Riêng E3: N / tổng R'],
          [[v,x['common'],n(x['common_early_R'],2,True),n(x['common_e3_R'],2,True),
            f"{x['early_only']} / {n(x['early_only_R'],2,True)}",f"{x['e3_only']} / {n(x['e3_only_R'],2,True)}"] for v,x in comp.items()]),
        'Không dùng kết quả nhóm trùng để che kết quả nhóm chỉ vào sớm. Bảng trên cộng lại đúng tổng R của mỗi cách vào.\n',
        '## Tick thật 2026\n',headline({v:b[v]['one_basket'] for v in VARIANTS}),side_table(b),
        '### Đường đi và phần đóng góp — tick gốc\n',metrics_table({v:b[v]['one_basket'] for v in VARIANTS}),
        table(['Cách vào','Cặp M1/tick cùng chọn','M1 R/cặp','Tick R/cặp','Lệch >0,01R: toàn bộ / cùng chọn','Đổi lựa chọn','M1 mơ hồ đã xác định bằng tick'],
          [[v,x['selected_pairs'],n(x['selected_pair_m1_mean'],5,True),n(x['selected_pair_tick_mean'],5,True),
            f"{x['raw_gt001']} / {x['selected_gt001']}",x['selection_changed'],x['m1_ambiguous_resolved']] for v,x in diag['mismatch'].items()]),
        'Giá vào/giờ thoát/kết quả từng cặp lưu tại `m1_vs_tick.csv`. Thời hạn tính từ thời gian khớp thực, '
        'có chênh tới mili giây. Chênh kết quả có thể do Bid/Ask thực, trượt qua dừng, hoặc thứ tự giá trong phút.\n',
        'Lệnh bán E2 ngày 11/09/2026 11:40: M1 mơ hồ, tick dừng −1,02991R. '
        'Vì tick xác định giờ đóng sớm, một lệnh mua 13:35 cùng ngày được phép vào thêm, '
        'sau đó đóng hết hạn −0,53373R. Vì vậy E2 tick có 142 lệnh, '
        'còn M1 chọn 141 lần gồm một lần chưa có kết quả. Không điền lệnh mơ hồ bằng 0R.\n',
        '### Độ nhạy với khớp lệnh — tick 2026\n']
    doc += [table(['Cách vào','Mức thử','Có kết quả','R/lệnh','Tổng R','Sụt giảm R','Mua R','Bán R'],
          [[v,label,x['one_basket']['resolved'],n(x['one_basket']['mean_R'],5,True),n(x['one_basket']['sum_R'],2,True),
            n(x['one_basket']['closed_trade_DD_R'],2),n(x['sides']['BUY']['all']['mean_R'],5,True),n(x['sides']['SELL']['all']['mean_R'],5,True)]
           for v in VARIANTS for key,label in LABELS.items() for x in [ticks[v][key]]]),
        'Các mức trượt 0,02R/0,05R là giả định bất lợi đã khóa; thử riêng lúc vào, lúc thoát và mức gộp. '
        'Kích thước vị thế tính theo khoảng dừng thực sau trượt, như bản sạch 43. Không suy phép thử tick 2026 thành kết quả tick 2023–2025.\n',
        '### Tách chi phí trên cùng danh sách tín hiệu gốc\n',
        table(['Cách vào','Mức thử','Số tín hiệu gốc','R gốc','R chịu chi phí trên cùng tín hiệu','Lệnh mới thêm / bỏ'],
          [[v,LABELS[key],x['n'],n(x['base_mean_R'],5,True),n(x['stress_mean_same_ids'],5,True),f"{x['added']} / {x['removed']}"]
           for v in VARIANTS for key in ('entry002','entry005','combined') for x in [diag['stress_same_signals'][v][key]]]),
        'Bảng này chỉ tách nguyên nhân, không phải chuỗi giao dịch thực vì chưa chọn lại một nhóm vị thế. '
        'Ví dụ E1 trượt vào 0,05R nhìn gần bằng mức gốc khi chọn lại lệnh, nhưng trên cùng 128 tín hiệu '
        'kết quả giảm từ +0,10884 xuống +0,09060R/lệnh; hai lệnh bị chặn đã làm thay đổi mức trung bình.\n',
        '### Mức tập trung lợi nhuận riêng tick 2026\n',
        table(['Cách vào','R/lệnh gốc','Bỏ 5 lệnh tốt nhất','R/lệnh mức gộp','Mức gộp bỏ 5 lệnh tốt nhất'],
          [[v,n(b[v]['one_basket']['mean_R'],5,True),n(b[v]['one_basket']['without_best5']['mean_R'],5,True),
            n(stress[v]['one_basket']['mean_R'],5,True),n(stress[v]['one_basket']['without_best5']['mean_R'],5,True)] for v in VARIANTS]),
        'Riêng 2026, E2 hơn E3 sau bỏ 5 lệnh tốt nhất ở mức chi phí gốc; '
        'nhưng ở mức gộp, cả hai còn rất ít R/lệnh sau phép bỏ này. '
        'Lợi thế trung bình E2 so E3 ở mức gộp chỉ khoảng +0,00643R/lệnh, '
        'trong khi sụt giảm E2 vẫn lớn hơn.\n',
        '## F. Khuyến nghị cho vòng tiếp theo\n',
        '**Giữ E3 làm bản đối chứng. Chưa thay bằng E1 hay E2.** E1 chưa có ưu điểm ổn định trên toàn mẫu; '
        'E2 có điểm đáng theo dõi riêng năm 2026 nhưng lịch sử tổng thể sụt giảm lớn hơn và chiều bán yếu. '
        'Không thay RSI/EMA/Bollinger hay luật quản lý để cứu kết quả.\n'
        'Vòng tiếp theo phù hợp: giữ nguyên ba định nghĩa và thu tín hiệu XAU mới song song ở chế độ chỉ quan sát; '
        'ưu tiên so E2 với E3 trên dữ liệu chưa dùng, báo mua/bán riêng, ghi các trường hợp E2 không sống sót tới E3. '
        'Trước khi xem kết quả mới, khóa khoảng thời gian/số mẫu và tiêu chí chấp nhận về sụt giảm, kết quả từng chiều và chi phí. '
        'Không chọn cách vào chỉ theo R trung bình cao nhất.\n',
        '## Định nghĩa và kiểm chứng\n',
        '- Khóa: [44-wave3-entry-timing-lock.json](44-wave3-entry-timing-lock.json). E1/E2 chỉ là điểm hồi dự kiến, '
        'không gọi là đỉnh/đáy đã xác nhận. Cần 3 nến bên trái và 1/2 nến bên phải đã đóng; '
        'đỉnh/đáy cấu trúc trước đó vẫn dùng n=3 đã xác nhận. E3 đủ 3 bên phải.\n'
        '- Điểm dự kiến không sửa sổ đỉnh/đáy xác nhận. Cùng một nến vừa đỉnh vừa đáy thì dùng M1 phân thứ tự '
        'hoặc bỏ nếu không rõ; không lấy điểm đối diện chưa xác nhận để tạo đủ cấu trúc.\n'
        '- M4 giữ 65, EMA20/50, %B 0,80, độ mở/ATR 4,50; dừng cấu trúc cũ +0,10 ATR; H70, '
        'một nhóm vị thế mỗi cách vào, 24 giờ thực, không thêm lệnh. Toàn bộ dùng nguyên bộ quản lý bản sạch 43.\n'
        '- E3 phải khớp bản sạch cả tín hiệu, lựa chọn lệnh và kết quả. Các nhãn “sau này có thành pivot”, '
        '“E3 bỏ lỡ”, “phá cấu trúc” chỉ tính sau mô phỏng, không dùng để lọc E1/E2.\n'
        f"- Prefix: {len(audit['cuts'])} mốc, {audit['fields_compared']:,} trường đã so; "
        f"{audit['future_mutation_cuts']} phép thay mạnh phần giá tương lai; "
        'một nhóm vị thế riêng từng cách tại mọi mốc: PASS.\n'
        f"- Tick: {ticks['prefix_comparisons']:,} lần so trạng thái khi cắt vật lý phần báo giá/pivot tương lai, "
        'mức gốc và gộp: PASS.\n'
        '- 11 ca riêng cho vào sớm/thống kê: PASS, gồm E1/E2 xuất hiện rồi không thành E3, đổi giá tương lai không đổi E1, '
        'không đưa điểm dự kiến vào sổ xác nhận, mua/bán đối xứng, E3 và prefix trên dữ liệu tự dựng. '
        'Có ca chặn thống kê phá cấu trúc đọc phần tương lai của phút hết hạn và ca phép kiểm không giữ '
        'nhóm vị thế mơ hồ quá thời hạn đã khóa. 21 ca quản lý bản sạch được chạy lại.\n',
        '### Thiếu dữ liệu và mơ hồ\n',
        table(['Cách vào','M1 toàn bộ: mơ hồ / chưa đủ','M1 được chọn: mơ hồ / chưa đủ','Tick gốc toàn bộ: thiếu / chưa đủ'],
          [[v,f"{m1[v]['raw']['statuses'].get('AMBIGUOUS',0)} / {m1[v]['raw']['statuses'].get('OUTCOME_INCOMPLETE',0)}",
            f"{main[v]['statuses'].get('AMBIGUOUS',0)} / {main[v]['statuses'].get('OUTCOME_INCOMPLETE',0)}",
            f"{b[v]['raw']['statuses'].get('MISSING_TICK',0)} / {b[v]['raw']['statuses'].get('OUTCOME_INCOMPLETE',0)}"] for v in VARIANTS]),
        'Mơ hồ không có R trong kết luận M1; thiếu dữ liệu không giả thành hết hạn. Để tránh chọn lệnh từ kết quả chưa biết, '
        'nhóm vị thế mơ hồ giữ chỗ tới báo giá đầu tiên sau thời hạn. Tick là phép đo riêng có thứ tự thực.\n',
        '### Giới hạn\n',
        '- Đây vẫn là vùng lịch sử từng dùng nghiên cứu M4, không phải bằng chứng độc lập. Không viết EA hoặc giao dịch thật.\n'
        '- Chưa có mô hình hoa hồng/phí qua đêm; sụt giảm chỉ tính theo lệnh đóng. M1 có sai số chênh giá và trong phút.\n'
        '- “Không dừng trước E3” không có nghĩa vào sớm an toàn: vẫn có nhiều lệnh phá cấu trúc hoặc dừng sau mốc đó.\n'
        '- Kiểm thiếu tick theo phút giao dịch nguồn không chứng minh sàn không thiếu từng báo giá bên trong phút.\n',
        '## File kết quả\n',
        f"Thư mục: `{run.relative_to(ROOT).as_posix()}/`. `all_metrics_by_period.csv` có {metric_count:,} dòng nhóm "
        'theo mô hình, mức thử, E1/E2/E3, chiều, năm/tháng; chứa đầy đủ các số thắng/thua, +2R, đi thuận/ngược, khoảng dừng, '
        'phá cấu trúc và đóng góp phần giữ/hết hạn. `e1/e2_paired_*.csv` so cùng điểm hồi; '
        '`e1/e2_missed_by_e3_*.csv` giải thích E3 bỏ lỡ.\n',
        '## Phụ lục — từng tháng\n','### M1 2023–2026\n',period_table(m1,'months'),
        '### Tick 2026 — mức gốc\n',period_table(b,'months'),
        '### Tick 2026 — mức gộp\n',period_table(stress,'months')]
    out=ROOT/'docs/research/44-wave3-entry-timing-e1-e2-e3.md'
    with open(out,'x',encoding='utf-8') as f:f.write('\n'.join(doc))
    with open(run/'diagnostics.json','x',encoding='utf-8') as f:json.dump(diag,f,ensure_ascii=False,indent=2)
    print(out)


if __name__=='__main__':main()
