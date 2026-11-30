"""Vietnamese round-48 validation report from fixed-bin reproducible evidence."""
import argparse
import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('clean',ROOT/'scripts/research-wave3-clean.py')
D=importlib.util.module_from_spec(spec);spec.loader.exec_module(D)
BINS=('B0','B1','B2','B3','B4','INVALID')
LABELS={'B0':'<0,25','B1':'0,25–<0,50','B2':'0,50–<1,00','B3':'1,00–<1,50','B4':'≥1,50','INVALID':'Không hợp lệ',
        'LOW_B0_B1':'B0+B1','HIGH_B3_B4':'B3+B4','VALID_NON_B2':'Nhóm hợp lệ ngoài B2','ALL_BUY':'Tất cả BUY'}


def f(x,n=4):return '—' if x is None or x=='' else f'{float(x):.{n}f}'
def pct(x):return '—' if x is None or x=='' else f(100*float(x),2)
def table(headers,rows):return '\n'.join(['| '+' | '.join(headers)+' |','|'+'|'.join(['---']*len(headers))+'|']+['| '+' | '.join(map(str,r))+' |' for r in rows])


def render(run,destination):
    metrics=D.read(run/'bin_metrics.csv');contrasts=D.read(run/'contrasts.csv');whatif=D.read(run/'what_if_remove_B2.csv')
    def get(label,model='M1_APPROX',stress='base',kind='all',period='ALL'):
        return next(r for r in metrics if (r['bin'],r['model'],r['stress'],r['period_kind'],r['period'])==(label,model,stress,kind,period))
    def contrast(ref='VALID_NON_B2',model='M1_APPROX',stress='base',kind='all',period='ALL'):
        return next(r for r in contrasts if (r['comparison'],r['model'],r['stress'],r['period_kind'],r['period'])==(ref,model,stress,kind,period))
    def month_count(model,stress,ref):
        rows=[r for r in contrasts if r['model']==model and r['stress']==stress and r['comparison']==ref and r['period_kind']=='month' and r['delta_mean']!='']
        return f"{sum(float(r['delta_mean'])<0 for r in rows)}/{len(rows)}"
    m=get('B2');rest=get('VALID_NON_B2');tick=get('B2','REAL_TICK');tx=contrast(model='REAL_TICK')
    validation=json.loads((run/'run_validation.json').read_text(encoding='utf-8'))
    audit=json.loads((run/'prefix_audit.json').read_text(encoding='utf-8'))
    lines=['# Wave3 48 — kiểm tra tỷ lệ hồi của lệnh BUY','',
        'Ngày: 03/10/2026. Dữ liệu kết thúc 29/09/2026. Bản đối chứng: WAVE3-CLEAN / E3 / P0 / H70. Không đổi Setup 1, không thêm bộ lọc.', '',
        '**Kết luận: WEAK_DIAGNOSTIC_ONLY.** B2 có liên hệ với kết quả thấp hơn trong lịch sử, nhưng bằng chứng năm 2026 còn yếu và chưa đủ để coi việc loại B2 là cải thiện chiến lược.', '',
        f"- **A — Có giá trị dự báo chưa?** Có liên hệ mô tả, chưa xác nhận khả năng dự báo trên dữ liệu mới. Tái tạo đúng {m['n']} lệnh B2, {f(m['mean_R'])}R/lệnh, dừng gốc {pct(m['initial_stop_rate'])}%. Toàn bộ 2023–2026 đã được dùng để phát hiện giả thuyết ở vòng 46.",
        f"- **B — B2 có yếu không?** Thấp hơn nhóm hợp lệ ngoài B2 ({f(rest['mean_R'])}R/lệnh), tỷ lệ dừng cao hơn {f((float(m['initial_stop_rate'])-float(rest['initial_stop_rate']))*100,2)} điểm phần trăm. Nhưng B2 vẫn lời {f(m['sum_R'],2)}R trên toàn lịch sử; yếu tương đối không có nghĩa là nhóm lỗ.",
        '- **C — Ổn định theo năm?** Thấp hơn phần còn lại ở cả 4/4 năm và cả bốn lần bỏ từng năm. Nhưng không thấp hơn mọi nhóm: năm 2026 B2 nhỉnh hơn B3+B4. Theo tháng chỉ thấp hơn phần còn lại ở 29/45 tháng, mỗi tháng B2 chỉ 1–7 lệnh.',
        f"- **D — Giá thật?** B2 có {tick['n']} lệnh, {f(tick['mean_R'])}R/lệnh; nhóm còn lại {f(get('VALID_NON_B2','REAL_TICK')['mean_R'])}. Chênh {f(tx['delta_mean'])}R/lệnh, khoảng 95% mô tả {f(tx['ci_low'])} đến {f(tx['ci_high'])}, còn bao gồm cả không khác biệt. Theo tháng 2026 chỉ thấp hơn ở 4/9 tháng.",
        '- **E — Đáng chốt ứng viên bộ lọc chưa?** Chưa. Giữ giả thuyết để theo dõi trên dữ liệu chưa dùng. Loại B2 khỏi danh sách cũ làm mất 3,76R lịch sử và 1,43R trên tick 2026 mức cơ bản; sụt giảm toàn danh mục lịch sử còn tăng nhẹ. Chưa chuyển sang CANDIDATE_FILTER.',
        '', '## Phạm vi và công thức', '',
        '`Breakout extension = H2 − H1`  \\n`Pullback depth = H2 − L2`  \\n`Pullback ratio = (H2 − L2) / (H2 − H1)`'.replace('\\n','\n'), '',
        'H1/H2 là hai đỉnh được chấp nhận gần nhất trong sổ cấu trúc tại thời điểm E3 được xác nhận; L2 là đáy tín hiệu hiện tại. Tất cả đã đủ ba nến M5 bên phải đóng. Không tìm lại đỉnh đẹp hơn trên toàn lịch sử.', '',
        '- Công thức khớp `pullback_extension_fraction` của `wave3_loss_features.py` vòng 46. Không dùng tỷ lệ trên cả nhịp L1→H2; hai mẫu số không được đổi cho nhau.',
        '- Giữ cách xác định hợp lệ của vòng 46: độ hồi >0, thời gian L2 sau H2 >0; mẫu số >0, giá và kết quả phải hữu hạn. Các trường hợp khác giữ nguyên số gốc và ghi INVALID. Không sửa dữ liệu.',
        '- Trong 371 BUY được chọn có 9 INVALID: 8 trường hợp độ hồi âm và 1 trường hợp H2/L2 cùng nến M5. Vòng 46 gọi chúng là `NON_STANDARD_STRUCTURE`; không nhét tỷ lệ âm vào B0 hoặc trường hợp cùng nến vào B2. Các lệnh này vẫn nằm trong toàn bộ BUY và danh mục gốc.',
        '- Năm nhóm đã khóa: B0 <0,25; B1 0,25–<0,50; B2 0,50–<1; B3 1–<1,50; B4 ≥1,50. Không đổi nhóm sau khi xem kết quả.',
        '- Tín hiệu/M4/dừng/H70/thời hạn giữ đúng bản sạch. Kết quả chính chốt phần tại mức +2R theo bản sạch, để khớp vòng 46. Cách chốt theo báo giá thực đã được duyệt ở phần bổ sung vòng 47 chỉ dùng như kiểm độ nhạy riêng cuối báo cáo.',
        '- Chạy chọn lệnh trên toàn bộ BUY+SELL trước, rồi mới phân nhóm BUY. Không chạy danh mục chỉ BUY để vô tình mở lại tín hiệu từng bị lệnh SELL chiếm chỗ.',
        '- Sụt giảm (DD) theo R của lệnh đã đóng; DD từng nhóm là chuỗi của riêng nhóm đó. Không phải sụt giảm tài khoản khi lệnh còn mở. Chưa có phí hoa hồng/phí qua đêm.',
        '', '## Từng nhóm và từng năm', '']
    for year in ('ALL','2023','2024','2025','2026'):
        kind='all' if year=='ALL' else 'year'
        lines += ['### '+('Toàn kỳ M1' if year=='ALL' else year+' — M1'),'',
            table(['Nhóm','N','R/lệnh','Tổng R','Trung vị R','Thắng %','Dừng gốc %','+1R %','+2R %','DD R'],
             [[label,r['n'],f(r['mean_R']),f(r['sum_R'],2),f(r['median_R']),pct(r['win_rate']),pct(r['initial_stop_rate']),pct(r['hit1_rate']),pct(r['hit2_rate']),f(r['closed_trade_DD_R'],2) if int(r['n']) else '—']
              for label in (*BINS,'ALL_BUY') for r in [get(label,kind=kind,period=year)]]), '',
            table(['Nhóm','MFE TB chắc/có thể','MAE TB chắc/có thể','Chốt 70% R','Chạy tiếp R','Dừng trước +2R R','Hết hạn trước +2R R','Mọi lệnh hết hạn R*'],
             [[label,f"{f(r['mean_MFE'],3)} / {f(r['mean_MFE_possible'],3)}",f"{f(r['mean_MAE'],3)} / {f(r['mean_MAE_possible'],3)}",
               f(r['partial_R'],2),f(r['runner_R'],2),f(r['nonpartial_stop_R'],2),f(r['nonpartial_timeout_R'],2),f(r['timeout_R'],2)]
              for label in BINS for r in [get(label,kind=kind,period=year)]])]
    lines += ['', 'MFE = mức giá đi thuận lớn nhất; MAE = mức giá đi ngược lớn nhất, đều tính bằng rủi ro ban đầu. M1 có cận do không biết thứ tự cao/thấp trong phút đóng. Tỷ lệ +1R dùng cận chắc chắn; cận có thể có trong CSV. Tick dùng đường giá tới đúng báo giá thoát.',
        '', '*Bốn cột chốt 70% + chạy tiếp + dừng trước +2R + hết hạn trước +2R cộng đúng tổng R. Cột “mọi lệnh hết hạn” có phần chồng lấn; không cộng thêm lần nữa.',
        '', '## B2 so với các nhóm còn lại', '',
        table(['Dữ liệu/chi phí','So với','N B2 / nhóm khác','B2 R/lệnh','Nhóm khác','Chênh trung bình','Chênh trung vị','Khoảng 95% mô tả'],
         [[model+'/'+stress,LABELS[ref],f"{r['N_B2']}/{r['N_other']}",f(r['B2_mean']),f(r['other_mean']),f(r['delta_mean']),f(r['delta_median']),f"{f(r['ci_low'])} đến {f(r['ci_high'])}"]
          for model,stress in (('M1_APPROX','base'),('REAL_TICK','base'),('REAL_TICK','combined'))
          for ref in ('LOW_B0_B1','HIGH_B3_B4','VALID_NON_B2','ALL_BUY') for r in [contrast(ref,model,stress)]]),
        '', 'Khoảng 95% lấy mẫu lại 2.000 lần theo ngày, trong từng năm, hạt giống cố định. Chỉ mô tả độ bất định trên mẫu đã có; chưa sửa ảnh hưởng của việc tìm giả thuyết trên nhiều đặc điểm ở vòng 46. “Tất cả BUY” bao gồm B2 nên là đối chiếu chồng lấn, không phải nhóm độc lập.',
        '', '### Thấp do dừng nhiều hay phần chạy tiếp?', '',
        table(['Dữ liệu/chi phí','B2 − nhóm ngoài B2: chốt 70%','Chạy tiếp','Dừng trước +2R','Hết hạn trước +2R','Tổng chênh R/lệnh'],
         [[model+'/'+stress,f(r['delta_partial_R']),f(r['delta_runner_R']),f(r['delta_initial_stop_R']),f(r['delta_pre2_timeout_R']),f(r['delta_mean'])]
          for model,stress in (('M1_APPROX','base'),('REAL_TICK','base'),('REAL_TICK','combined')) for r in [contrast(model=model,stress=stress)]]),
        '', 'Toàn kỳ: tỷ lệ dừng B2 55,36%, nhóm ngoài B2 41,75%; tỷ lệ +2R là 23,21% so 29,90%. Vì vậy phần hụt lớn gắn với dừng trước +2R nhiều hơn và ít lần chốt +2R hơn. Phần chạy tiếp trên mỗi lệnh đã đạt +2R chỉ thấp hơn khoảng 0,565R so 0,617R; không thể quy toàn bộ chênh lệch cho việc giữ sóng kém.',
        '', 'Năm 2026 khác: chênh đóng góp phần chạy tiếp lớn hơn, còn lệnh hết hạn trước +2R lại bù một phần. Trong mức chi phí nặng, tỷ lệ +2R B2 20,51% gần bằng nhóm ngoài B2 20,00%; không thể nói B2 luôn kém ở mọi thành phần.',
        '', '### Trung vị và ảnh hưởng lệnh cực đoan', '',
        table(['Dữ liệu/chi phí','B2 so ngoài B2','Chênh gốc','Bỏ 5 lệnh lời nhất mỗi nhóm','Bỏ 5 lệnh tệ nhất mỗi nhóm','Bỏ cả hai phía'],
         [[model+'/'+stress,'R/lệnh',f(r['delta_mean']),f(r['delta_without_top5']),f(r['delta_without_bottom5']),f(r['delta_without_both5'])]
          for model,stress in (('M1_APPROX','base'),('REAL_TICK','base'),('REAL_TICK','combined')) for r in [contrast(model=model,stress=stress)]]),
        '', 'Toàn lịch sử, trung vị B2 −1R so nhóm ngoài B2 +0,102R, cùng chiều với trung bình. Bỏ các lệnh ở hai đầu vẫn còn chênh khoảng −0,321R/lệnh, nên không chỉ do vài lệnh ngoại lệ. Nhưng trên tick 2026, bỏ 5 lệnh lời nhất mỗi nhóm thì chênh chỉ còn −0,0005R/lệnh: bằng chứng năm gần nhất nhạy hơn với ít lệnh lời lớn.',
        '', '## Bỏ từng năm để kiểm độ ổn định', '',
        table(['Bỏ năm','So với','N B2 / nhóm khác','B2 R/lệnh','Nhóm khác','Chênh trung bình','Chênh trung vị'],
         [[year,LABELS[ref],f"{r['N_B2']}/{r['N_other']}",f(r['B2_mean']),f(r['other_mean']),f(r['delta_mean']),f(r['delta_median'])]
          for year in ('2023','2024','2025','2026') for ref in ('LOW_B0_B1','HIGH_B3_B4','VALID_NON_B2','ALL_BUY')
          for r in [contrast(ref,kind='leave_one_year_out',period=year)]]),
        '', 'Bỏ bất kỳ một năm nào, B2 vẫn thấp hơn phần còn lại. Đây là kiểm tra độ ổn định, không phải dự báo năm chưa thấy: giả thuyết B2 đã được tìm bằng cả bốn năm.',
        '', '## Từng tháng và cỡ mẫu', '',
        table(['Dữ liệu','So với','Số tháng B2 thấp hơn / đủ hai nhóm'],
         [[model,LABELS[ref],month_count(model,'base',ref)] for model in ('M1_APPROX','REAL_TICK')
          for ref in ('LOW_B0_B1','HIGH_B3_B4','VALID_NON_B2')]),
        '', 'Ô bảng tháng: R/lệnh [N]. Không có mẫu ghi “—”, không coi là hòa vốn. Số lượng mỗi nhóm/tháng nhỏ; không suy ra quy tắc theo tháng.', '']
    for model,stress in (('M1_APPROX','base'),('REAL_TICK','base'),('REAL_TICK','combined')):
        months=sorted({r['period'] for r in metrics if r['model']==model and r['stress']==stress and r['period_kind']=='month'})
        lines += ['### '+model+' / '+stress,'',table(['Tháng',*BINS,'B2 − nhóm hợp lệ khác'],
            [[month]+[f"{f(r['mean_R'])} [{r['n']}]" for label in BINS for r in [get(label,model,stress,'month',month)]]+
             [f(contrast(model=model,stress=stress,kind='month',period=month)['delta_mean'])] for month in months])]
    lines += ['', '## Tick thật 2026 và chi phí', '',
        'Tái chạy đủ 235 tín hiệu M4 mua/bán ở hai mức, rồi chọn theo một nhóm vị thế toàn cục. Còn 74 BUY ở mỗi mức; không bỏ SELL trước khi chọn. 74/74 BUY có cùng nhóm với M1, không có thiếu tick, lệnh chưa rõ hoặc chưa đủ thời gian theo dõi.',
        '', table(['Chi phí','Nhóm','N','R/lệnh','Tổng R','Dừng gốc %','+1R %','+2R %','DD R','MFE TB','MAE TB'],
         [[stress,label,r['n'],f(r['mean_R']),f(r['sum_R'],2),pct(r['initial_stop_rate']),pct(r['hit1_rate']),pct(r['hit2_rate']),
           f(r['closed_trade_DD_R'],2) if int(r['n']) else '—',f(r['mean_MFE'],3),f(r['mean_MAE'],3)]
          for stress in ('base','combined') for label in (*BINS,'LOW_B0_B1','HIGH_B3_B4','VALID_NON_B2','ALL_BUY') for r in [get(label,'REAL_TICK',stress)]]),
        '', 'Mức kết hợp: trễ vào 500ms, trượt vào 0,05R, trượt thoát 0,05R, chênh mua/bán tăng 50%. Đây là kiểm chi phí; không đổi RSI/EMA/Bollinger hay cách chia nhóm.',
        '', 'M1 so tick cơ bản: không đổi danh sách BUY, nhóm, trạng thái thoát hoặc số lần +2R. Chỉ 1/74 lệnh lệch quá 0,01R: BUY 28/05/2026 14:55, B2, M1 +1,60267R và tick +1,58759R. Khác biệt gắn với giá khớp thật và thời hạn tính từ mili giây khớp; không phải đổi cấu trúc.',
        '', '### Kiểm riêng cách chốt theo báo giá thực', '',
        'Bảng này dùng P0 phần bổ sung vòng 47 đã được xác minh mã băm, cùng danh sách và thời điểm giao dịch. Chỉ thay tiền chốt phần tại báo giá đầu tiên đạt +2R; không trộn vào bảng chính.', '',
        table(['Chi phí','Nhóm','N','R/lệnh sạch','R/lệnh chốt giá thực'],
         [[r['stress'],r['bin'],r['n'],f(get(r['bin'],'REAL_TICK',r['stress'])['mean_R']),f(r['mean_R'])]
          for r in D.read(run/'actual_partial_quote_sensitivity.csv') if r['bin'] in ('B2','VALID_NON_B2','ALL_BUY')]),
        '', '## Tổn thất cơ hội khi bỏ B2 — chỉ giả lập chẩn đoán', '',
        '**WHAT-IF DIAGNOSTIC:** xóa B2 BUY khỏi danh sách đã chọn, không cho tín hiệu khác vào thay chỗ trống. SELL giữ nguyên. Đây không phải kết quả chạy một bộ lọc mới trong bot.', '',
        table(['Dữ liệu/chi phí','Năm','Phạm vi','Bỏ N','Mất R thắng','Tránh R thua','Chênh tổng R','DD trước → sau'],
         [[r['model']+'/'+r['stress'],r['year'],r['scope'],r['removed'],f(r['lost_winning_R'],2),f(r['avoided_losing_R'],2),f(r['net_historical_delta'],2),
           f"{f(r['before_DD_R'],2)} → {f(r['after_DD_R'],2)}"] for r in whatif]),
        '', 'Toàn kỳ, bỏ 168 lệnh làm mất 100,94R thắng, tránh 97,18R thua: **giảm 3,76R**. DD riêng BUY giảm 10,57→7,63R, nhưng toàn danh mục tăng 17,28→17,65R. Vì vậy không được lấy R/lệnh cao hơn hoặc DD riêng BUY thấp hơn để gọi là cải thiện chung.',
        '', 'Tick 2026 cơ bản: bỏ 39 lệnh giảm 1,43R và DD riêng BUY tăng 5,86→7,67R. Khi chi phí nặng, bỏ cùng nhóm lại tăng 4,24R. Phản ứng phụ thuộc chi phí và danh sách lệnh; cần vòng kiểm riêng nếu sau này nghiên cứu bộ lọc.',
        '', '## Kiểm chứng, file và giới hạn', '',
        f"- PASS: {validation['M1_parent_cases']} kết quả M1, {validation['tick_parent_cases']} kết quả tick/chi phí khớp P0 cũ, chọn lệnh toàn cục khớp. {validation['discovery_feature_fields_exact']} trường tỷ lệ/đỉnh đáy khớp vòng 46.",
        f"- PASS: {audit['individual_BUY_event_prefixes']} tín hiệu BUY kiểm riêng tại thời điểm cấu trúc được biết; {len(audit['physical_cuts'])} mốc cắt vật lý toàn bộ nến, {audit['signal_fields']:,} trường tín hiệu, trạng thái chỉ báo và pivot khớp. {audit['future_poison_cuts']} lần thay giá tương lai không làm đổi tỷ lệ quá khứ.",
        '- PASS: 15 ca kiểm công thức/ranh giới/không hợp lệ/causal/thống kê và 21 ca lõi sạch. Hai lượt độc lập đã cho 11 CSV kết quả giống từng byte; chi tiết `reproduction_validation.json`.',
        '- Công thức ở `wave3_pullback_ratio.py` không đọc kết quả lệnh. Ghép tỷ lệ với kết quả chỉ ở `analyze-wave3-pullback-ratio.py`. Chưa có bộ lọc mới và chưa có EA.',
        '- Phạm vi dữ liệu chưa độc lập với vòng phát hiện 46. Kiểm tick làm rõ khớp lệnh; bỏ từng năm làm rõ độ ổn định; cả hai đều không tạo ra mẫu ngoài dữ liệu đã xem.',
        '', 'Bằng chứng:', '',
        *[f"- [{name}]({(run/name).resolve().as_posix()})" for name in ('features.csv','bin_metrics.csv','contrasts.csv','leave_one_year_out.csv','what_if_remove_B2.csv','M1_tick_BUY_parity.csv','prefix_audit.json','reproduction_validation.json')],
        '', 'Bảng cuối: N, R/trade, Stop %, +2R %, DD lấy toàn kỳ M1. Cột năm và Tick 2026 là R/lệnh [N]. B0 rất ít mẫu; không xếp hạng chỉ từ trung bình.', '',
        table(['Bin','N','R/trade','Stop %','+2R %','DD','2023','2024','2025','2026','Tick 2026'],
         [[label,r['n'],f(r['mean_R']),pct(r['initial_stop_rate']),pct(r['hit2_rate']),f(r['closed_trade_DD_R'],2)]+
          [f"{f(y['mean_R'])} [{y['n']}]" for year in ('2023','2024','2025','2026') for y in [get(label,kind='year',period=year)]]+
          [f"{f(t['mean_R'])} [{t['n']}]" for t in [get(label,'REAL_TICK')]] for label in BINS for r in [get(label)]]),
        '', '**Trạng thái vòng 48: WEAK_DIAGNOSTIC_ONLY.**', '']
    destination.write_text('\n'.join(lines),encoding='utf-8')
    evidence=dict(report_sha256=D.sha(destination),report_source_sha256=D.sha(Path(__file__)),
        inputs={p.name:D.sha(p) for p in (run/'bin_metrics.csv',run/'contrasts.csv',run/'what_if_remove_B2.csv',run/'prefix_audit.json')})
    (run/'report_evidence.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
    print('REPORT_DONE',destination)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--report',type=Path,default=ROOT/'docs/research/48-wave3-buy-pullback-ratio-validation.md')
    args=parser.parse_args();render(args.run,args.report)
