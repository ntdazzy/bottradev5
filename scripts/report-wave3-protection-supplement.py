"""Append the user's detailed round-47 requirements without replacing legacy evidence."""
import argparse
import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('round47',ROOT/'scripts/report-wave3-protection.py')
R=importlib.util.module_from_spec(spec);spec.loader.exec_module(R);D=R.D
LABELS={'ALL_REACHED_1R':'Từng đạt +1R','RETURN_ORIGINAL_STOP_BEFORE_2R':'Về dừng gốc trước +2R',
    'RETURN_ORIGINAL_STOP_ANY_TIME':'Về dừng gốc, kể cả sau +2R','REACHED_1_5R':'Đạt +1,5R',
    'REACHED_2R':'Đạt +2R','EXCEEDED_3R':'Vượt +3R','RUNNER_EXIT_PRICE_AT_LEAST_5R':'Phần chạy tiếp thoát từ +5R'}


def render(run,base_report,report):
    metrics=D.read(run/'supplement_metrics.csv');groups=D.read(run/'path_groups.csv');rescues=D.read(run/'rescue_metrics.csv')
    def get(v,model='M1_APPROX',stress='base',side='ALL',year='ALL',basis='ACTUAL_QUOTES'):
        kind='all' if year=='ALL' else 'year'
        return next(r for r in metrics if (r['basis'],r['model'],r['stress'],r['variant'],r['side'],r['period_kind'],r['period'])==(basis,model,stress,v,side,kind,year))
    def rescue(v,model='M1_APPROX',stress='base',side='ALL',year='ALL'):
        return next(r for r in rescues if (r['basis'],r['model'],r['stress'],r['variant'],r['side'],r['year'])==('ACTUAL_QUOTES',model,stress,v,side,year))
    f=R.f;table=R.table
    text=base_report.read_text(encoding='utf-8')
    if '## Bổ sung theo yêu cầu chi tiết' in text:raise RuntimeError('Base report already contains supplement')
    lines=['','## Bổ sung theo yêu cầu chi tiết — chốt theo giá có thể khớp','',
        '**Các bảng phía trên giữ cách tính cũ để kiểm khớp. Các bảng dưới đây dùng giá chốt phần thực có thể khớp theo lựa chọn đã được chủ dự án xác nhận. Không đổi tín hiệu, mức +1R/+2R hoặc tỷ trọng.**', '',
        '- P0 cũ đã khớp đủ 1.065 trường hợp M1 và 2.585 trường hợp tick/chi phí với bản sạch. Chỉ sau khi kiểm này đạt mới lập bảng giá chốt mới.',
        '- Trên 140 lệnh P0 giá thật 2026, cả 43 lần chốt +2R đều có báo giá đầu tiên vượt ngưỡng. Dùng giá đó làm tổng R tăng từ **29,1857R lên 29,4564R**. Đây là chênh cách tính giá khớp, không phải lợi thế từ bảo vệ sau +1R.',
        '- Giá thật: dùng thẳng Bid khi mua, Ask khi bán; lấy báo giá đầu tiên đủ điều kiện trong đúng thời điểm sự kiện. Nếu nhiều báo giá trùng mili giây, giữ nguyên thứ tự nguồn. Trượt thoát trừ theo từng phần khối lượng.',
        '- M1: nếu chốt ở đầu phút thì dùng giá mở có thể khớp theo quy ước chênh giá M1. Nếu chốt bên trong phút, vẫn chỉ là xấp xỉ tại ngưỡng vì không có thứ tự báo giá. Không gắn nhãn giá thật cho phần này.',
        '- Chỉ tiền đã chốt của từng phần thay đổi. Rủi ro gốc, mục tiêu, tỷ trọng còn mở, dừng, thời hạn, MFE/MAE và danh sách lệnh đều đã được đối chiếu không đổi. Bộ quản lý không dùng lãi đã chốt để quyết định giữ/đóng lệnh.',
        '', '### Bảng theo giá chốt mới', '',
        table(['Dữ liệu','Bản','N rõ/tất cả','R/lệnh','Tổng R','DD R','Thắng %','Dừng gốc trước +2R %','Đạt +1R %','Đạt +2R %','Đóng góp chạy tiếp R','Đóng góp hết hạn R'],
         [[model,v,f"{r['resolved']}/{r['n']}",f(r['mean_R']),f(r['sum_R'],2),f(r['closed_trade_DD_R'],2),
           f(100*float(r['win_rate']),1),f(100*float(r['initial_stop_rate']),1),f(100*float(r['hit1_rate']),1),
           f(100*float(r['hit2_rate']),1),f(r['runner_R'],2),f(r['timeout_R'],2)]
          for model in ('M1_APPROX','REAL_TICK') for v in R.VARIANTS for r in [get(v,model)]]),
        '', 'Tỷ lệ thắng/dừng gốc/+2R lấy trên số lệnh đã rõ; tỷ lệ +1R chắc chắn lấy trên tất cả lệnh được chọn. Cột hết hạn bao gồm lãi đã chốt của chính lệnh đó, không cộng thêm vào các thành phần tiền lời.',
        '', '### Mua/bán và năm', '',
        table(['Dữ liệu','Năm','Chiều','Bản','N rõ/tất cả','R/lệnh','Tổng R','DD R','Dừng mới phát sinh'],
         [[model,y,side,v,f"{r['resolved']}/{r['n']}",f(r['mean_R']),f(r['sum_R'],2),f(r['closed_trade_DD_R'],2),r['new_stop_count']]
          for model in ('M1_APPROX','REAL_TICK') for y in (('ALL','2023','2024','2025','2026') if model=='M1_APPROX' else ('2026',))
          for side in ('ALL','BUY','SELL') for v in R.VARIANTS for r in [get(v,model,side=side,year=y)]]),
        '', '“Dừng mới” = phương án đóng tại dừng sớm hơn P0 trên cùng tín hiệu. Bảng trên tính các lệnh phương án thực sự chọn; bảng cứu lỗ bên dưới dùng cố định danh sách P0. Không so hai số mẫu này như một nhóm duy nhất.',
        '', '### Cứu lỗ, mất lãi và chênh ròng', '',
        'Cứu lỗ: cộng phần cải thiện trên mọi lệnh P0 thua, gồm cả lệnh hết hạn âm. Mất lãi: cộng phần giảm trên các lệnh P0 thắng. Với P3, mất lãi có thể do giảm khối lượng chạy tiếp, không phải đóng sớm.', '',
        table(['Dữ liệu/chi phí','Chiều','Bản','Cặp rõ/chưa rõ','Cứu đúng −1R / dừng gốc khớp thực','R cứu','R mất ở lệnh thắng','Cứu − mất','Lỗ xấu thêm','Lãi cải thiện thêm','Chênh cặp đủ','Dừng mới','Mất +2R','Lệnh thắng bị cắt sớm'],
         [[model+'/'+stress,side,v,f"{r['resolved']}/{r['unknown']}",f"{r['saved_exact_minus1']}/{r['saved_full_stop']}",
           f(r['rescued_loss_R'],2),f(r['lost_winner_R'],2),f(r['net_rescue_minus_winners_R'],2),f(r['worsened_loss_R'],2),
           f(r['improved_winner_R'],2),f(r['paired_delta_R'],2),r['new_stops'],r['killed_hit2'],r['killed_winner']]
          for model,stress in (('M1_APPROX','base'),('REAL_TICK','base'),('REAL_TICK','combined'))
          for side in ('ALL','BUY','SELL') for v in R.VARIANTS[1:] for r in [rescue(v,model,stress,side)]]),
        '', 'Chênh cặp đủ = R cứu − R mất ở lệnh thắng − lỗ xấu thêm + lãi cải thiện thêm + thay đổi từ lệnh P0 hòa vốn. CSV lưu riêng chi phí cắt sớm lệnh thắng, cùng từng lệnh để truy ngược. Trên tick, lệnh dừng thường thấp hơn đúng −1R vì giá xuyên mức dừng; vì vậy cột “dừng gốc khớp thực” mới bao gồm đủ các lệnh được cứu bớt lỗ.',
        '', '### Đường giá sau +1R', '',
        'Nhóm được xác định theo đường giá P0 tới lúc P0 đóng. Sau đó đối chiếu P1/P2/P3 trên đúng các tín hiệu đó. Nhóm chồng lấn: đạt +2R cũng nằm trong nhóm đạt +1,5R. Đây là phân tích sau lệnh, không đưa vào điều kiện vào lệnh.',
        '', '“Phần chạy tiếp lớn” ở đây là giá thoát của phần còn lại từ +5R, không phải tổng lãi cả nhóm vị thế bằng +5R. “Về dừng gốc” gồm cả lệnh đã chốt +2R rồi phần còn lại mới quay về dừng gốc; bảng tách riêng trường hợp trước +2R.', '']
    for model in ('M1_APPROX','REAL_TICK'):
        lines += ['#### '+model,'',table(['Năm','Chiều','Nhóm theo P0','N chắc/có thể','P0 R/lệnh','P1 R/lệnh [rõ]','P2 R/lệnh [rõ]','P3 R/lệnh [rõ]'],
            [[year,side,LABELS[group],f"{g[0]['certain_P0_samples']}/{g[0]['possible_P0_samples']}",f(g[0]['mean_R']),
              *[f"{f(x['mean_R'])} [{x['resolved']}]" for x in g[1:]]]
             for year in (('ALL','2023','2024','2025','2026') if model=='M1_APPROX' else ('2026',))
             for side in ('ALL','BUY','SELL') for group in LABELS
             for g in [[next(r for r in groups if (r['basis'],r['model'],r['year'],r['side'],r['group'],r['variant'])==('ACTUAL_QUOTES',model,year,side,group,v)) for v in R.VARIANTS]]])]
    lines += ['', 'Trên M1: 60/325 lệnh đã đạt +1R quay về dừng gốc trước +2R (18,5%); 176/325 đạt +2R (54,2%). Trên giá thật 2026: 7/66 về dừng gốc (10,6%); 43/66 đạt +2R (65,2%). Các nhóm cho biết giá thường đi tiếp hay quay lại sau +1R. Chúng không chứng minh +1R là ngưỡng tối ưu hoặc có ý nghĩa phổ quát; vòng này không thử thêm ngưỡng.',
        '', '### Giá thật và toàn bộ mức chi phí', '',
        table(['Chi phí','Chiều','Bản','N','R/lệnh','Tổng R','DD R','Dừng mới'],
         [[stress,side,v,r['resolved'],f(r['mean_R']),f(r['sum_R'],2),f(r['closed_trade_DD_R'],2),r['new_stop_count']]
          for stress in ('base','delay100','delay250','delay500','entry002','entry005','exit002','exit005','spread125','spread150','combined')
          for side in ('ALL','BUY','SELL') for v in R.VARIANTS for r in [get(v,'REAL_TICK',stress,side)]]),
        '', 'Tất cả số đo theo **tháng × mua/bán × phương án × chi phí**, cho cả cách tính cũ và mới, nằm trong `supplement_metrics.csv`. Không chỉ chọn tháng tốt để trình bày. Nhóm đường giá ở `path_groups.csv`; R cứu/mất theo năm ở `rescue_metrics.csv`; chi tiết từng lệnh ở `rescue_pairs.csv`.',
        '', '### Kiểm chứng phần bổ sung', '',
        '- 10 ca kiểm mới về giá khớp/nhảy giá/tỷ trọng/chi phí/thứ tự báo giá đạt; 38 ca kiểm lõi và quản lý trước đó vẫn đạt.',
        '- P0 theo cách cũ khớp đủ 3.650 trường hợp trước khi so sánh. Đã đối chiếu toàn bộ 14.600 bản ghi: điểm vào, rủi ro, dừng, thời hạn, thời điểm đóng, trạng thái và danh sách lệnh không đổi.',
        '- 5.429 khoản chốt được kiểm tại đúng thời điểm báo giá, gồm kiểm cắt dữ liệu để báo giá sau đó không thay giá chốt trước đó. Thiếu báo giá đúng sự kiện thì công cụ báo lỗi, không tự dùng mức ngưỡng.',
        '- Hai lượt tính độc lập phải có tất cả CSV đầu ra giống từng byte; bằng chứng ở `reproduction_validation.json`. Mã/dữ liệu và từng bảng lưu mã băm trong `supplement_manifest.json`.',
        '- Thời điểm quản lý và đường dừng dùng bằng chứng kiểm cắt toàn bộ tín hiệu/trạng thái của vòng 47 phía trên. Phần bổ sung chỉ tính lại tiền chốt, không lặp lại hoặc thay các quyết định đó.',
        '', '### Đối chiếu cuối vòng', '',
        '- A–D: P1 giảm sụt giảm toàn lịch sử M1 nhưng lợi ích không đều theo năm; mua/bán phản ứng khác nhau. Giá thật 2026 vẫn không cho thấy cả danh mục P1 vượt P0 ở mức cơ bản. P2/P3 chưa cải thiện đủ.',
        '- E: cứu nhiều lệnh thua không đồng nghĩa tăng tổng R. Bảng cặp giá thật cho thấy phần R mất từ lệnh thắng vẫn lớn hơn phần cứu được; P3 mất lãi do bán bớt sớm.',
        '- F: với chi phí nặng, mức tăng nhỏ của danh mục P1 gắn với đổi danh sách lệnh, trong khi so cố định danh sách P0 vẫn kém. Phần mua vẫn âm. Chưa có lợi thế độc lập đã được chứng minh.',
        '- G: đã báo loại năm lệnh lời lớn nhất và loại năm cải thiện lớn nhất ở phần trước; kiểm thêm dưới đây trên cách chốt giá thực. Không chọn phương án bằng trung bình R cao nhất.',
        '- H: **chưa đủ bằng chứng thay H70 hiện tại**. Nếu tiếp tục, chỉ ghi song song P1 với P0 trên dữ liệu mới, giữ nguyên +1R và các tỷ trọng. Không đổi MASTER SPEC, không viết EA.', '',
        table(['Bản','Tick cơ bản: tổng R bỏ 5 lệnh lời nhất','Chi phí nặng: tổng R bỏ 5 lệnh lời nhất'],
         [[v,f(get(v,'REAL_TICK')['without_top5_R'],2),f(get(v,'REAL_TICK','combined')['without_top5_R'],2)] for v in R.VARIANTS]),
        '', 'Bảng cuối: R/trade, Total R, DD, BUY, SELL lấy từ M1 có sửa giá chốt tại đầu phút; BUY/SELL là R/lệnh. Tick 2026 và Stress là R/lệnh theo Bid/Ask thật, lần lượt mức cơ bản và mức kết hợp nặng nhất. M1 vẫn có 2 lệnh chưa rõ ở P1, 8 ở P2, không cộng R của chúng.', '',
        table(['Variant','R/trade','Total R','DD','BUY','SELL','Tick 2026','Stress','Kết luận'],
         [[v,f(get(v)['mean_R']),f(get(v)['sum_R'],2),f(get(v)['closed_trade_DD_R'],2),f(get(v,side='BUY')['mean_R']),
           f(get(v,side='SELL')['mean_R']),f(get(v,'REAL_TICK')['mean_R']),f(get(v,'REAL_TICK','combined')['mean_R']),
           'Giữ bản chính' if v=='P0' else 'Theo dõi thêm, chưa thay P0' if v=='P1' else 'Chưa cải thiện đủ'] for v in R.VARIANTS]),
        '', '**Trạng thái vòng 47: KEEP_P0.**', '']
    note='> Cập nhật: phần bổ sung cuối tài liệu dùng giá chốt thực có thể khớp, theo lựa chọn đã được xác nhận. Phần cũ giữ để đối chiếu. Kết luận vòng 47: KEEP_P0.\n\n'
    report.write_text(note+text+'\n'.join(lines),encoding='utf-8')
    evidence=dict(base_report_sha256=D.sha(base_report),report_sha256=D.sha(report),
        report_script_sha256=D.sha(Path(__file__)),source_metrics_sha256=D.sha(run/'supplement_metrics.csv'))
    (run/'supplement_report_evidence.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
    print('REPORT_SUPPLEMENT',report)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--base-report',type=Path,required=True);parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args();render(args.run,args.base_report,args.report)
