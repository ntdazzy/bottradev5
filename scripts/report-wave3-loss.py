"""Evidence-backed loss diagnosis. No production rules or filters are generated."""
import argparse
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sp=importlib.util.spec_from_file_location('loss_analysis',ROOT/'scripts/analyze-wave3-loss.py')
A=importlib.util.module_from_spec(sp);sp.loader.exec_module(A)
LABELS={'nearest_R':'Cản gần nhất / R','M15_distance_R':'Cản M15 / R','M30_distance_R':'Cản M30 / R','H1_distance_R':'Cản H1 / R','H4_distance_R':'Cản H4 / R',
    'break_extension_ATR':'Phần vượt đỉnh/đáy cũ / ATR','break_body_ratio':'Tỷ lệ thân nến phá','break_forward_wick_ratio':'Tỷ lệ râu phía phá',
    'break_tick_volume_ratio':'Số báo giá nến phá / 20 nến trước','pullback_impulse_fraction':'Độ hồi / toàn nhịp đẩy',
    'pullback_extension_fraction':'Độ hồi / phần vượt đỉnh/đáy cũ','pullback_bars':'Số nến M5 hồi',
    'entry_bounce_ATR':'Giá từ điểm hồi tới lúc vào / ATR','entry_bounce_pullback_fraction':'Giá chạy lại / độ hồi',
    'risk_ATR':'Khoảng dừng / ATR','ATR_rank':'Thứ hạng dao động so 2.000 nến trước',
    'session':'Giờ phiên','break_closed_outside':'Nến phá đóng ngoài mức cũ','entry_beyond_opposite':'Điểm vào đã vượt đỉnh/đáy đối diện',
    'nearest_age_hours':'Tuổi cản từ lúc xác nhận, giờ','nearest_touches':'Số đợt chạm cản đã biết','break_bars':'Số nến M5 tới lần phá'}
SESSIONS={'ASIA':'Á','LONDON':'London riêng','NEW_YORK':'New York riêng','OVERLAP':'London–New York trùng','ROLLOVER':'Giờ đổi ngày','OTHER':'Giờ khác'}
COMPONENTS={'partial_R':'Chốt 70% tại +2R','runner_R':'Phần giữ 30%',
            'nonpartial_stop_R':'Dừng trước +2R','nonpartial_timeout_R':'Hết hạn khi chưa +2R'}


def group_name(value):
    if value in SESSIONS:return SESSIONS[value]
    words={'NONE':'Không có cản đã biết','MISSING':'Thiếu dữ liệu','NON_STANDARD_STRUCTURE':'Cấu trúc khác cách đo chuẩn',
           'YES':'Có','NO':'Không'}
    if value in words:return words[value]
    value=value.replace('0.333333','1/3').replace('0.666667','2/3')
    if '..<' in value:
        a,b=value.split('..<');return a.replace('.',',')+' đến dưới '+b.replace('.',',')
    if value.startswith('>='):return 'Từ '+value[2:].replace('.',',')+' trở lên'
    if value.startswith('<'):return 'Dưới '+value[1:].replace('.',',')
    return value


def n(x,places=4,sign=False):
    if x is None or x=='':return '—'
    return (f'{float(x):+.{places}f}' if sign else f'{float(x):.{places}f}').replace('.',',')


def pct(x):return '—' if x is None else n(float(x)*100,2)+'%'


def table(headers,rows):
    return '\n'.join(['| '+' | '.join(headers)+' |','|'+'|'.join('---' for _ in headers)+'|']+
        ['| '+' | '.join(str(x).replace('|',' / ') for x in row)+' |' for row in rows])+'\n'


def row_stats(label,s):
    return [label,s['n'],n(s['mean_R'],5,True),n(s['sum_R'],2,True),pct(s['stop_rate']),n(s['DD_R'],2)]


def stats_table(rows,show_dd=True):
    values=[row_stats(label,s) for label,s in rows]
    if not show_dd:
        for row in values:row[-1]='—'
    return table(['Nhóm','N','R/lệnh','Tổng R','Dừng đầu','Sụt giảm R'],values)


def feature_table(analysis,key):
    rows=[r for r in analysis['M1']['contrasts'] if r['feature']==key]
    return table(['Chiều','Nhóm','N','R/lệnh','Dừng đầu','Sụt giảm R'],
        [['Mua' if r['side']=='BUY' else 'Bán',group_name(r['group']),r['n'],n(r['mean_R'],5,True),pct(r['stop_rate']),n(r['DD_R'],2)] for r in rows])


def top_table(rows):
    return table(['Chiều','Đặc điểm / nhóm','N / đối chiếu','R/lệnh nhóm / đối chiếu','Dừng nhóm / đối chiếu','Sụt giảm nhóm','Chênh R đã cân theo năm','Năm kém hơn','Khoảng mô tả 95%'],
        [['Mua' if r['side']=='BUY' else 'Bán',LABELS[r['feature']]+' — '+group_name(r['group']),
          f"{r['n']} / {r['rest_n']}",f"{n(r['mean_R'],4,True)} / {n(r['rest_R'],4,True)}",f"{pct(r['stop_rate'])} / {pct(r['rest_stop_rate'])}",
          n(r['DD_R'],2),n(r['adjusted_delta'],4,True),f"{r['negative_years']} / {r['supported_years']}",
          f"{n(r['ci_low'],4,True)} đến {n(r['ci_high'],4,True)}"] for r in rows])


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',type=Path,default=ROOT/'local/wave3-loss-20261003')
    args=parser.parse_args();p=args.run.resolve()
    load=lambda name:json.loads((p/name).read_text(encoding='utf-8'))
    data=load('analysis.json');audit=load('feature_audit.json');tick=load('tick_validation.json');tz=load('timezone_validation.json')
    if not audit['passed'] or not tick['passed'] or not tz['passed']:raise RuntimeError('Required evidence has not passed')
    m=data['M1']['summary'];t=data['TICK2026']['summary'];rows=A.join(A.read(p/'features_m1.csv'),A.read(p/'outcomes_m1.csv'))
    tickrows=A.join(A.read(p/'features_tick.csv'),A.read(p/'outcomes_tick.csv'))
    reproducible={}
    compare=ROOT/'local/wave3-loss-20261003-reproduce'
    for filename in ('features_m1.csv','outcomes_m1.csv','entry_specs.csv','baseline_selected.csv'):
        a=hashlib.sha256((p/filename).read_bytes()).hexdigest();b=hashlib.sha256((compare/filename).read_bytes()).hexdigest()
        if a!=b:raise AssertionError(('Independent rerun differs',filename))
        reproducible[filename]=a
    candidates=sorted(data['M1']['top']['BUY']+data['M1']['top']['SELL'],key=lambda r:r['adjusted_delta'])
    top=[];seen=set()
    for r in candidates:
        if r['family'] in seen:continue
        seen.add(r['family']);top.append(r)
        if len(top)==5:break
    # Descriptive profiles never introduce new trading thresholds.
    profiles=[]
    keys=('nearest_price','nearest_ATR','nearest_R','nearest_age_hours','nearest_touches',
          'break_extension_ATR','break_body_ratio','break_forward_wick_ratio','break_tick_volume_ratio','break_bars',
          'pullback_impulse_fraction','pullback_extension_fraction','pullback_bars','pullback_slope_ATR','entry_bounce_ATR','risk_ATR')
    for side in ('BUY','SELL'):
        for kind in ('WIN','LOSS'):
            a=[r for r in rows if r['side']==side and r['pnl_label']==kind]
            for key in keys:
                values=[A.num(r,key) for r in a if A.num(r,key) is not None]
                profiles.append(dict(side=side,pnl=kind,feature=key,n=len(values),missing=len(a)-len(values),
                    median=float(np.median(values)) if values else None,mean=float(np.mean(values)) if values else None))
    A.write(p/'winner_loser_profiles.csv',profiles)
    distributions=A.read(p/'feature_distributions.csv')
    def med(key,year):
        return next(r['median'] for r in distributions if r['side']=='ALL' and r['pnl']=='ALL' and r['feature']==key and r['year']==year)
    components=('partial_R','runner_R','nonpartial_stop_R','nonpartial_timeout_R')
    contribution_gap={key:m['years']['2024'][key]/m['years']['2024']['n']-m['years']['2023'][key]/m['years']['2023']['n'] for key in components}
    side_gap={key:m['sides']['BUY']['all'][key]/m['sides']['BUY']['all']['n']-m['sides']['SELL']['all'][key]/m['sides']['SELL']['all']['n'] for key in components}
    paths=data['M1']['loss_paths'];tickpaths=data['TICK2026']['loss_paths']
    runner_total_delta=sum(m['runner'][s]['delta_from_full_2R'] for s in ('BUY','SELL'))
    unknown=sum(int(r['exit_minute_order_unknown']) for r in rows)
    profiles_table=lambda features:table(['Đặc điểm','Chiều','Thắng: N / trung vị','Thua: N / trung vị'],
        [[LABELS.get(key,key),'Mua' if side=='BUY' else 'Bán',
          f"{next(x['n'] for x in profiles if x['feature']==key and x['side']==side and x['pnl']=='WIN')} / {n(next(x['median'] for x in profiles if x['feature']==key and x['side']==side and x['pnl']=='WIN'))}",
          f"{next(x['n'] for x in profiles if x['feature']==key and x['side']==side and x['pnl']=='LOSS')} / {n(next(x['median'] for x in profiles if x['feature']==key and x['side']==side and x['pnl']=='LOSS'))}"]
         for key in features for side in ('BUY','SELL')])
    doc=['# Wave3 — phân tích nguyên nhân lệnh E3 thua\n',
        'Ngày: 03/10/2026. **DIAGNOSTIC_ONLY — E3/S0 giữ nguyên. Chưa tối ưu, chưa đổi MASTER SPEC.**\n',
        'Đã chạy lại đúng 685 lệnh E3 được chọn từ 2023 đến 29/09/2026. Tick 2026 kiểm đúng 140 lệnh tương ứng. '
        'Các bảng dưới đây nói về liên hệ trong mẫu đã nghiên cứu; không chứng minh đặc điểm đó gây ra thua lỗ.\n',
        '## Kết quả gốc và cách đọc\n',
        stats_table([('M1 toàn bộ',m['all']),('M1 mua',m['sides']['BUY']['all']),('M1 bán',m['sides']['SELL']['all']),
                     ('Tick 2026',t['all']),('Tick 2026 mua',t['sides']['BUY']['all']),('Tick 2026 bán',t['sides']['SELL']['all'])]),
        'Dừng đầu = dừng trước khi chốt 70%. Sụt giảm tính trên chuỗi R đã đóng trong từng nhóm, '
        'không phải sụt giảm vốn của tài khoản khi lệnh còn mở. Nhóm lọc sau kết quả, như chỉ lệnh thua, '
        'không đại diện một danh sách giao dịch có thể chọn trước.\n',
        '### Thắng/thua và kiểu thoát là hai cách phân loại khác nhau\n',
        stats_table([(k,v) for k,v in m['pnl_labels'].items()]+[(k,v) for k,v in m['exit_types'].items()],show_dd=False),
        '`WIN/LOSS` dựa kết quả cuối; `TIMEOUT`, `RUNNER_EXIT`, `GAP_STOP` dựa cách đóng. '
        'Không cộng các nhóm này với nhau. `GAP_STOP` có một lệnh vẫn lời vì dừng đã được nâng sau chốt phần.\n',
        '## A. Năm liên hệ nổi bật nhất cần xem xét\n',
        'Chưa có năm nguyên nhân đã được chứng minh. Bảng chọn năm nhóm đặc điểm khác nhau có chênh R bất lợi lớn nhất '
        'sau khi so trong từng năm và cùng chiều, với ít nhất 25 lệnh ở cả nhóm và đối chiếu. '
        'Toàn bộ các nhóm đã khóa, kể cả nhóm không ủng hộ giả thuyết, được lưu ở CSV và phụ lục.\n',top_table(top),
        'Khoảng 95% lấy mẫu lại theo ngày vào, riêng từng năm, 2.000 lần. Đây là khoảng mô tả, '
        'chưa điều chỉnh cho việc đã xem nhiều đặc điểm và chưa kiểm trên dữ liệu độc lập. '
        'Khoảng chứa 0 nghĩa là dữ liệu vẫn phù hợp với việc không có chênh lệch ổn định. '
        'Không biến các ô xấu thành điều kiện loại lệnh.\n',
        '## B. Mua riêng\n',
        stats_table([(year,x) for year,x in m['sides']['BUY']['years'].items()]),
        'Mua lời +74,14R trên 371 lệnh. Các điểm cần nghiên cứu là nhóm số báo giá nến phá chỉ quanh mức thường, '
        'mức hồi 0,5–1 lần phần vượt đỉnh cũ, và giờ New York riêng. '
        'Không gọi toàn bộ chúng là tín hiệu xấu: một số nhóm vẫn dương, chỉ thấp hơn nhóm còn lại. '
        'Năm 2026 mua yếu đi dù các năm 2024–2025 tốt; không lấy tổng nhiều năm che năm gần nhất.\n',
        top_table(data['M1']['top']['BUY']),
        '## C. Bán riêng\n',
        stats_table([(year,x) for year,x in m['sides']['SELL']['years'].items()]),
        'Bán chỉ lời +11,18R trên 314 lệnh; 2025 âm −11,51R. Tỷ lệ dừng đầu toàn kỳ chỉ cao hơn mua '
        'khoảng 1,65 điểm phần trăm, nhưng bán ít đạt +2R hơn và các lệnh chưa chốt phần kiếm được ít hơn khi hết hạn. '
        'Năm 2026 bán tốt hơn mua; chưa có cơ sở tắt bán theo kết quả gộp.\n',
        table(['Phần chênh mua − bán','R/lệnh đóng góp vào chênh lệch'],[[COMPONENTS[k],n(v,5,True)] for k,v in side_gap.items()]),
        'Đây là phân rã số học, không phải lời giải thích thị trường gây ra khác biệt đó. '
        'Nhóm bán phá mức cũ 1–2 ATR kém hơn phần còn lại ở cả bốn năm, nhưng khoảng mô tả còn chứa 0; '
        'cản 1–2R và giờ London cũng chỉ là liên hệ yếu, chưa đủ độc lập.\n',top_table(data['M1']['top']['SELL']),
        '## D. Vì sao năm 2023 gần hòa\n',
        table(['Năm','N','R/lệnh','Dừng đầu','Đạt +2R','Hết hạn','70%: R/lệnh','30%: R/lệnh','Dừng trước +2R: R/lệnh','Hết hạn chưa +2R: R/lệnh'],
            [[y,x['n'],n(x['mean_R'],5,True),pct(x['stop_rate']),pct(x['hit2_rate']),pct(x['timeout_rate']),
              *[n(x[k]/x['n'],5,True) for k in components]] for y,x in m['years'].items()]),
        '2023 có 103/190 lệnh dừng đầu và chỉ 42/190 lệnh đạt +2R. So với 2024, phần chênh hiệu quả '
        '+0,19714R/lệnh chủ yếu gồm khoảng +0,11117R từ ít dừng hơn và +0,07727R từ phần chốt 70% nhiều hơn. '
        'Phần giữ 30% và phần hết hạn chưa +2R chỉ giải thích phần chênh nhỏ còn lại.\n',
        table(['Chênh 2024 − 2023','R/lệnh'],[[COMPONENTS[k],n(v,5,True)] for k,v in contribution_gap.items()]),
        table(['Đặc điểm trung vị','2023','2024','2025','2026'],
            [[label]+[n(med(key,y),5) for y in ('2023','2024','2025','2026')] for key,label in
             [('ATR','ATR theo giá'),('ATR_pct','ATR / giá, %'),('BB_width_ATR','Độ mở Bollinger / ATR'),
              ('break_extension_ATR','Phần vượt cấu trúc / ATR'),('pullback_impulse_fraction','Độ hồi / toàn nhịp đẩy'),
              ('pullback_extension_fraction','Độ hồi / phần vượt cấu trúc'),('entry_bounce_ATR','Giá chạy lại tới điểm vào / ATR'),
              ('risk_ATR','Khoảng dừng / ATR'),('nearest_R','Cản gần nhất / R, khi có cản')]]),
        '2023 có dao động tuyệt đối và theo % giá thấp hơn; điểm vào xa điểm hồi hơn tính theo ATR. '
        'Nhưng độ mở Bollinger/ATR và phần phá cấu trúc không thấp hơn các năm sau, '
        'cản gần nhất cũng không gần hơn. Vì vậy chưa thể kết luận “2023 thua vì thiếu lực phá hoặc cản quá gần”.\n',
        table(['Năm','R/lệnh thực','R/lệnh nếu giữ tỷ trọng mua/bán chung'],
            [[y,n(m['years'][y]['mean_R'],5,True),n(v,5,True)] for y,v in data['side_mix_standardized_years'].items()]),
        'Điều chỉnh tỷ trọng mua/bán chỉ nâng 2023 từ +0,00841 lên +0,01406R/lệnh. '
        'Khác biệt tỷ trọng hai chiều không đủ giải thích mức gần hòa.\n',
        '## E. Điểm vào có phải vấn đề chính không?\n',
        'Chưa có bằng chứng đủ mạnh. Điểm vào đã chạy lại từ đáy/đỉnh hồi ít nhất 2 ATR chiếm đa số, '
        'nhưng nhóm này vẫn dương; bán thậm chí có R/lệnh cao hơn nhóm chạy lại 1–2 ATR. '
        'Không có quan hệ đơn giản “càng xa điểm hồi càng thua” trong các nhóm đã khóa.\n',feature_table(data,'entry_bounce_ATR'),
        feature_table(data,'entry_bounce_pullback_fraction'),
        'Báo cáo 44 đã cho thấy vào sớm hơn không tự cải thiện toàn bộ danh sách lệnh. '
        'Vòng 46 chỉ đo, không dùng kết quả này để dịch E3 về trước.\n',
        '## F. Dừng lỗ có phải vấn đề chính không?\n',
        '332 lệnh dừng đầu làm mất −332,85R; đó là nơi lỗ được ghi nhận, chưa chứng minh vị trí dừng sai. '
        'Mua có khoảng dừng từ 8 ATR trở lên lại tốt hơn nhóm 3–5 ATR trong mẫu; bán không có cùng quan hệ. '
        'Các nhóm dưới 3 ATR chỉ có 4 lệnh mua và 2 lệnh bán, không đủ kết luận.\n',feature_table(data,'risk_ATR'),
        'Không nới hoặc siết dừng lỗ. Cần phép kiểm riêng trên dữ liệu mới mới phân biệt được '
        'cấu trúc yếu với mức dừng đặt sai; nghiên cứu này chưa làm phép đổi dừng đó.\n',
        '## G. Lệnh đã lời rồi quay lại thua; phần giữ 30%\n',
        table(['Chiều','Lệnh cuối thua','Mốc từng đạt','Chắc chắn đạt','Có thể đạt','Tỷ lệ chắc chắn','R/lệnh nhóm đó','Dừng đầu nhóm đó','Sụt giảm R nhóm đó'],
            [['Mua' if r['side']=='BUY' else 'Bán' if r['side']=='SELL' else 'Gộp',r['losses'],n(r['threshold_R'],2),
              r['definite'],r['possible'],pct(r['fraction']),n(r['hitloss_mean_R'],5,True),pct(r['hitloss_stop_rate']),n(r['hitloss_DD_R'],2)]
             for r in paths if r['year']=='ALL']),
        '75/391 lệnh thua chắc chắn từng đạt +1R; 31 từng đạt +1,5R. Trong số từng +1R, '
        '60 lệnh đi tới dừng đầu: 36 mua và 24 bán. Đây là nhóm đáng nghiên cứu quản lý lãi trước +2R, '
        'nhưng không phải đa số lệnh thua. Phép đếm này không cho biết một luật bảo vệ lời mới sẽ '
        'làm mất bao nhiêu lệnh thắng khác.\n',
        table(['Tick 2026','Lệnh cuối thua','Mốc từng đạt','Số đạt','Tỷ lệ','R/lệnh nhóm đó','Dừng đầu nhóm đó'],
            [['Mua' if r['side']=='BUY' else 'Bán' if r['side']=='SELL' else 'Gộp',r['losses'],n(r['threshold_R'],2),r['definite'],pct(r['fraction']),
              n(r['hitloss_mean_R'],5,True),pct(r['hitloss_stop_rate'])] for r in tickpaths if r['year']=='ALL']),
        'Tick 2026 xác nhận 10/78 lệnh thua từng +1R và 1/78 từng +1,5R. '
        'Không lấy tỷ lệ của nhiều năm áp thẳng cho năm gần nhất.\n',
        table(['Chiều','Đạt +2R','Kết quả cuối dưới +2R','30% đóng góp R','30% đóng âm','Chênh so chốt hết +2R trên chính các lệnh này'],
            [['Mua' if side=='BUY' else 'Bán',x['hit2'],x['below_full_2R'],n(x['runner_sum_R'],2,True),x['final_runner_negative'],
              n(x['delta_from_full_2R'],2,True)] for side,x in m['runner'].items()]),
        f"104/176 lệnh đã chạm +2R kết thúc dưới +2R, nhưng các lệnh đi xa bù lại: "
        f"chênh tổng so mốc chốt hết +2R trên cùng 176 lệnh là {n(runner_total_delta,2,True)}R. "
        'Không có lệnh cuối thua trong mẫu đã đạt +2R. Do đó phần giữ 30% không phải nguồn trực tiếp '
        'của 391 lệnh thua. Đây chỉ là đối chiếu số học; đóng sớm sẽ thay đổi thời điểm nhận lệnh kế tiếp, '
        'nên chưa phải phép chạy chiến lược chốt hết +2R.\n',
        '## H. Cản phía trước có ảnh hưởng rõ không?\n',feature_table(data,'nearest_R'),
        'Không thấy bằng chứng cho quy tắc phổ quát “cản dưới 1R phải bỏ”. '
        'Mua có cản dưới 1R: 284 lệnh, +0,1853R/lệnh; bán: 273 lệnh, +0,0686R/lệnh. '
        'Nhóm bán cản 1–2R âm hơn nhưng chỉ có 32 lệnh, kém hơn đối chiếu ở 2/4 năm và khoảng mô tả chứa 0. '
        'Các nhóm cản rất xa ít mẫu; không gộp thiếu cản thành khoảng cách vô hạn để làm đẹp kết luận.\n',
        profiles_table(('nearest_R','nearest_age_hours','nearest_touches')),
        'Cản trong vòng này là mức đỉnh/đáy n=3 đã xác nhận, chưa bị giá đóng cùng khung xuyên qua; '
        'không bao trùm mọi loại vùng cản có thể tồn tại. Số chạm là các đợt chạm đã đóng sau xác nhận, '
        'không đếm các lần xảy ra sau điểm vào. Tuổi cản tính từ lúc biết cản, không giả đã biết ngay lúc hình thành.\n',
        '## I. Giờ phiên có ảnh hưởng rõ không?\n',feature_table(data,'session'),
        'Chiều mua: New York riêng kém; khung London–New York trùng tốt hơn. Chiều bán: New York riêng lại tốt hơn, '
        'London riêng kém. Vì vậy không thể gộp hai chiều rồi loại một phiên. '
        'Giờ đổi ngày chỉ có 15 lệnh mua và 9 lệnh bán: quá ít để ra luật.\n',
        'Máy chủ Exness dùng UTC+0. Nhãn phân tích khóa ở vòng này: Á 00–08 UTC; London 08–17 giờ London; '
        'New York 08–17 giờ New York; đổi ngày 17–19 giờ New York; khoảng trùng tách riêng. '
        'Đây là cửa sổ nghiên cứu, không khẳng định mọi lệnh trong khung đó đều thiếu thanh khoản. '
        '[Giờ máy chủ Exness](https://get.exness.help/hc/en-us/articles/360014390760-What-is-the-default-timezone-set-for-MetaTrader), '
        '[giờ giao dịch và đổi ngày](https://get.exness.help/hc/en-us/articles/4405235684498-Instrument-trading-hours).\n'
        f"Đổi giờ mùa hè được kiểm tại {tz['timestamps']:,} thời điểm UTC, {tz['zone_offsets_compared']:,} độ lệch giờ với Windows. "
        '[Luật đổi giờ Anh](https://www.gov.uk/when-do-the-clocks-change), '
        '[luật đổi giờ Mỹ](https://www.nist.gov/pml/time-and-frequency-division/local-time-faqs).\n',
        '## J. Lực phá cấu trúc có ảnh hưởng rõ không?\n',feature_table(data,'break_extension_ATR'),
        feature_table(data,'break_closed_outside'),feature_table(data,'break_tick_volume_ratio'),
        'Không có quan hệ đơn điệu “phá ít hơn là thua hơn” ở cả hai chiều. '
        'Bán phá 1–2 ATR kém hơn phần còn lại qua bốn năm; nhóm 0,5–1 ATR lại tốt nhưng chỉ 22 lệnh. '
        'Mua có số báo giá nến phá cao hơn 1,25 lần mức 20 nến trước tốt hơn nhóm quanh mức thường. '
        'Đây là tick volume, tức số báo giá, không phải khối lượng hợp đồng hoặc dòng tiền.\n',
        profiles_table(('break_extension_ATR','break_body_ratio','break_forward_wick_ratio','break_tick_volume_ratio','break_bars')),
        '## K. Nhịp hồi sâu có ảnh hưởng rõ không?\n',feature_table(data,'pullback_impulse_fraction'),
        feature_table(data,'pullback_extension_fraction'),feature_table(data,'pullback_bars'),
        'Không thấy “càng hồi sâu càng xấu” theo tỷ lệ toàn nhịp đẩy. '
        'Mua có độ hồi bằng 0,5–1 lần phần vượt đỉnh cũ kém hơn phần còn lại ở 4/4 năm; '
        'bán có nhịp hồi 6–12 nến M5 kém hơn ở 3/4 năm. Các định nghĩa mẫu số khác nhau không được tráo đổi. '
        'Không tự chọn ngưỡng Fibonacci hoặc thêm điều kiện lọc.\n',
        'Độ hồi / phần vượt cấu trúc = khoảng đỉnh mới → đáy hồi chia khoảng đỉnh cũ → đỉnh mới '
        '(bán đối xứng), có thể lớn hơn 100%. Độ hồi / toàn nhịp đẩy dùng đáy cũ → đỉnh mới. '
        '16 trường hợp có độ sâu hoặc thời gian không dương được ghi riêng, không tự sửa thành mẫu “đẹp”.\n',
        '## Bot kiếm R từ đâu?\n',
        table(['Nhóm','N','70% tại +2R','30% giữ lại','Dừng trước +2R','Hết hạn chưa +2R','Tổng R'],
            [[label,x['n'],*[n(x[k],2,True) for k in components],n(x['sum_R'],2,True)] for label,x in
             [('Gộp',m['all']),('Mua',m['sides']['BUY']['all']),('Bán',m['sides']['SELL']['all']),*m['years'].items()]]),
        'Bốn cột đóng góp trên cộng đúng tổng R. Tổng kết quả của mọi lệnh đóng vì hết hạn là +96,05R, '
        'nhưng có phần đã chốt +2R nằm trong đó, nên không được cộng thêm +96,05R lần nữa. '
        'Tiền kiếm được chủ yếu từ các lệnh đi đủ xa để chốt 70%; các lệnh hết hạn chưa +2R cũng đóng góp dương. '
        'Hết hạn không phải nguồn lỗ ròng chính trong mẫu.\n',
        '## Mức độ bằng chứng và tối đa ba hướng nghiên cứu tiếp\n',
        table(['Vấn đề','Mức độ bằng chứng','Đáng nghiên cứu tiếp?','Vì sao'],[
            ['Cản phía trước','Yếu, không đơn điệu','Chưa ưu tiên','Cản <1R vẫn dương cả hai chiều; nhóm xa ít mẫu; loại cản chỉ là pivot ngang'],
            ['Phá cấu trúc yếu','Yếu–vừa về liên hệ','Có, sau các ưu tiên','Bán 1–2 ATR kém 4/4 năm nhưng khoảng mô tả còn chứa 0; không có quan hệ đơn điệu'],
            ['Nhịp hồi quá sâu','Không ủng hộ cách nói quá sâu; có liên hệ một tỷ lệ','Có','Mua hồi 0,5–1 lần phần vượt cấu trúc kém 4/4 năm; cần mẫu độc lập'],
            ['Điểm vào quá xa','Yếu','Chưa ưu tiên đổi điểm vào','Nhóm xa vẫn lời; khác chiều; vòng 44 không cho thấy vào sớm thắng tổng thể'],
            ['Dừng quá rộng/hẹp','Yếu về nguyên nhân','Chỉ kiểm riêng có khóa','Dừng đầu gây phần lớn lỗ nhưng không chứng minh mức đặt sai; quan hệ mua/bán khác nhau'],
            ['Giờ phiên','Vừa về liên hệ, chưa chắc độc lập','Có, như biến kiểm soát','New York mua và bán khác nhau; cần kiểm cùng đặc điểm giá/dao động'],
            ['Mua/bán không đối xứng','Rõ trong mẫu; không ổn định mọi năm','Có, bắt buộc tách','Bán 2025 yếu nhưng 2026 mạnh; lợi nhuận hết hạn và tỷ lệ +2R khác nhau'],
            ['Quản lý phần giữ 30%','Cho lại một phần nhưng không gây lệnh thua sau +2R','Không ưu tiên sửa ngay','104/176 dưới +2R, song tổng chênh so mốc +2R vẫn +1,68R'],
            ['Hết hạn','Không phải lỗ ròng chính','Chưa ưu tiên bỏ thời hạn','Nhóm chưa +2R hết hạn vẫn +64,50R; chưa chạy tình huống không hết hạn'],
            ['Chế độ dao động','Vừa về mô tả, yếu về quan hệ nhân quả','Có, làm biến kiểm soát','2023 ATR tương đối thấp, mua ở thứ hạng ATR thấp kém; nhiều yếu tố cùng thay đổi']]),
        'Chỉ chọn ba **CANDIDATE HYPOTHESIS**, chưa sửa luật:\n\n'
        '1. Kiểm bảo vệ phần lãi sau khi giá thật sự đạt +1R, vì 60 lệnh sau đó vẫn về dừng đầu. '
        'Phải tính cả lệnh thắng bị cắt sớm và ảnh hưởng một nhóm vị thế; không kết luận từ 60 lệnh thua riêng.\n'
        '2. Kiểm độc lập nhịp hồi của BUY: tỷ lệ độ hồi/phần vượt đỉnh cũ 0,5–1, đối chiếu trong cùng năm, phiên và mức dao động. '
        'Không dùng kết quả hiện tại để loại các lệnh này.\n'
        '3. Kiểm độc lập số báo giá lúc phá cấu trúc của BUY: nhóm 0,75–1,25 lần mức trước đó so với ngoài nhóm; '
        'xem nó còn có liên hệ sau khi giữ cố định nhịp hồi/phiên hay không. Không gọi đây là volume thật.\n',
        '## Kiểm chứng, dữ liệu thiếu và giới hạn\n',
        f"- Khóa định nghĩa: [46-wave3-loss-root-cause-lock.json](46-wave3-loss-root-cause-lock.json), SHA-256 `{load('manifest.json')['lock_sha256']}`.\n"
        '- Đã chạy lại toàn bộ 1.065 tín hiệu M4 để chọn đúng 685 lệnh E3, kết quả khớp bản sạch. '
        'Không sửa M4, dừng, H70, một nhóm vị thế, thời hạn hoặc MASTER SPEC.\n'
        f"- Feature mới: {len(audit['cuts'])} mốc cắt, {audit['feature_fields']:,} trường so; thay phần giá/volume tương lai: PASS. "
        'Mọi giờ biết chỉ báo/cấu trúc/cản/chạm cản đều không sau giờ vào.\n'
        '- Chạy sạch lần thứ hai từ nguồn: bốn bảng feature/kết quả/danh sách lệnh khớp từng byte. '
        'Feature đầu vào và dữ liệu sau lệnh được lưu tách; chương trình feature không đọc kết quả.\n'
        f"- Tick 2026: {tick['resolved']}/{tick['selected']} lệnh, thiếu {len(tick['missing'])}; kết quả khớp bản E3. "
        'Đường giá kiểm tới đúng báo giá thoát, kể cả nhiều báo giá cùng mili giây.\n'
        '- Thiếu 2 phép đo nến phá và volume tương ứng; không tạo dữ liệu thay thế. '
        'Cản không hiện diện: M15 38, M30 38, H1 39, H4 48; không có cản ở cả bốn khung: 37. '
        'Đây là không có mức cản còn hiệu lực trong lịch sử đang có, không phải cam kết không tồn tại cản ngoài dữ liệu.\n'
        '- Nhịp hồi không chuẩn: 16; thiếu độ dốc do thời gian bằng 0: 3; không tính tỷ lệ chạy lại/độ hồi khi độ hồi không dương: 13. '
        'Mọi lệnh vẫn giữ trong kết quả gốc, chỉ phép đo tương ứng được đánh dấu.\n'
        f"- M1 có {unknown} phút đóng lệnh không biết thứ tự toàn bộ giá. "
        'Một lệnh có khoảng MFE khác nhau giữa cận chắc chắn/có thể; 334 có khoảng MAE khác nhau. '
        'Tuy nhiên với các mốc 0,25/0,5/0,75/1/1,5/2R ở nhóm cuối thua, số chắc chắn và có thể trùng nhau. '
        'Không dùng cao/thấp phút hết hạn hoặc phút sau khi thoát để nói lệnh từng lời.\n'
        '- Hình học feature lịch sử dùng Bid mở M1, tránh dùng chênh giá lưu cả phút như dữ liệu biết lúc vào. '
        'Vì vậy R của feature là khoảng Bid→dừng, ghi `BID_OPEN_PROXY`; R kết quả vẫn là mô phỏng cũ có chênh giá. '
        'Feature tick 2026 dùng giá khớp Ask/Bid thực. Không trộn hai loại.\n'
        '- Cản chỉ gồm đỉnh/đáy ngang; không có vùng cung/cầu hay loại cản chưa được định nghĩa. '
        'Tick volume không phải khối lượng thật. Chi phí hoa hồng/qua đêm chưa có mô hình. '
        'Mẫu đã được dùng nghiên cứu nhiều vòng; các liên hệ không phải bằng chứng độc lập và chưa điều chỉnh nhiều phép so.\n',
        '## File bàn giao\n',
        f"Thư mục `{p.relative_to(ROOT).as_posix()}/`: `features_m1.csv`, `features_tick.csv` chỉ có dữ liệu lúc vào; "
        '`outcomes_m1.csv`, `outcomes_tick.csv` có đường đi sau lệnh và đóng góp; '
        '`m1/tick2026_groups.csv`, `*_contrasts.csv`, `*_loss_paths.csv`, `*_hours.csv` chứa toàn bộ nhóm. '
        '`feature_distributions.csv` và `winner_loser_profiles.csv` ghi phân bố và dữ liệu thiếu.\n',
        '## Phụ lục — toàn bộ nhóm đo đã khóa\n']
    for key in A.FEATURES:
        doc += [f"### {LABELS[key]}\n",feature_table(data,key)]
    output=ROOT/'docs/research/46-wave3-loss-root-cause.md'
    with open(output,'x',encoding='utf-8') as f:f.write('\n'.join(doc))
    A.save(p/'report_evidence.json',dict(reproducible_sha256=reproducible,top5=top,
        contribution_2024_minus_2023=contribution_gap,buy_minus_sell_components=side_gap,
        hypotheses_count=3,report_sha256=hashlib.sha256(output.read_bytes()).hexdigest()))
    print(output)


if __name__=='__main__':main()
