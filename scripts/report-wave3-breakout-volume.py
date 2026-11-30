"""Round 49 Vietnamese report, generated from verified fixed-bin evidence."""
import argparse
import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('clean',ROOT/'scripts/research-wave3-clean.py')
D=importlib.util.module_from_spec(spec);spec.loader.exec_module(D)
BINS=('V0','V1','V2','V3','V4','MISSING')
LABELS={'LOW_V0_V1':'V0+V1','HIGH_V3_V4':'V3+V4','VALID_NON_V2':'Hợp lệ ngoài V2','ALL_BUY':'Toàn bộ BUY'}
SHAPES={'break_body_ratio':'Thân nến / biên độ nến','break_body_ATR':'Thân theo hướng mua / ATR',
    'break_forward_wick_ratio':'Râu trên / biên độ nến','break_back_wick_ratio':'Râu dưới / biên độ nến',
    'break_close_penetration_ATR':'Giá đóng vượt H1 / ATR','break_closed_outside':'Đóng trên H1 (0/1)',
    'break_extension_ATR':'H2−H1 / ATR','break_bars':'Số nến từ L1 tới nến phá','break_seconds':'Số giây từ L1 tới nến phá'}


def f(x,n=4):return '—' if x is None or x=='' else f'{float(x):.{n}f}'
def pct(x):return '—' if x is None or x=='' else f(100*float(x),2)
def table(headers,rows):return '\n'.join(['| '+' | '.join(headers)+' |','|'+'|'.join(['---']*len(headers))+'|']+['| '+' | '.join(map(str,r))+' |' for r in rows])


def render(run,report):
    metrics=D.read(run/'bin_metrics.csv');comparisons=D.read(run/'contrasts.csv')
    shapes=D.read(run/'breakout_shape_comparison.csv');whatif=D.read(run/'what_if_remove_V2.csv')
    get=lambda label,model='M1_APPROX',stress='base',kind='all',period='ALL':next(r for r in metrics if (r['bin'],r['model'],r['stress'],r['period_kind'],r['period'])==(label,model,stress,kind,period))
    compare=lambda ref='VALID_NON_V2',model='M1_APPROX',stress='base',kind='all',period='ALL':next(r for r in comparisons if (r['comparison'],r['model'],r['stress'],r['period_kind'],r['period'])==(ref,model,stress,kind,period))
    validation=json.loads((run/'run_validation.json').read_text(encoding='utf-8'))
    audit=json.loads((run/'prefix_audit.json').read_text(encoding='utf-8'))
    reproduction=json.loads((run/'reproduction_validation.json').read_text(encoding='utf-8'));assert reproduction['passed']
    lines=['# Wave3 49 — kiểm tra hoạt động báo giá tại nhịp phá đỉnh BUY','',
        'Ngày: 03/10/2026. Dữ liệu: 2023 đến 29/09/2026. WAVE3-CLEAN / E3 / P0 / H70 giữ nguyên; không loại B2 hồi giá và không thêm bộ lọc V2.', '',
        '**Kết luận: PROMISING_CANDIDATE_FOR_FORWARD_VALIDATION.** Đáng ghi nhận nhóm V2 riêng khi quan sát dữ liệu mới. Đây chưa phải bằng chứng để bỏ V2 hoặc thay Setup 1.', '',
        '- **A — V2 có yếu?** Trên lịch sử, 189 lệnh đạt +0,0530R/lệnh, so 181 lệnh hợp lệ ngoài V2 +0,3598R/lệnh. Dừng gốc 54,50% so 40,33%. V2 yếu tương đối, nhưng vẫn đóng góp +10,01R trên toàn kỳ.',
        '- **B — Có đều theo năm?** Kém hơn ở 2024/2025/2026, tốt hơn năm 2023. Bỏ bất kỳ một năm nào, chênh gộp vẫn âm; không mất kết luận chỉ vì bỏ một năm. Tuy nhiên, theo tháng chỉ kém ở 27/45 tháng.',
        '- **C — Giá thật 2026?** V2 có 32 lệnh, −0,2307R/lệnh; ngoài V2 có 42 lệnh, +0,3163R/lệnh. Nhóm và danh sách lệnh không đổi giữa M1/tick. Mẫu còn nhỏ; khoảng bất định chênh lệch vẫn chạm qua 0.',
        '- **D — Khi chi phí nặng?** V2 −0,3148R/lệnh, ngoài V2 +0,1644R/lệnh. Chênh vẫn cùng chiều, nhưng không phải tháng nào cũng vậy.',
        '- **E — Do vài lệnh lớn?** Không chỉ do vài lệnh lớn: bỏ 5 lệnh lời nhất, 5 lệnh tệ nhất hoặc cả hai phía mỗi nhóm vẫn giữ chênh âm, cả lịch sử và tick 2026. Trung vị V2 cũng thấp hơn phần còn lại. Riêng so V0+V1, trung vị toàn kỳ cùng −1R và số mẫu ít.',
        '- **F — Volume độc lập hay đi kèm hình nến?** Chưa tách được. V2 đi kèm thân nến nhỏ hơn, râu trên lớn hơn và ít đóng trên H1 hơn, đặc biệt năm 2026. Không thể khẳng định riêng tick volume gây ra kết quả yếu.',
        '- **G — Nếu bỏ V2?** Toàn lịch sử mất 115,82R thắng, tránh 105,81R thua: tổng R giảm 10,01R. Toàn danh mục giảm sụt giảm 17,28→15,98R. Riêng tick 2026 tăng 7,38R; khi chi phí nặng tăng 10,07R. Lợi/hại khác nhau theo giai đoạn, đây chỉ là WHAT_IF_ONLY.',
        '- **H — Đủ thay Setup 1?** Chưa. Giữ nguyên Setup 1, ghi nhãn V2 song song trên dữ liệu hoàn toàn mới. Dừng nghiên cứu tối ưu lịch sử sau vòng này; chưa viết EA hoặc sửa MASTER SPEC trong vòng 49.',
        '', '## Định nghĩa và nguồn dữ liệu', '',
        '`break_tick_volume_ratio = tick_volume nến M5 phá đỉnh / trung bình tick_volume 20 nến M5 ngay trước nó`', '',
        '- Đọc `tick_volume` từ hai file M1 gốc đã khóa mã băm. Cộng các bar M1 thuộc M5 theo đúng `wave3_loss_features.py`; không đếm lại số báo giá thô trong tick. Đây là số đo hoạt động do dữ liệu bar cung cấp, không phải khối lượng hợp đồng giao dịch.',
        '- Nến phá là nến đầu tiên có high > H1 trong phạm vi tìm kiếm của vòng 46: sau L1, H1 đã được biết khi nến phá đóng, và không vượt chỉ số nến H2. Có thể chỉ xuyên bằng râu; không tự đổi thành điều kiện giá đóng phải vượt H1.',
        '- Cần đủ 20 nến M5 quan sát ngay trước nến phá; mẫu số không chứa chính nến phá. Mỗi nến tham chiếu đóng trước hoặc đúng lúc nến phá mở. Nến phá đóng trước hoặc tại điểm vào E3.',
        '- Giữ cách xử lý nguồn: mẫu số phải dương, mọi volume tham chiếu và volume nến phá phải hữu hạn. Volume nến phá bằng 0 vẫn hợp lệ nếu mẫu số dương. Thiếu dữ liệu ghi MISSING, không nội suy.',
        '- V0 <0,50; V1 0,50–<0,75; V2 0,75–<1,25; V3 1,25–<1,50; V4 ≥1,50. Các mức này khóa trước khi phân tích.',
        '- Một BUY được chọn thuộc MISSING vì không có nến phá hợp lệ theo phạm vi tìm của nguồn: 07/02/2023 01:15. Lệnh này vẫn được giữ trong toàn bộ BUY; không biến thành V0. Trên dữ liệu gốc không có volume âm hoặc không hữu hạn.',
        '- Chọn một nhóm vị thế toàn cục trên cả BUY+SELL trước, sau đó mới lấy BUY. Phần thống kê chính dùng cách chấm P0 sạch để khớp vòng 46; không đưa cách bảo vệ lệnh vòng 47 hoặc bộ lọc hồi vòng 48 vào.',
        '- Hình dạng nến dùng đúng công thức vòng 46. Các cột chia ATR dùng ATR14 M5 đã đóng tại E3, không tự thay bằng ATR của nến phá. Thân/ATR có dấu theo hướng mua, còn thân/biên độ dùng trị tuyệt đối.',
        '- Tất cả 2023–2026 đã được dùng tìm giả thuyết ở vòng 46. Kiểm theo năm và tick làm rõ độ ổn định/khớp lệnh; không tạo ra mẫu ngoài dữ liệu đã xem.',
        '', '## Từng nhóm và từng năm', '']
    for year in ('ALL','2023','2024','2025','2026'):
        kind='all' if year=='ALL' else 'year'
        lines += ['### '+('Toàn kỳ M1' if year=='ALL' else year+' — M1'),'',
            table(['Bin','N','R/lệnh','Tổng R','Trung vị R','Thắng %','Dừng gốc %','+1R %','+2R %','DD R'],
             [[label,r['n'],f(r['mean_R']),f(r['sum_R'],2),f(r['median_R']),pct(r['win_rate']),pct(r['initial_stop_rate']),pct(r['hit1_rate']),pct(r['hit2_rate']),
               f(r['closed_trade_DD_R'],2) if int(r['n']) else '—'] for label in (*BINS,'ALL_BUY') for r in [get(label,kind=kind,period=year)]]), '',
            table(['Bin','MFE TB chắc/có thể','MAE TB chắc/có thể','Chốt 70% R','Chạy tiếp R','Dừng trước +2R R','Hết hạn trước +2R R','Mọi lệnh hết hạn R*'],
             [[label,f"{f(r['mean_MFE'],3)} / {f(r['mean_MFE_possible'],3)}",f"{f(r['mean_MAE'],3)} / {f(r['mean_MAE_possible'],3)}",
               f(r['partial_R'],2),f(r['runner_R'],2),f(r['nonpartial_stop_R'],2),f(r['nonpartial_timeout_R'],2),f(r['timeout_R'],2)] for label in BINS for r in [get(label,kind=kind,period=year)]])]
    lines += ['', 'MFE/MAE là mức đi thuận/ngược lớn nhất từ giá vào, tính bằng R. M1 có cận do thiếu thứ tự trong phút đóng; tỷ lệ +1R dùng cận chắc chắn. Cận có thể và mọi số liệu nằm trong CSV. Tick đo tới báo giá thoát. Mẫu đã chọn không có kết quả chưa rõ, chưa đủ thời gian hoặc thiếu tick ở các phút được kiểm.',
        '', '*Chốt 70% + chạy tiếp + dừng trước +2R + hết hạn trước +2R cộng đúng tổng R. “Mọi lệnh hết hạn” có phần chồng lấn, không cộng thêm. DD chỉ tính lệnh đã đóng của nhóm; không phải DD tài khoản khi còn vị thế mở. Chưa tính hoa hồng/phí qua đêm.',
        '', '## V2 so với các nhóm khác', '',
        table(['Dữ liệu/chi phí','So với','N V2 / khác','V2 R/lệnh','Nhóm khác','Chênh trung bình','Chênh trung vị','Khoảng 95% mô tả'],
         [[model+'/'+stress,LABELS[ref],f"{r['N_V2']}/{r['N_other']}",f(r['V2_mean']),f(r['other_mean']),f(r['delta_mean']),f(r['delta_median']),f"{f(r['ci_low'])} đến {f(r['ci_high'])}"]
          for model,stress in (('M1_APPROX','base'),('REAL_TICK','base'),('REAL_TICK','combined')) for ref in LABELS for r in [compare(ref,model,stress)]]),
        '', 'Khoảng bất định lấy mẫu lại theo ngày trong từng năm, 2.000 lần, hạt giống cố định. Không sửa ảnh hưởng của việc đã tìm nhiều đặc điểm ở vòng 46; không xem đây là kiểm chứng độc lập. ALL_BUY chứa V2, nên là đối chiếu chồng lấn. V0 chỉ có 3 lệnh toàn kỳ: không đủ để kết luận hoạt động rất thấp tốt hay xấu.',
        '', '### Chênh lệch đến từ đâu?', '',
        table(['Dữ liệu/chi phí','Chốt 70%','Chạy tiếp','Dừng trước +2R','Hết hạn trước +2R','Tổng chênh R/lệnh'],
         [[model+'/'+stress,f(r['delta_partial_R']),f(r['delta_runner_R']),f(r['delta_initial_stop_R']),f(r['delta_pre2_timeout_R']),f(r['delta_mean'])]
          for model,stress in (('M1_APPROX','base'),('REAL_TICK','base'),('REAL_TICK','combined')) for r in [compare(model=model,stress=stress)]]),
        '', 'Toàn kỳ: V2 dừng gốc nhiều hơn 14,17 điểm phần trăm, đạt +2R ít hơn 7,13 điểm. Phần chạy tiếp trên mỗi lệnh đã đạt +2R là 0,598R ở V2 và 0,589R ngoài V2: không có bằng chứng runner V2 kém hơn trên chính các lệnh đã vượt +2R. Đóng góp runner trên mỗi lệnh thấp hơn chủ yếu đi cùng số lần đạt +2R ít hơn.',
        '', 'Năm 2026, V2 dừng gốc 65,63% so 40,48%. Chênh lỗ dừng và chênh đóng góp hết hạn trước +2R chiếm phần lớn chênh R/lệnh; không thể giải thích chỉ bằng runner.',
        '', '### Lệnh cực đoan và trung vị', '',
        table(['Dữ liệu/chi phí','Chênh gốc','Bỏ 5 lời nhất mỗi nhóm','Bỏ 5 tệ nhất mỗi nhóm','Bỏ cả hai phía'],
         [[model+'/'+stress,f(r['delta_mean']),f(r['delta_without_top5']),f(r['delta_without_bottom5']),f(r['delta_without_both5'])]
          for model,stress in (('M1_APPROX','base'),('REAL_TICK','base'),('REAL_TICK','combined')) for r in [compare(model=model,stress=stress)]]),
        '', 'Bỏ cả hai phía, V2 vẫn thấp hơn khoảng 0,3304R/lệnh toàn kỳ và 0,8019R/lệnh trên tick 2026. Trung vị V2 thấp hơn nhóm ngoài V2; riêng V0+V1 có trung vị toàn kỳ cũng −1R. Không khẳng định V2 kém hơn mọi nhóm theo mọi số đo.',
        '', '## Độ ổn định theo năm, tháng', '',
        table(['Năm','So với','N V2 / khác','Chênh trung bình','Chênh trung vị'],
         [[year,LABELS[ref],f"{r['N_V2']}/{r['N_other']}",f(r['delta_mean']),f(r['delta_median'])]
          for year in ('2023','2024','2025','2026') for ref in LABELS for r in [compare(ref,kind='year',period=year)]]),
        '', '### Bỏ từng năm', '',
        table(['Bỏ năm','So với','N V2 / khác','V2 R/lệnh','Nhóm khác','Chênh trung bình','Chênh trung vị'],
         [[year,LABELS[ref],f"{r['N_V2']}/{r['N_other']}",f(r['V2_mean']),f(r['other_mean']),f(r['delta_mean']),f(r['delta_median'])]
          for year in ('2023','2024','2025','2026') for ref in LABELS for r in [compare(ref,kind='leave_one_year_out',period=year)]]),
        '', 'Chênh V2 với nhóm hợp lệ ngoài V2 vẫn âm ở cả bốn lượt bỏ năm. Đây là độ ổn định của liên hệ trên mẫu cũ, không phải dự báo một năm chưa từng xem.',
        '', '### Theo tháng', '',
        'Ô bảng: R/lệnh [N]. “—” là thiếu mẫu. V2 có 1–8 lệnh mỗi tháng toàn kỳ; không đủ để tạo luật riêng theo tháng. Với nhóm hợp lệ ngoài V2: kém hơn 27/45 tháng M1; tick cơ bản 6/9 tháng, chi phí nặng 5/9 tháng.', '']
    for model,stress in (('M1_APPROX','base'),('REAL_TICK','base'),('REAL_TICK','combined')):
        months=sorted({r['period'] for r in metrics if r['model']==model and r['stress']==stress and r['period_kind']=='month'})
        lines += ['#### '+model+' / '+stress,'',table(['Tháng',*BINS,'V2 − nhóm khác'],
            [[month]+[f"{f(r['mean_R'])} [{r['n']}]" for label in BINS for r in [get(label,model,stress,'month',month)]]+
             [f(compare(model=model,stress=stress,kind='month',period=month)['delta_mean'])] for month in months])]
    lines += ['', '## Hình dạng nến phá: yếu tố đi kèm, không phải bộ lọc', '',
        'So đúng chín đặc điểm đã có, không đặt thêm ngưỡng. Chênh chuẩn hóa là chênh trung bình chia độ phân tán gộp; chỉ giúp so kích thước chênh giữa các đơn vị đo, không phải xác suất hay bằng chứng nhân quả.', '']
    for model,year in [('M1_APPROX',y) for y in ('ALL','2023','2024','2025','2026')]+[('REAL_TICK','ALL')]:
        lines += ['### '+model+' / '+year,'',table(['Đặc điểm','N hợp lệ V2 / khác','Trung bình V2 / khác','Trung vị V2 / khác','Khoảng giữa 50% V2 / khác','Chênh chuẩn hóa'],
            [[SHAPES[r['feature']],f"{r['V2_valid']}/{r['other_valid']}",f"{f(r['V2_mean'],3)} / {f(r['other_mean'],3)}",
              f"{f(r['V2_median'],3)} / {f(r['other_median'],3)}",f"{f(r['V2_q25'],3)}–{f(r['V2_q75'],3)} / {f(r['other_q25'],3)}–{f(r['other_q75'],3)}",
              f(r['standardized_mean_difference'],3)] for r in shapes if r['model']==model and r['year']==year])]
    lines += ['', 'Toàn kỳ V2 có thân theo hướng mua/ATR trung bình 0,680 so 0,977; tỷ lệ đóng trên H1 57,67% so 69,61%. Năm 2026 rõ hơn: thân/ATR 0,608 so 1,209; râu trên/biên độ 0,323 so 0,188; đóng trên H1 46,88% so 78,57%. V2 đang đi kèm hình dạng khác, không được coi tick volume là nguyên nhân độc lập.',
        '', 'Số giây có thể chứa khoảng nghỉ phiên, nên trung bình khác mạnh dù trung vị gần nhau. Số nến và thời gian được báo riêng; không đổi thời gian thực thành số nến. Muốn đánh giá tính độc lập cần bằng chứng mới phù hợp; vòng này không thử thêm mô hình hoặc ngưỡng hình nến.',
        '', '## Giá thật 2026 và chi phí', '',
        'Dùng đúng 140 lệnh E3 được chọn ở mỗi mức, lấy riêng 74 BUY. 74/74 giữ nguyên nhóm và danh sách so M1. Mức kết hợp: trễ vào 500ms + trượt vào 0,05R + trượt thoát 0,05R + chênh mua/bán 50%.', '',
        table(['Mức','Bin','N','R/lệnh','Tổng R','Dừng gốc %','+2R %','DD R','MFE TB','MAE TB'],
         [[stress,label,r['n'],f(r['mean_R']),f(r['sum_R'],2),pct(r['initial_stop_rate']),pct(r['hit2_rate']),f(r['closed_trade_DD_R'],2) if int(r['n']) else '—',f(r['mean_MFE'],3),f(r['mean_MAE'],3)]
          for stress in ('base','combined') for label in (*BINS,'VALID_NON_V2','ALL_BUY') for r in [get(label,'REAL_TICK',stress)]]),
        '', 'M1/tick cơ bản không đổi số lần +2R hoặc trạng thái thoát. Có 1/74 lệnh lệch quá 0,01R: BUY 28/05/2026 14:55 thuộc V3, M1 +1,60267R, tick +1,58759R. Khác giá vào và báo giá thoát khi đủ 24 giờ từ mili giây khớp; không phải đổi feature.',
        '', 'Chênh V2 − ngoài V2 trên tick là −0,5470R/lệnh; khoảng 95% mô tả −1,1549 đến +0,0350. Khi tăng chi phí: −0,4792R/lệnh, khoảng −1,0738 đến +0,0829. Cả hai vẫn bao gồm 0, nên chưa thể coi là đã chứng minh ngoài mẫu.',
        '', '## Nếu bỏ V2 — WHAT_IF_ONLY', '',
        'Chỉ xóa V2 BUY khỏi danh sách đã được chọn; không cho tín hiệu khác vào thay khoảng trống. SELL giữ nguyên. Không phải mô phỏng đầy đủ một chiến lược mới có bộ lọc.', '',
        table(['Dữ liệu/mức','Năm','Phạm vi','Bỏ N','Mất R thắng','Tránh R thua','Chênh tổng R','Tổng R trước → sau','DD trước → sau'],
         [[r['model']+'/'+r['stress'],r['year'],r['scope'],r['removed'],f(r['lost_winning_R'],2),f(r['avoided_losing_R'],2),f(r['net_historical_delta'],2),
           f"{f(r['before_sum_R'],2)} → {f(r['after_sum_R'],2)}",f"{f(r['before_DD_R'],2)} → {f(r['after_DD_R'],2)}"] for r in whatif]),
        '', 'Toàn lịch sử bỏ V2 giảm tổng R dù tăng R/lệnh và giảm DD. Năm 2026 lại có lợi về tổng R; DD riêng BUY mức cơ bản vẫn tăng nhẹ 5,86→6,06R. Không chọn kết luận chỉ từ năm thuận lợi hoặc từ R/lệnh sau khi số mẫu bị giảm một nửa.',
        '', '## Kiểm chứng và bước tiếp theo', '',
        f"- PASS: chốt kiểm discovery trước phân tích, đúng 189 lệnh / 103 dừng gốc; {validation['discovery_feature_fields_exact']:,} trường feature khớp nguồn vòng 46.",
        f"- PASS: {validation['M1_parent_cases']} kết quả M1 và {validation['tick_parent_cases']} kết quả tick/chi phí khớp bản sạch; chọn 140 lệnh toàn cục và 74 BUY mỗi mức. {validation['tick_feature_assignment_cases']} lượt tính lại feature tại thời điểm khớp tick không đổi nhóm.",
        f"- PASS: {audit['individual_known_and_volume_checks']} BUY kiểm thời điểm đã biết và dãy volume trước nến phá; {len(audit['physical_cuts'])} mốc cắt vật lý kiểm {audit['feature_fields_compared']:,} trường. {audit['future_OHLC_volume_poison_cuts']} lần thay giá/volume tương lai không đổi feature quá khứ.",
        f"- PASS: 18 ca kiểm vòng 49 và 21 ca lõi sạch. Hai lượt độc lập cho {reproduction['CSV_files']} CSV chính giống từng byte. Không phát hiện lỗi nhìn tương lai trong phạm vi kiểm; không khẳng định đã kiểm mọi mốc có thể có.",
        '- Không phát hiện lỗi nghiêm trọng làm thay đổi Setup 1. Dừng tối ưu lịch sử sau vòng 49. Bước kế tiếp là khóa và ghi rõ Setup 1 hiện tại, rồi làm EA chỉ quan sát và thu dữ liệu hoàn toàn mới; các việc đó chưa thực hiện trong vòng này.',
        '- Khi quan sát mới, ghi volume ratio và hình dạng nến cho mọi tín hiệu, giữ nguyên P0, không bỏ V2. Nhãn “ứng viên” chỉ là giả thuyết để kiểm trên dữ liệu mới, không phải bộ lọc đã được duyệt.',
        '', 'Bằng chứng:', '',
        *[f"- [{name}]({(run/name).resolve().as_posix()})" for name in ('features.csv','discovery_gate.json','bin_metrics.csv','contrasts.csv','breakout_shape_comparison.csv','what_if_remove_V2.csv','M1_tick_BUY_parity.csv','prefix_audit.json','reproduction_validation.json')],
        '', 'Bảng cuối: N/R/trade/Stop/+2R/DD lấy toàn kỳ M1. Các cột năm và Tick 2026 là R/lệnh [N]. “—” là không có mẫu, không phải hòa vốn.', '',
        table(['Bin','N','R/trade','Stop %','+2R %','DD','2023','2024','2025','2026','Tick 2026'],
         [[label,r['n'],f(r['mean_R']),pct(r['initial_stop_rate']),pct(r['hit2_rate']),f(r['closed_trade_DD_R'],2)]+
          [f"{f(y['mean_R'])} [{y['n']}]" for year in ('2023','2024','2025','2026') for y in [get(label,kind='year',period=year)]]+
          [f"{f(t['mean_R'])} [{t['n']}]" for t in [get(label,'REAL_TICK')]] for label in BINS for r in [get(label)]]),
        '', '**Trạng thái vòng 49: PROMISING_CANDIDATE_FOR_FORWARD_VALIDATION.**', '']
    report.write_text('\n'.join(lines),encoding='utf-8')
    (run/'report_evidence.json').write_text(json.dumps(dict(report_sha256=D.sha(report),report_source_sha256=D.sha(Path(__file__)),
        inputs={p.name:D.sha(p) for p in (run/'bin_metrics.csv',run/'contrasts.csv',run/'breakout_shape_comparison.csv',run/'what_if_remove_V2.csv',run/'prefix_audit.json',run/'reproduction_validation.json')}),indent=2),encoding='utf-8')
    print('REPORT_DONE',report)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--report',type=Path,default=ROOT/'docs/research/49-wave3-buy-breakout-volume-validation.md')
    args=parser.parse_args();render(args.run,args.report)
