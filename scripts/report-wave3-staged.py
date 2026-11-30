"""Render locked staged-entry evidence; report fixed-budget cash R, never retune."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
CONFIGS=('S0','S20','S30','S40','S50')
STRESSES={'base':'Gốc 0 ms','delay100':'Chậm 100 ms','delay250':'Chậm 250 ms','delay500':'Chậm 500 ms',
    'entry002':'Trượt vào 0,02R','entry005':'Trượt vào 0,05R','exit002':'Trượt thoát 0,02R','exit005':'Trượt thoát 0,05R',
    'spread125':'Chênh giá +25%','spread150':'Chênh giá +50%','combined':'Gộp 500 ms + vào/thoát 0,05R + chênh giá 50%'}


def n(v,d=4,sign=False):
    if v is None or v=='':return '—'
    return (f'{float(v):+.{d}f}' if sign else f'{float(v):.{d}f}').replace('.',',')


def pct(v):return '—' if v is None else n(v*100,2)+'%'


def read(path):
    with open(path,encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f,delimiter=';'))


def table(headers,rows):
    return '\n'.join(['| '+' | '.join(headers)+' |','|'+'|'.join('---' for _ in headers)+'|']+
        ['| '+' | '.join(str(x) for x in row)+' |' for row in rows])+'\n'


def totals(report):
    return table(['Cấu hình','Chọn / có kết quả','R/nhóm','Tổng R','Sụt giảm R','Dừng đầu','Đạt +2R','Thêm E3'],
        [[v,f"{x['n']} / {x['resolved']}",n(x['mean_R'],5,True),n(x['sum_R'],2,True),n(x['closed_trade_DD_R'],2),
          pct(x['stop_rate']),pct(x['hit2_rate']),x['added']] for v in CONFIGS for x in [report[v]['one_basket']]])


def sides(report):
    return table(['Cấu hình','Chiều','Có kết quả','R/nhóm','Tổng R','Sụt giảm R','R từ E2','R từ E3'],
        [[v,'Mua' if side=='BUY' else 'Bán',x['resolved'],n(x['mean_R'],5,True),n(x['sum_R'],2,True),n(x['closed_trade_DD_R'],2),
          n(x['e2_sum_R'],2,True),n(x['e3_sum_R'],2,True)] for v in CONFIGS for side in ('BUY','SELL') for x in [report[v]['sides'][side]['all']]])


def periods(report,period):
    return table(['Cấu hình','Kỳ','Có kết quả','R/nhóm','Tổng R','Sụt giảm R','Mua R/nhóm','Bán R/nhóm'],
        [[v,key,x['resolved'],n(x['mean_R'],5,True),n(x['sum_R'],2,True),n(x['closed_trade_DD_R'],2),
          n(report[v]['sides']['BUY'][period][key]['mean_R'],5,True),n(report[v]['sides']['SELL'][period][key]['mean_R'],5,True)]
         for v in CONFIGS for key,x in report[v][period].items()])


def metrics(report):
    return table(['Cấu hình','Đi thuận TB, R','Đi ngược TB, R','R từ E2','R từ E3','Vốn rủi ro TB','R / rủi ro đã cấp','R × giờ','Cải thiện giá vào khi thêm'],
        [[v,n(x['mfe_mean']),n(x['mae_mean']),n(x['e2_sum_R'],2,True),n(x['e3_sum_R'],2,True),
          n(x['mean_funded_risk'],3),n(x['R_per_funded_risk'],5,True),n(x['risk_hours'],1),n(x['avg_entry_improvement'],4)]
         for v in CONFIGS for x in [report[v]['one_basket']]])


def event_table(report):
    codes=('ADD_E3','SKIP_E3_TOO_FAR','E2_FAILED_BEFORE_E3','E3_NEVER_CONFIRMED','SKIP_E3_M4','SKIP_E3_H70_STARTED','SKIP_E3_ANCHOR_CHANGED')
    return table(['Sự kiện',*CONFIGS],[[code]+[report[v]['one_basket']['events'].get(code,0) for v in CONFIGS] for code in codes])


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',type=Path,default=ROOT/'local/wave3-staged-20261002')
    args=parser.parse_args();run=args.run.resolve()
    load=lambda name:json.loads((run/name).read_text(encoding='utf-8'))
    m=load('m1_summary.json');t=load('tick_summary.json');audit=load('audit.json')
    if not audit['passed']:raise RuntimeError('Staged audit not passed')
    m1={v:m[v]['base'] for v in CONFIGS};tick={v:t[v]['base'] for v in CONFIGS};heavy={v:t[v]['combined'] for v in CONFIGS}
    mrows=read(run/'m1_results.csv');trows=read(run/'tick_results.csv')
    # Group by source/scenario/side/year/month with every requested metric preserved.
    expanded=[]
    for model,source in [('M1',m),('TICK2026',t)]:
        for v in CONFIGS:
            for stress,rep in source[v].items():
                for side,sub in [('ALL',rep)]+list(rep['sides'].items()):
                    groups=[('ALL','ALL',sub['one_basket'] if side=='ALL' else sub['all'])]
                    for period in ('years','months'):groups += [(period,k,x) for k,x in sub[period].items()]
                    for period,key,x in groups:
                        z=dict(model=model,variant=v,stress=stress,side=side,period=period,key=key)
                        for k,value in x.items():
                            if isinstance(value,dict):
                                for subkey,val in value.items():z[f'{k}_{subkey}']=val
                            else:z[k]=value
                        expanded.append(z)
    fields=list(dict.fromkeys(k for r in expanded for k in r))
    with open(run/'all_metrics_by_period.csv','x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,delimiter=';');w.writeheader();w.writerows(expanded)
    msel={v:[r for r in mrows if r['variant']==v and r['selected']=='1'] for v in CONFIGS}
    tsel={v:[r for r in trows if r['variant']==v and r['stress']=='base' and r['selected']=='1'] for v in CONFIGS}
    paired=[];mismatch={}
    for v in CONFIGS:
        ma={(r['start_stage'],r['setup_id']):r for r in mrows if r['variant']==v and r['year']=='2026'}
        ta={(r['start_stage'],r['setup_id']):r for r in trows if r['variant']==v and r['stress']=='base'}
        q=[]
        for key,a in ma.items():
            b=ta.get(key)
            if not b:continue
            row=dict(variant=v,start_stage=key[0],setup_id=key[1],m1_R=a['R'],tick_R=b['R'],
                delta_R=float(b['R'])-float(a['R']) if a['R']!='' and b['R']!='' else '',
                m1_status=a['status'],tick_status=b['status'],m1_selected=a['selected'],tick_selected=b['selected'],
                m1_added=a['added'],tick_added=b['added'])
            q.append(row);paired.append(row)
        common=[r for r in q if r['m1_selected']=='1' and r['tick_selected']=='1' and r['delta_R']!='']
        mismatch[v]=dict(common_selected=len(common),m1_mean=float(np.mean([float(x['m1_R']) for x in common])) if common else None,
            tick_mean=float(np.mean([float(x['tick_R']) for x in common])) if common else None,
            changed_selection=sum(x['m1_selected']!=x['tick_selected'] for x in q),
            changed_add=sum(x['m1_added']!=x['tick_added'] for x in q),
            selected_delta_gt001=sum(abs(x['delta_R'])>.01 for x in common),
            max_delta=max((abs(x['delta_R']) for x in common),default=0))
    with open(run/'m1_vs_tick.csv','x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(paired[0]),delimiter=';');w.writeheader();w.writerows(paired)
    ranked=[]
    for v in CONFIGS:
        r=m1[v];year_means=[x['mean_R'] for x in r['years'].values() if x['resolved']]
        ranked.append(dict(variant=v,positive_years=sum(x>0 for x in year_means),worst_year=min(year_means),
            year_std=float(np.std(year_means)),buy_R=r['sides']['BUY']['all']['mean_R'],sell_R=r['sides']['SELL']['all']['mean_R'],
            mean_R=r['one_basket']['mean_R'],dd=r['one_basket']['closed_trade_DD_R']))
    base_dd=m1['S0']['one_basket']['closed_trade_DD_R']
    doc=['# Wave3 — vào từng phần E2 → E3\n',
        'Ngày: 02/10/2026. Trạng thái: **RESEARCH_ONLY — chưa thay S0/E3, không thay MASTER SPEC**.\n',
        'Dữ liệu: cùng nguồn M1 2023–29/09/2026 và Bid/Ask tick thật 2026 của các báo cáo 43–44. '
        'Không dùng dữ liệu mới ngoài giai đoạn này, không sửa M4 sau kết quả.\n',
        '## Trả lời A–E\n',
        '**A. Vào từng phần có cải thiện S0 thật không?** Chưa. Cả S20–S50 đều thấp hơn S0 về tổng R và R/nhóm '
        'trên M1 2023–2026 lẫn tick 2026, đồng thời sụt giảm lớn hơn.\n'
        '**B. Giá vào tốt hơn hay chỉ thêm mức tham gia?** Giá bình quân khi thêm E3 tốt hơn có thật, '
        'nhưng chỉ khoảng 0,25–0,59 đơn vị giá trên M1. Trên nhóm cùng điểm hồi, có chút cải thiện, '
        'song các nhóm chỉ vào E2 và việc chiếm nhóm vị thế làm mất cơ hội S0 khác. '
        'Ngay cả khi chia tổng R cho tổng rủi ro đã cấp, S20–S50 vẫn thấp hơn S0; '
        'không thể giải thích toàn bộ sự kém đi bằng việc dùng ít vốn hơn.\n'
        '**C. Sụt giảm tăng có đáng không?** Chưa thấy đánh đổi tốt: sụt giảm tăng trong khi tổng R giảm. '
        'Ở mức thử gộp, sụt giảm tick tăng từ 8,29R của S0 lên khoảng 14,71–16,75R.\n'
        '**D. Cấu hình nào ổn định theo năm?** S0 tiếp tục là đối chứng mạnh hơn. Trong bốn cấu hình chia phần, '
        'S20 là phương án thận trọng nhất theo số năm dương và mức sụt giảm: dương 4/4 năm, '
        'còn S30–S50 âm năm 2023. S20 vẫn chưa vượt S0; không gọi nó là cấu hình thắng.\n'
        '**E. Khi thử chi phí nặng còn lợi thế không?** Chưa có bằng chứng bền. S20 chỉ còn khoảng +0,01981R/nhóm; '
        'S30–S50 còn +0,00300 đến +0,00416R/nhóm. Mua âm ở cả bốn cấu hình. '
        'Bỏ 5 lệnh tốt nhất ở mức gộp thì cả bốn đều âm.\n'
        '**Khuyến nghị:** giữ S0. Không tăng tỷ trọng E2, không nới mốc 0,5R hoặc sửa M4 để cứu kết quả. '
        'Nếu nghiên cứu tiếp, chỉ quan sát S20 song song S0 trên dữ liệu mới và khóa tiêu chí đánh giá trước; '
        'chưa đủ lý do đưa cách vào từng phần thành luật chính.\n',
        '## Định nghĩa đã khóa\n',
        '- S0: 100% rủi ro tại E3. S20/S30/S40/S50: 20/30/40/50% tại E2; phần còn lại chỉ thêm khi E3 '
        'cùng điểm hồi, cùng cấu trúc cũ xác nhận và đạt M4. E2 không được biết trước E3 có thành công hay không.\n'
        '- Hai lựa chọn đã được chủ dự án xác nhận trước phép đo: bỏ thêm khi giá E3 xấu hơn E2 quá '
        '**0,5 lần khoảng E2 → dừng lỗ**; nếu trước đó không vào E2 và đang rảnh, E3 đạt vẫn được vào đủ 100%.\n'
        '- Nhóm đã vào E2 giữ dừng cấu trúc E2, không thay bằng dừng tính ở E3. Hết hạn 24 giờ thực từ lần khớp đầu, '
        'không đặt lại đồng hồ khi thêm. Một nhóm vị thế cho cả mua/bán; không tăng phần tiếp theo để gỡ.\n'
        '- Khối lượng mỗi phần = phần rủi ro được cấp / khoảng giá vào thực tới dừng gốc chung. '
        'Tổng lỗ **dự kiến tại dừng gốc** tối đa 1R; không cấp lại rủi ro nhờ lợi nhuận tạm thời. '
        'Giá nhảy qua dừng hoặc trượt lúc thoát có thể lỗ hơn 1R, được báo nguyên giá thực, không cắt số.\n'
        '- H70 áp dụng cho một nhóm: giá bình quân theo khối lượng, chốt 70% của mỗi phần tại +2 lần rủi ro đã cấp; '
        'giữ 30% theo đỉnh/đáy n=3. Nếu chỉ vào 0,30R tại E2, mức +2 tương ứng lợi nhuận chưa chốt 0,60R ngân sách. '
        'Không ép kiếm 2R trên phần vốn chưa hề vào. Không thêm sau khi H70 đã chốt phần.\n'
        '- 1R trong mọi bảng là **toàn bộ ngân sách rủi ro nhóm**. S30 chỉ vào E2 rồi dừng đúng mức = −0,30R. '
        'Không chuẩn hóa mọi lệnh thua nhỏ thành −1R.\n'
        '- Bản khóa: [45-wave3-staged-entry-lock.json](45-wave3-staged-entry-lock.json). '
        'Family B, M4 65/20–50/0,80/4,50, dừng đệm 0,10 ATR và cách giữ phần còn lại giữ nguyên.\n',
        '## 1. M1 — ước lượng lịch sử\n',totals(m1),sides(m1),periods(m1,'years'),
        'Số mua/bán là các phần của cùng danh sách một nhóm vị thế, không phải giả định chạy hai tài khoản độc lập. '
        'Sụt giảm tính theo R của lệnh đã đóng. M1 và tick luôn tách phép đo.\n',
        '### Đóng góp từng phần và mức vốn thực sự tham gia\n',metrics(m1),
        'E2_R + E3_R bằng tổng R trên từng nhóm. “R / rủi ro đã cấp” = tổng R chia tổng phần rủi ro đã cấp, '
        'chỉ để so hiệu quả sử dụng ngân sách, không phải tăng khối lượng để bù phần chưa vào. '
        '“R × giờ” cộng rủi ro đã cấp còn mở theo thời gian; chỉ tiêu này tách thời gian giữ và mức tham gia thị trường.\n'
        'Mức đi thuận/ngược (MFE/MAE) ở đây đo tổng lời/lỗ đã chốt + phần còn mở theo ngân sách 1R. '
        'Nó khác mức giá đi xa quy đổi theo khoảng dừng trong báo cáo 44, nhất là sau chốt 70%.\n',
        '### Nhật ký thêm/bỏ thêm\n',event_table(m1),
        '`E3_NEVER_CONFIRMED` chỉ ghi sau khi có đủ dữ liệu để biết E3 không thành cấu trúc; '
        'nếu cấu trúc có nhưng M4 không đạt thì ghi `SKIP_E3_M4`. Nhật ký này không được dùng ngược để chọn E2.\n',
        '## 2. Tick thật 2026\n',totals(tick),sides(tick),metrics(tick),event_table(tick),
        '### So M1 và tick trên các nhóm cùng được chọn\n',
        table(['Cấu hình','Cặp cùng chọn','M1 R/nhóm','Tick R/nhóm','Đổi lựa chọn','Đổi thêm E3','Cặp lệch >0,01R','Chênh lớn nhất'],
            [[v,x['common_selected'],n(x['m1_mean'],5,True),n(x['tick_mean'],5,True),x['changed_selection'],x['changed_add'],
              x['selected_delta_gt001'],n(x['max_delta'],5)] for v,x in mismatch.items()]),
        'Chi tiết từng nhóm lưu tại `m1_vs_tick.csv`. Giá mua vào Ask/thoát Bid, bán vào Bid/thoát Ask; '
        'độ trễ áp dụng riêng cho E2 và E3. Thiếu tick không thay bằng nến.\n',
        'Trường hợp bán E2 ngày 11/09/2026: M1 không biết thứ tự dừng/chốt; tick xác định dừng trước. '
        'S20 chỉ có phần E2 nên lỗ −0,20598R ngân sách. Tick xác định được giờ đóng nên nhận thêm '
        'một nhóm E2 mua sau đó, lỗ −0,10675R; M1 giữ chỗ bảo thủ nên không nhận nhóm này. '
        'Vì vậy S20–S50 có 178 lần chọn trên M1, trong đó 177 có kết quả năm 2026, so với 179 trên tick.\n',
        '## 3. Thử chậm, trượt giá và chênh giá\n',
        table(['Cấu hình','Mức thử','Có kết quả','R/nhóm','Tổng R','Sụt giảm R','Mua R','Bán R'],
            [[v,label,x['one_basket']['resolved'],n(x['one_basket']['mean_R'],5,True),n(x['one_basket']['sum_R'],2,True),
              n(x['one_basket']['closed_trade_DD_R'],2),n(x['sides']['BUY']['all']['mean_R'],5,True),n(x['sides']['SELL']['all']['mean_R'],5,True)]
             for v in CONFIGS for key,label in STRESSES.items() for x in [t[v][key]]]),
        'Các mức thử giữ nguyên báo cáo 44: 0/100/250/500 ms; trượt vào/thoát 0,02R và 0,05R; '
        'chênh giá tăng 25%/50%; mức gộp = 500 ms + vào 0,05R + thoát 0,05R + chênh giá tăng 50%. '
        'Trượt thoát tính trên khoảng dừng bình quân hiện có, phân chi phí theo khối lượng từng phần. '
        'Đây là giả định thử bất lợi đã khóa, không khẳng định sàn luôn trượt bằng các mức đó.\n',
        '### Mức gộp: tách mua/bán và lệnh lớn\n',sides(heavy),
        table(['Cấu hình','R/nhóm mức gộp','Bỏ 5 nhóm tốt nhất','Bỏ 1% tốt nhất'],
            [[v,n(heavy[v]['one_basket']['mean_R'],5,True),n(heavy[v]['one_basket']['without_best5'],5,True),
              n(heavy[v]['one_basket']['without_top1pct'],5,True)] for v in CONFIGS]),
        '## 4. Giá vào tốt hơn hay thêm mức tham gia thị trường?\n',
        table(['Cấu hình','Nhóm trùng S0','R staged trên nhóm trùng','R S0 trên nhóm trùng','Cặp đã thêm E3','Chênh R TB trên cặp thêm','Nhóm riêng: N / R','S0 bị bỏ: N / R'],
            [[v,x['common'],n(x['staged_common_R'],2,True),n(x['S0_common_R'],2,True),x['added_common'],n(x['delta_R_added_common'],5,True),
              f"{x['extra']} / {n(x['extra_R'],2,True)}",f"{x['missed_S0']} / {n(x['missed_S0_R'],2,True)}"] for v,x in m['paired'].items()]),
        'Cặp đã thêm đủ có cùng trần 1R; giá bình quân tốt hơn được đo trực tiếp so với giá thực thêm tại E3. '
        'Tuy nhiên tổng kết quả còn chịu ảnh hưởng bởi nhóm chỉ vào E2, đệm ATR E2 thay E3, thời hạn từ E2 '
        'và việc chiếm nhóm vị thế. Vì vậy không quy toàn bộ chênh lợi nhuận cho giá vào. '
        'Bảng cặp chỉ dùng phân tích sau lệnh, không được chọn E2 bằng việc biết trước E3 sẽ thành công.\n',
        '### Cặp tương ứng trên tick 2026\n',
        table(['Cấu hình','Nhóm trùng S0','R staged trên nhóm trùng','R S0 trên nhóm trùng','Cặp đã thêm E3','Chênh R TB trên cặp thêm','S0 bị bỏ: N / R'],
            [[v,x['common'],n(x['staged_common_R'],2,True),n(x['S0_common_R'],2,True),x['added_common'],
              n(x['delta_R_added_common'],5,True),f"{x['missed_S0']} / {n(x['missed_S0_R'],2,True)}"] for v,x in t['paired'].items()]),
        '### Độ ổn định và ảnh hưởng lệnh lớn\n',
        table(['Cấu hình','Năm dương / 4','Năm thấp nhất R/nhóm','Độ lệch R giữa năm','Sụt giảm tăng so S0','Bỏ 5 lệnh tốt nhất: R/nhóm','Bỏ 1% tốt nhất: R/nhóm'],
            [[x['variant'],f"{x['positive_years']} / 4",n(x['worst_year'],5,True),n(x['year_std'],5),
              pct(x['dd']/base_dd-1),
              n(m1[x['variant']]['one_basket']['without_best5'],5,True),n(m1[x['variant']]['one_basket']['without_top1pct'],5,True)] for x in ranked]),
        'Không chọn cấu hình theo mỗi R trung bình. Phải đọc cùng chiều mua/bán, năm kém nhất, sụt giảm, '
        'số mẫu, mức vốn đã cấp và độ nhạy khi tăng chi phí. Các cấu hình cùng dùng một giai đoạn lịch sử; '
        'so sánh này không phải kiểm chứng độc lập.\n',
        '## 5. Kiểm chứng và giới hạn\n',
        f"- S0 khớp E3 đã khóa: {m['S0_exact_rows']} kết quả M1 và {t['S0_exact_rows']} kết quả tick × mức thử.\n"
        f"- Kiểm trạng thái M1 tại {audit['m1_state_prefixes']} lần cắt; kiểm một nhóm vị thế {audit['portfolio_prefixes']} mốc × cấu hình.\n"
        f"- Tick kiểm {t['prefix_state_checks']} lần cắt vật lý báo giá/đỉnh đáy tương lai trước điểm thêm.\n"
        '- 17 ca tự kiểm cách vào từng phần đạt; chạy lại các ca của bộ quản lý H70 để xác nhận cách đóng cũ giữ nguyên.\n'
        '- Các ca tự dựng kiểm phân bổ rủi ro, giá bình quân theo khối lượng, tổng đóng góp từng phần, '
        'hết hạn, không thêm sau chốt phần, E3 không thành công, mua/bán đối xứng, giá nhảy và mơ hồ.\n',
        table(['Cấu hình','M1 mơ hồ / chưa đủ','Tick gốc thiếu / chưa đủ','Rủi ro dự kiến lớn nhất','Lỗ thực >1R: M1 / tick'],
            [[v,f"{m1[v]['one_basket']['statuses'].get('AMBIGUOUS',0)} / {m1[v]['one_basket']['statuses'].get('OUTCOME_INCOMPLETE',0)}",
              f"{tick[v]['one_basket']['statuses'].get('MISSING_TICK',0)} / {tick[v]['one_basket']['statuses'].get('OUTCOME_INCOMPLETE',0)}",
              n(m1[v]['one_basket']['max_planned_risk'],4),f"{m1[v]['one_basket']['gap_loss_over_1R']} / {tick[v]['one_basket']['gap_loss_over_1R']}"] for v in CONFIGS]),
        'Mơ hồ/thiếu dữ liệu không có R trong trung bình chính. Lỗ hơn ngân sách do giá nhảy/trượt không phải tự tăng khối lượng; '
        'không sửa kết quả đó về −1R. Chưa có mô hình hoa hồng và phí qua đêm; M1 chỉ là ước lượng trong phút. '
        'Sụt giảm hiện tính theo nhóm đã đóng, chưa phải vốn theo từng tick.\n',
        '## 6. Kết quả theo tháng\n','### M1\n',periods(m1,'months'),
        '### Tick gốc\n',periods(tick,'months'),'### Tick mức gộp\n',periods(heavy,'months'),
        '## File và cách chạy\n',
        f"Thư mục `{run.relative_to(ROOT).as_posix()}/`: kết quả từng nhóm, nhật ký thêm/bỏ thêm, "
        'bảng cặp S0, `all_metrics_by_period.csv` theo năm/tháng/chiều/mức thử. '
        'Lệnh chạy tại `scripts/TOOLS.md`. Giữ MASTER SPEC và các bản nghiên cứu trước nguyên trạng.\n']
    report=ROOT/'docs/research/45-wave3-staged-entry-e2-e3.md'
    with open(report,'x',encoding='utf-8') as f:f.write('\n'.join(doc).replace('\n**','\n\n**'))
    with open(run/'report_diagnostics.json','x',encoding='utf-8') as f:
        json.dump(dict(mismatch=mismatch,stability=ranked,metrics_rows=len(expanded)),f,ensure_ascii=False,indent=2)
    print(report)


if __name__=='__main__':main()
