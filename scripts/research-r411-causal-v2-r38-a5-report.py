#!/usr/bin/env python
"""R411 doc 38 / A5 — compose A5-regimes.md from A5_numbers.json (written by research-r411-causal-v2-r38-a5-regimes.py).

Keeps section 0 (declarations written before any outcome was computed) verbatim from the existing md,
then appends result sections. Every table cell is rendered from the JSON, never typed by hand.
Research only: no orders, no MT5, no git.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "local" / "r411-causal-v2-r38"
MD = OUT / "A5-regimes.md"
D = json.loads((OUT / "A5_numbers.json").read_text(encoding="utf-8"))
NUM = D["numbers"]
YRS = ("2023", "2024", "2025", "2026")


def ok(x):
    return x is not None and isinstance(x, (int, float)) and math.isfinite(x)


def vn(x, d=3, sign=True):
    if not ok(x):
        return "–"
    s = f"{x:+.{d}f}" if sign else f"{x:.{d}f}"
    return s.replace("-", "−").replace(".", ",")


def full(c):
    if not c or c.get("n", 0) == 0:
        return "–"
    return (f"{vn(c['mean'])} ({c['n']})<br>{c['win'] * 100:.0f}% · DD {vn(c['dd'], 1, False)}"
            f"<br>[{vn(c['lo'], 2)}; {vn(c['hi'], 2)}]")


def eff4(rs):
    e = [rs[y].get("eff") for y in YRS]
    s = [(1 if v > 0 else -1) for v in e if ok(v)]
    tag = ""
    if len(s) == 4 and (all(v > 0 for v in s) or all(v < 0 for v in s)):
        tag = " **4/4**"
    return " / ".join(vn(v, 2) for v in e) + tag


def tbl(src, rows, tick_key=None, eff=True):
    """rows: list of (pop, band, label_override_or_None)."""
    hdr = "| Nhóm | Dải | 2023 | 2024 | 2025 | 2026 | Cả kỳ |"
    sep = "|---|---|---|---|---|---|---|"
    if eff:
        hdr += " Hiệu ứng so phần còn lại 23/24/25/26 |"
        sep += "---|"
    if tick_key:
        hdr += " Tick 2026: dải / phần còn lại (n) |"
        sep += "---|"
    out = [hdr, sep]
    for pop, band, lab in rows:
        rs = src[pop][band]
        line = f"| {pop} | {lab or band} | " + " | ".join(full(rs[y]) for y in YRS + ("all",)) + " |"
        if eff:
            line += f" {eff4(rs)} |"
        if tick_key:
            tk = D["tick"].get(tick_key, {}).get(pop, {}).get(band, {}) if pop in ("CORE", "GRADED") else {}
            line += (f" {vn(tk['tick'])} / {vn(tk['rest_tick'])} ({tk['n']}) |" if tk.get("n") else " – |")
        out.append(line)
    return "\n".join(out) + "\n"


def R(key):
    return D["results"][key]


def rows(pops, bands):
    return [(p, b, None) for p in pops for b in bands]


def bands_of(key):
    return list(R(key)["ALL"].keys())


def sel_table(only_survivors):
    L = ["| Cách chia | Nhóm | Chọn | Dải | KHÁM PHÁ: R (n) · hiệu ứng | 2025: R (n) · hiệu ứng | 2026: R (n) · hiệu ứng | Sống sót | Cùng dấu 4 năm | Tick 2026 dải / còn lại (n) |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for r in NUM["selections"]:
        if only_survivors and not r["survive"]:
            continue
        tk = f"{vn(r['tick'])} / {vn(r['tick_rest'])} ({r['tick_n']})" if r["tick_n"] else "–"
        L.append(f"| {r['part']} | {r['pop']} | {r['which']} | {r['band']} | {vn(r['mD'])} ({r['nD']}) · {vn(r['effD'], 2)} | "
                 f"{vn(r['mV'])} ({r['nV']}) · {vn(r['effV'], 2)} | {vn(r['mH'])} ({r['nH']}) · {vn(r['effH'], 2)} | "
                 f"{'có' if r['survive'] else 'không'} | {'có' if r['same4'] else 'không'} | {tk} |")
    return "\n".join(L) + "\n"


def bs_table(lab_al, pops=("CORE", "GRADED", "ALL")):
    L = ["| Nhóm | Trạng thái xu hướng | 2023: BUY / SELL | 2024 | 2025 | 2026 | Cả kỳ | BUY − SELL 23/24/25/26 |",
         "|---|---|---|---|---|---|---|---|"]
    for pn in pops:
        for st, row in D["bs"][lab_al][pn].items():
            if not row:
                continue
            cells, diffs = [], []
            for per in YRS + ("all",):
                v = row.get(per)
                if v:
                    cells.append(f"{vn(v[0], 2)} ({v[1]}) / {vn(v[2], 2)} ({v[3]})")
                    if per != "all":
                        diffs.append(v[0] - v[2])
                else:
                    cells.append("–")
            tag = " **4/4**" if len(diffs) == 4 and (all(x > 0 for x in diffs) or all(x < 0 for x in diffs)) else ""
            L.append(f"| {pn} | {st} | " + " | ".join(cells) + " | " + " / ".join(vn(x, 2) for x in diffs) + tag + " |")
    return "\n".join(L) + "\n"


def side_lab_table():
    L = ["| Nhóm | Chiều | Kỳ | n | % nến M5 chạm đóng xuyên B (nhãn) | R khi giữ B | R khi xuyên B | Xuyên B xa nhất 30 phút (trung vị, ATR) | Gross R |",
         "|---|---|---|---|---|---|---|---|---|"]
    for pn in ("CORE", "ALL"):
        for sn in ("BUY", "SELL"):
            for per in YRS + ("all",):
                c = NUM["side_lab"][pn].get(f"{sn}_{per}")
                if c:
                    L.append(f"| {pn} | {sn} | {per} | {c['n']} | {c['through'] * 100:.0f}% | {vn(c['R_through0'])} | "
                             f"{vn(c['R_through1'])} | {vn(c['pen30'], 2, False)} | {vn(c['gross'])} |")
    return "\n".join(L) + "\n"


def fdiag_table(pops=("CORE", "ALL")):
    L = ["| Nhóm | zone_far_atr | n | % dừng lỗ | % dừng lỗ mà râu xa nến B chưa bị chạm trong 30 phút | % chạm râu xa trước khi thoát | Phần lỗ (R) / phần số lệnh |",
         "|---|---|---|---|---|---|---|"]
    for pn in pops:
        for lab, v in D["fdiag"][pn].items():
            c = v["all"]
            ls = NUM["loss_share"][pn][lab]
            ns = NUM["loss_share"][pn]["_n_share"][lab]
            L.append(f"| {pn} | {lab} | {c['n']} | {c['sl_share'] * 100:.0f}% | {c['sl_far_held'] * 100:.0f}% | "
                     f"{c['hit_far'] * 100:.0f}% | {ls * 100:.0f}% / {ns * 100:.0f}% |")
    return "\n".join(L) + "\n"


def art_table():
    L = ["| Khối giờ | n (ALL) | Phá A cùng phút | Phút T mở đã bên kia B | ≤ 14 phút sau mở lại | Spread phút T trung bình (R) | Spread p90 (R) | Chi phí net − gross (R) |",
         "|---|---|---|---|---|---|---|---|"]
    for lab, a in NUM["art"].items():
        L.append(f"| {lab} | {a['n_all']} | {a['fresh_after_T']} | {a['open_beyond']} | {a['reopen15']} | "
                 f"{vn(a['post_sp_mean'], 3, False)} | {vn(a['post_sp_p90'], 3, False)} | {vn(a['cost_mean'], 3, False)} |")
    return "\n".join(L) + "\n"


def main():
    old = MD.read_text(encoding="utf-8")
    head = old.split("\n## 1.")[0].rstrip() + "\n"
    G = D["gross"]
    tot_net, tot_gro = G["g_total"]["net"], G["g_total"]["gross"]
    L = [head]

    L.append("""
## 1. Kết luận ngắn

- Không có chế độ thị trường nào làm lõi M15 dương ổn định. Mọi phát hiện dưới đây là **mô tả**, không phải luật vào lệnh. Không đề xuất ngưỡng mới.
- **BUY tốt hơn SELL ở cả 4 năm, cả 3 nhóm, cả nến lẫn tick 2026.** Đây là hiệu ứng ổn định nhất. Nó **không** do ngược xu hướng trong thị trường vàng tăng: SELL thuận xu hướng D1 cũng tệ như SELL ngược; năm 2026 vàng giảm mà SELL vẫn tệ hơn; bỏ spread SELL vẫn âm. BUY riêng vẫn âm sau chi phí.
- **Lợi thế "biến động cao" ở ALL là chi phí.** Spread cố định theo giá, dừng lỗ = 1 ATR5. Khi ATR5 thấp, spread ăn 0,14 R/lệnh; khi cao chỉ 0,06 R. Bỏ spread thì ba tam phân vị gần bằng nhau.
- **Giờ trong ngày:** ALL có mẫu cùng dấu 4/4 năm, giữ cả khi bỏ ca cơ học: London 7–11h và 15–16h tốt hơn; châu Á 2–6h và 23h tệ hơn. Phiên LATE tệ hơn 4/4 nhưng 2025–2026 gần 0 và đảo dấu khi bỏ ca cơ học. Ở CORE mẫu nhỏ và không ổn định (London 2026: 27 lệnh, −0,33). Yếu ở 0h chủ yếu do spread; yếu ở 22–23h do spread + khoảng trống lúc mở lại phiên + vẫn âm khi bỏ spread.
- **Xu hướng HTF:** đi thuận xu hướng D1/H4 **không** tốt hơn. Đi ngược xu hướng D1 (nhãn pivot) khi biến động không cao tệ hơn 4/4 năm ở cả 3 nhóm (tương tác I1). Nhưng giả thuyết khai báo "biến động cao + ngược xu hướng là tệ nhất" **sai**: ô đó không tệ hơn.
- **Dừng lỗ 1 ATR nằm trong nến B:** phần lỗ **không** dồn vào nhóm này (tỷ lệ lỗ bằng tỷ lệ số lệnh). Nhưng khi nến B dài (zone_far ≥ 1,5 ATR), 53–79% lệnh dừng lỗ bị cắt khi râu xa nến B còn nguyên → dừng lỗ nằm giữa vùng mà PDF đánh dấu (411 tr.11–12).
- Burst, roadblock, spread band: có vài dải cùng dấu 4 năm ở CORE/GRADED (burst thấp tốt hơn; cản 3–5R tệ hơn), nhưng không có cơ chế rõ và ngược với ALL → nhiều khả năng là ngẫu nhiên trong ~550 nhóm đã xem.
""")

    L.append(f"""
## 2. Kiểm tra dữ liệu

- `joined.csv` 4.897 dòng. CORE 1.067, GRADED 2.063 (CORE nằm trọn trong GRADED).
- Chạy lại hàm `outcome` của route trên M1: sai lệch lớn nhất so với `post_result_R` = {NUM['replica_err']:.1e}. Vậy kết quả gross (spread = 0) dùng đúng cùng cách đo.
- Tổng CORE khớp doc 37: −0,297 / −0,169 / −0,139 / −0,214; sụt vốn 97,0 / 55,4 / 32,6 / 54,0. Gross CORE −0,139 / −0,006 / −0,033 / −0,173 (doc 37 mục 5.7 giống hệt).
- Tick 2026 (`causal_v2_tick_v2_all_d0_s0.csv`, chỉ có ứng viên GRADED): {NUM['tick_rows'][1]} lệnh nối được theo setup_id, 0 lệch T. CORE tick {vn(NUM['tick_tot']['CORE']['tick'])} ({NUM['tick_tot']['CORE']['n']} lệnh), GRADED {vn(NUM['tick_tot']['GRADED']['tick'])} ({NUM['tick_tot']['GRADED']['n']}). ALL không có tick.
- Ngưỡng tam phân vị (KHÁM PHÁ, ALL): atr5_rel {vn(NUM['cuts']['atr5_rel'][0], 3, False)} / {vn(NUM['cuts']['atr5_rel'][1], 3, False)}; h1_atr_pct {vn(NUM['cuts']['h1_atr_pct'][0], 3, False)} / {vn(NUM['cuts']['h1_atr_pct'][1], 3, False)}; d1_range_sofar_rel {vn(NUM['cuts']['d1_range_sofar_rel'][0], 3, False)} / {vn(NUM['cuts']['d1_range_sofar_rel'][1], 3, False)}; burst {vn(NUM['cuts']['burst'][0], 3, False)} / {vn(NUM['cuts']['burst'][1], 3, False)}.
- {NUM['warmup_rows']} dòng `warmup_short` = 1 bị bỏ khỏi bảng h1_atr_pct và d1_range_sofar_rel. {NUM['d1_trend_nan']} dòng chưa có nhãn xu hướng D1 pivot; {NUM['ret20_nan']} dòng chưa có đủ 21 nến D1.
- Cách đọc mỗi ô: R trung bình (số lệnh) · tỷ lệ thắng · sụt vốn lớn nhất (R) · [khoảng tin cậy 95%]. Cột "Hiệu ứng": R dải − R phần còn lại cùng nhóm, từng năm; **4/4** = cùng dấu cả 4 năm.
- GRADED và ALL có lệnh chồng thời gian → sụt vốn chỉ để so, không phải đường vốn thật.
""")

    L.append("## 3. Tổng: có spread (net) và không spread (gross)\n")
    L.append(tbl(tot_net, [("CORE", "toàn bộ", "net"), ("GRADED", "toàn bộ", "net"), ("ALL", "toàn bộ", "net")], eff=False))
    L.append(tbl(tot_gro, [("CORE", "toàn bộ", "gross"), ("GRADED", "toàn bộ", "gross"), ("ALL", "toàn bộ", "gross")], eff=False))
    L.append("""- Bỏ spread, cả ba nhóm vẫn âm cả kỳ. 2023 và 2026 âm ở mọi nhóm. Chi phí chỉ giải thích một phần (doc 37).
""")

    # (a)
    L.append("## 4. (a) Chế độ biến động\n")
    L.append("**atr5_rel (ATR5 lúc vào / trung vị ATR5 5 ngày) — net**\n")
    L.append(tbl(R("vol_atr5"), rows(("CORE", "GRADED", "ALL"), bands_of("vol_atr5")), "vol_atr5"))
    L.append("**atr5_rel — gross (spread = 0). Kiểm cơ chế, thêm sau khi xem bảng net; không dùng để chọn.**\n")
    L.append(tbl(G["ph_atr5"]["gross"], rows(("CORE", "ALL"), bands_of("vol_atr5"))))
    vc = NUM["vol_cost"]
    L.append(f"""- ALL: biến động cao tốt hơn phần còn lại cả 4 năm (sống sót KHÁM PHÁ → 2025 → 2026). Nhưng chi phí spread trung bình theo tam phân vị là {vn(vc['ALL|thấp <1.028']['cost_mean'], 3, False)} / {vn(vc['ALL|vừa 1.028–1.531']['cost_mean'], 3, False)} / {vn(vc['ALL|cao ≥1.531']['cost_mean'], 3, False)} R. Bỏ spread thì ALL gần phẳng (−0,024 / −0,077 / −0,025). → **Hiệu ứng là chi phí, không phải hướng.**
- CORE và GRADED: tam phân vị cao không ổn định (dấu đổi theo năm). Tam phân vị vừa của CORE tệ nhất ở 2024–2026 nhưng không ở 2023.
- Gross CORE: biến động thấp tốt hơn 4/4 năm (+0,009 cả kỳ). Đây là nhận xét sau khi nhìn, chưa kiểm độc lập.
""")
    L.append("**h1_atr_pct và d1_range_sofar_rel — dải đáng chú ý (bảng đủ ở phụ lục)**\n")
    L.append(tbl(R("vol_h1pct"), [("CORE", bands_of("vol_h1pct")[0], None), ("ALL", bands_of("vol_h1pct")[2], None)], "vol_h1pct"))
    L.append(tbl(R("vol_d1sofar"), [("CORE", bands_of("vol_d1sofar")[1], None), ("GRADED", bands_of("vol_d1sofar")[1], None),
                                    ("ALL", bands_of("vol_d1sofar")[1], None)], "vol_d1sofar"))
    L.append("""- h1_atr_pct thấp ở CORE tệ hơn 4/4 năm, nhưng hiệu ứng 2023 và 2025 gần 0 (−0,00 / −0,01).
- d1_range_sofar_rel dải giữa tốt hơn 4/4 ở CORE và GRADED (sống sót). Nhưng ALL không theo; tick 2026 GRADED không khác (−0,130 so với −0,124); dải giữa tốt nhất mà hai đầu tệ (hình chữ U ngược) không có cơ chế. Nhiều khả năng là ngẫu nhiên.
""")

    # (b)
    L.append("## 5. (b) Thời gian trong ngày, phiên, thứ\n")
    L.append("**Phiên (giờ máy chủ UTC+0)**\n")
    L.append(tbl(R("session"), rows(("CORE", "ALL"), bands_of("session")), "session"))
    L.append("**Khối giờ — ALL (CORE và GRADED ở phụ lục)**\n")
    L.append(tbl(R("hour"), rows(("ALL",), bands_of("hour"))))
    L.append("**Khối giờ — GRADED, các dải đáng chú ý**\n")
    L.append(tbl(R("hour"), [("GRADED", "7–11h", None), ("GRADED", "15–16h", None), ("GRADED", "2–6h", None),
                             ("CORE", "15–16h", None), ("CORE", "0h", None), ("CORE", "1h", None)], "hour"))
    L.append("**I3: gross theo khối giờ — ALL**\n")
    L.append(tbl(G["g_hour"]["gross"], rows(("ALL",), bands_of("hour"))))
    L.append("**Mở lại phiên sau khoảng nghỉ ≥ 30 phút**\n")
    L.append(tbl(R("reopen"), rows(("GRADED", "ALL"), bands_of("reopen"))))
    L.append("""- ALL: London 7–11h tốt hơn 4/4 năm, cả net lẫn gross (gross +0,038; hiệu ứng gross +0,07 / +0,10 / +0,10 / +0,16). 15–16h tốt hơn 4/4 (gross +0,083). 2–6h tệ hơn 4/4. Giờ 23h tệ hơn 4/4. Phiên LATE tệ hơn 4/4 nhưng hiệu ứng 2025–2026 chỉ −0,01 và đảo dấu ở ALL_CLEAN (mục 12).
- CORE: London không ổn định (2026: 27 lệnh, −0,333; tick −0,348). 15–16h chỉ 72 lệnh cả kỳ. Châu Á tệ hơn 3/4 năm (2025 ngược).
- GRADED 15–16h sống sót và tick 2026 rất tốt (+0,452, 40 lệnh), nhưng 2023 vẫn −0,240 và mẫu 2026 nhỏ.
- Tin Mỹ 12–14h: không tốt hơn, không tệ hơn ổn định (ALL hiệu ứng +0,04 / −0,03 / −0,05 / −0,04).
- **I3 (giờ khuya):** 0h: ALL net −0,036, gross +0,150 → gần như chỉ do spread. 22h: net −0,375, gross −0,188. 23h: net −0,368, gross −0,263 → **không chỉ do chi phí.** 22h còn trộn với khoảng trống mở lại phiên (mục 12).
- 0–14 phút sau mở lại phiên: ALL −0,442 (86 lệnh), tệ hơn 4/4 năm. Mẫu nhỏ, và một phần là lệnh "phút mở đã bên kia B" (mục 12).
- Thứ trong tuần: không thứ nào cùng dấu 4 năm. Thứ Sáu tốt nhất KHÁM PHÁ ở CORE/GRADED rồi đảo dấu ở 2025–2026. Nến Chủ nhật broker (91 ứng viên ALL) −0,209.
""")

    # (c)
    L.append("## 6. (c) BUY so với SELL, và xu hướng HTF\n")
    L.append("**Chiều lệnh — net**\n")
    L.append(tbl(R("side"), rows(("CORE", "GRADED", "ALL"), ("BUY", "SELL")), "side"))
    L.append("**Chiều lệnh — gross (spread = 0)**\n")
    L.append(tbl(G["g_side"]["gross"], rows(("CORE", "GRADED", "ALL"), ("BUY", "SELL"))))
    L.append("**I2: chiều × hướng D1 20 nến (giá đóng D1 đã đóng cuối so với 20 nến trước) — net**\n")
    L.append(tbl(R("side_ret"), rows(("CORE", "GRADED", "ALL"), bands_of("side_ret")), "side_ret"))
    L.append("**I2 — gross (kiểm cơ chế, thêm sau khi xem)**\n")
    L.append(tbl(G["ph_side_ret"]["gross"], rows(("CORE", "GRADED"), bands_of("side_ret"))))
    L.append("**BUY − SELL trong từng trạng thái xu hướng D1 (nhãn pivot) — R trung bình (n)**\n")
    L.append(bs_table("d1"))
    L.append("**BUY − SELL trong từng trạng thái hướng D1 20 nến**\n")
    L.append(bs_table("ret20"))
    L.append("**Thuận / ngược xu hướng D1 pivot, gộp hai chiều**\n")
    L.append(tbl(R("al_d1"), rows(("CORE", "GRADED", "ALL"), bands_of("al_d1")), "al_d1"))
    L.append("**Nhãn sau T theo chiều (chỉ mô tả, không phải bộ lọc)**\n")
    L.append(side_lab_table())
    L.append("""- BUY hơn SELL ở **mọi** năm, mọi nhóm (CORE: +0,25 / +0,08 / +0,11 / +0,25). Sống sót KHÁM PHÁ → 2025 → 2026. Tick 2026: BUY −0,148 (144), SELL −0,349 (96).
- Gross CORE: BUY +0,002, SELL −0,191. Khoảng cách BUY − SELL gross 0,19–0,25 R mỗi năm → **không phải chi phí**.
- **SELL yếu có phải do ngược xu hướng trong thị trường vàng tăng? Không.**
  - SELL khi D1 20 nến đi xuống (thuận) không tốt hơn SELL khi D1 đi lên: CORE −0,289 so với −0,310; GRADED −0,249 so với −0,298; ALL −0,224 so với −0,158 (thuận còn tệ hơn).
  - Năm 2026 vàng giảm (Jan–Sep). SELL thuận D1 2026 vẫn −0,445 (CORE nến), tick −0,466 (67 lệnh); SELL ngược tick −0,078 (29).
  - BUY khi D1 đi xuống không tệ hơn BUY khi D1 đi lên (CORE −0,133 so với −0,117; GRADED −0,031 so với −0,158).
  - Gross cho cùng câu trả lời: SELL thuận −0,193, SELL ngược −0,188 (CORE).
  - Tỷ lệ "thuận" đổi mạnh theo năm (2025: BUY thuận 75%, SELL 44%; 2026: BUY 39%, SELL 70%), nhưng BUY vẫn hơn SELL ở cả hai năm.
- Theo nhãn pivot, khoảng cách BUY − SELL lớn và đều nhất ở trạng thái D1 **trung tính** (CORE +0,46 / +0,26 / +0,33 / +0,37). Ở trạng thái thuận và ngược thì đổi dấu theo năm.
- Nhãn sau T: SELL bị xuyên B sâu hơn (trung vị 30 phút 1,51 so với 1,18 ATR ở CORE) và ngay cả khi giữ B, SELL lời ít hơn (+0,07 so với +0,24). 2026 SELL bị nến M5 đóng xuyên B 59% so với BUY 37%. → Mức B làm **kháng cự** (SELL) giữ kém hơn mức B làm **hỗ trợ** (BUY).
- Đi thuận xu hướng D1 (gộp hai chiều) không tốt hơn: CORE −0,217 so với trung tính −0,080 và ngược −0,345. Ngược xu hướng D1 tệ hơn 4/4 ở CORE. Thuận xu hướng H4 cũng không ổn định (phụ lục).
- BUY khi D1 pivot trung tính (CORE +0,071, 213 lệnh) sống sót và tick 2026 −0,005 so với −0,296. Đây là dải tìm ra bởi luật chọn tự động, trong 130 lần chọn → coi là giả thuyết, không phải kết luận.
""")

    # (d)
    L.append("## 7. (d) Burst và khoảng tới cản\n")
    L.append("**Burst so với cổng 0,90 (CORE không có burst < 0,90 vì cổng đã loại)**\n")
    L.append(tbl(R("burst_gate"), rows(("GRADED", "ALL"), bands_of("burst_gate")), "burst_gate"))
    L.append("**Burst theo tam phân vị**\n")
    L.append(tbl(R("burst_terc"), rows(("CORE", "GRADED", "ALL"), bands_of("burst_terc")), "burst_terc"))
    L.append("**Khoảng tới cản road_r**\n")
    L.append(tbl(R("road"), [("CORE", "2–3R", None), ("CORE", "3–5R", None), ("CORE", "5–99R", None),
                             ("GRADED", "1–2R (cổng loại)", None), ("GRADED", "3–5R", None),
                             ("ALL", "1–2R (cổng loại)", None), ("ALL", "2–3R", None), ("ALL", "3–5R", None)], "road"))
    L.append("""- Cổng burst (≥ 0,90): không ổn định. GRADED bị loại vì burst thấp: −0,244 / −0,365 / −0,028 / +0,093; 2025–2026 nhóm bị loại còn tốt hơn nhóm giữ lại. Tick 2026 nhóm bị loại +0,081 (119).
- Trong CORE, burst thấp nhất (0,90–1,02) tốt hơn 4/4 năm, sống sót. Hướng này **ngược** ý tưởng cổng ("burst cao = có lực"). ALL không theo (2023 tệ hơn). Tick 2026 gần như không khác (−0,197 so với −0,237).
- road_r 1–2R (cổng loại) không tệ hơn ổn định. road_r 3–5R tệ hơn 4/4 ở CORE và GRADED, sống sót, tick 2026 xác nhận (CORE −0,526 so với −0,174). Nhưng chốt lời là 2R nên cản ở 3–5R không chặn đường tới chốt lời; ALL không theo. Chưa có cơ chế → coi là có thể ngẫu nhiên.
- ALL 2–3R tốt hơn 4/4 (+0,024 cả kỳ) nhưng CORE ngược lại ở 2025–2026.
""")

    # (e)
    L.append("## 8. (e) Spread và chi phí\n")
    L.append("**Spread phút đã đóng cuối (spread_prev_R) — net**\n")
    L.append(tbl(R("spread"), rows(("CORE", "ALL"), bands_of("spread")), "spread"))
    L.append("**Cùng dải — gross**\n")
    L.append(tbl(G["g_spread"]["gross"], rows(("CORE", "ALL"), bands_of("spread"))))
    L.append("""- Dải spread gắn chặt với năm (2023–2024 spread lớn so với ATR; 2025–2026 nhỏ). So dải trong cùng năm mới có nghĩa.
- Spread ≥ 0,20 R (chỉ 2023–2024): net −0,43 (CORE). Bỏ spread vẫn −0,187 → spread cao đi cùng thị trường xấu hơn (ATR5 thấp), không chỉ là phí.
- Spread < 0,05 (chủ yếu 2025–2026) **không** tốt hơn: CORE −0,239, gross −0,215. Chi phí thấp không cứu được hướng.
- Tổng chi phí CORE = net − gross = −0,209 − (−0,087) = 0,122 R/lệnh (doc 37: ~58% phần lỗ). Gross CORE cả kỳ −0,087, khoảng tin cậy [−0,17; −0,01] → vẫn âm khi bỏ spread.
""")

    # (f)
    L.append("## 9. (f) Dừng lỗ 1 ATR so với nến B\n")
    L.append("**Dừng lỗ nằm trong hay ngoài nến B (zone_far_atr > 1 nghĩa là râu xa nến B xa hơn 1 ATR)**\n")
    L.append(tbl(R("zfar_in"), rows(("CORE", "GRADED", "ALL"), bands_of("zfar_in")), "zfar_in"))
    L.append("**zone_far_atr theo dải — CORE**\n")
    L.append(tbl(R("zfar"), rows(("CORE",), bands_of("zfar")), "zfar"))
    L.append("**Nhãn sau T theo dải zone_far_atr (cả kỳ)**\n")
    L.append(fdiag_table())
    L.append("**Phản thực khai báo trước: dừng lỗ ở râu xa nến B, chốt lời 2R, 240 phút — CORE**\n")
    L.append(tbl(D["wick"], rows(("CORE",), bands_of("zfar")), eff=False))
    L.append("""- **Phần lỗ không dồn vào nhóm dừng lỗ nằm trong nến B.** CORE: zone_far > 1 có 73% số lệnh và 73% tổng R lỗ. R trung bình −0,208 so với −0,211; dấu hiệu ứng đổi theo năm.
- Dải 1,0–1,5 ATR tệ nhất ở CORE, 4/4 năm, sống sót (tick −0,275 so với −0,213). Dải ≥ 2,5 ít âm nhất (CORE −0,049) nhưng ở ALL lại tệ (−0,197). Không có xu hướng đơn điệu.
- Khi nến B dài (≥ 1,5 ATR), 53–79% lệnh dừng lỗ bị cắt mà râu xa nến B chưa bị chạm trong 30 phút. Tức là dừng lỗ 1 ATR thường nằm **giữa** vùng nến B mà PDF bảo đánh dấu ("cả nến, gồm râu", 411 tr.11–12).
- Phản thực dừng lỗ ở râu xa: CORE ít âm hơn ở các dải ≥ 1,0 ATR (ví dụ 1,0–1,5: −0,182 so với −0,320), nhưng từng năm không ổn định (≥ 2,5: +0,470 / −0,067 / −0,020 / −0,238). Một phần lợi là vì dừng lỗ rộng hơn làm spread nhỏ đi theo R. Không phải luật; chuyển cho phần nghiên cứu dừng lỗ.
- Dải < 0,5 ATR (nến B rất ngắn): phản thực râu xa −0,368 → dừng lỗ quá hẹp, đúng như doc 37 mục 5.7.
""")

    # interactions
    L.append("## 10. Tương tác khai báo trước\n")
    L.append("**I1: biến động cao × ngược xu hướng D1 (pivot)**\n")
    L.append(tbl(R("I1"), rows(("CORE", "GRADED", "ALL"), bands_of("I1")), "I1"))
    L.append("**I4: giờ tin Mỹ 12–14h × biến động cao**\n")
    L.append(tbl(R("I4"), rows(("CORE", "GRADED", "ALL"), bands_of("I4")), "I4"))
    L.append("""- **I1:** giả thuyết "biến động cao + ngược xu hướng là tệ nhất" **bị bác**. Ô đó ở GRADED 2024–2026 còn dương (+0,27 / +0,08 / +0,33), CORE mẫu rất nhỏ (7–40 lệnh/năm). Ô tệ ổn định là **biến động không cao + ngược xu hướng D1**: tệ hơn 4/4 năm ở cả CORE, GRADED, ALL; sống sót; tick 2026 CORE −0,498 (63) so với −0,132. Đây là phần lớn hiệu ứng "ngược D1" ở mục 6.
- **I2:** xem mục 6. SELL yếu không do ngược xu hướng.
- **I3:** xem mục 5. 0h chủ yếu là spread; 22–23h là spread + khoảng trống mở phiên + hướng xấu.
- **I4:** không ổn định ở CORE/GRADED. Ở ALL, ô "ngoài 12–14h & biến động cao" tốt hơn 4/4, nhưng đó là hiệu ứng chi phí của biến động cao (mục 4).
""")

    # selection
    n_sel, n_surv = NUM["n_sel"], NUM["n_surv"]
    nu, su = NUM["n_sel_unique"], NUM["n_surv_unique"]
    L.append("## 11. KHÁM PHÁ (2023–24) → KIỂM CHỨNG (2025) → GIỮ LẠI (2026)\n")
    L.append(f"""- Luật chọn (mục 0): mỗi cách chia × nhóm lấy dải tốt nhất và tệ nhất ở KHÁM PHÁ (n ≥ 30). Sống sót = hiệu ứng 2025 và 2026 cùng dấu KHÁM PHÁ.
- {n_sel} lần chọn ({nu} so sánh khác nhau, vì cách chia 2 dải thì tốt nhất và tệ nhất là một). Sống sót {n_surv} ({su} khác nhau, {su / nu * 100:.0f}%). Nếu không có hiệu ứng thật thì khoảng 25% sống sót do may (≈ {nu * 0.25:.0f}). Vượt mức may không nhiều.
- Dấu cùng chiều cả 4 năm (dải có ≥ 20 lệnh mỗi năm): {NUM['n_cons']}/{NUM['n_cons_elig']} dải; mức may 12,5% ≈ {NUM['n_cons_elig'] * 0.125:.0f} (các dải trong một cách chia không độc lập).

**Các lựa chọn sống sót**
""")
    L.append(sel_table(True))
    L.append("<details><summary>Tất cả lần chọn (kể cả không sống sót)</summary>\n\n" + sel_table(False) + "\n</details>\n")
    L.append("""- Sống sót **có** cơ chế hoặc giải thích rõ: BUY > SELL (cả 3 nhóm); ALL biến động cao (= chi phí); ALL London / 15–16h / 23h. ALL LATE sống sót nhưng hiệu ứng 2025–2026 ≈ 0 và mất ở ALL_CLEAN.
- Sống sót **không** có cơ chế: CORE d1_range_sofar dải giữa; CORE burst thấp; CORE/GRADED cản 3–5R; CORE zone_far 1,0–1,5; BUY khi D1 trung tính. Dễ là may trong nhiều phép thử.
""")

    # artifacts
    at = NUM["art_tot"]
    L.append("## 12. Hiện tượng cơ học (hoài nghi)\n")
    L.append(art_table())
    L.append(f"""- Phút T mở đã nằm bên kia B (giá mở phút T là tick đầu, biết tại T): {at['open_beyond']} ứng viên ALL, chỉ {at['open_beyond_core']} trong CORE và {at['open_beyond_graded']} trong GRADED. Ở 22h tới 29/96 ứng viên (30%), và 61/96 nằm trong 15 phút đầu sau mở lại phiên. Khớp tại B ở các ca này là giả định không thật (giá đã nhảy qua B).
- Phá A cùng phút (`fresh_after_T` = 1): {at['fresh_after_T']} ca, dồn ở 12–14h (124 ca).
- Tập ALL_CLEAN (bỏ hai loại trên, còn {at['clean_n']} ca): các kết luận ở mục 5–6 giữ nguyên dấu, trừ phiên LATE (hiệu ứng −0,23 / −0,21 / +0,07 / +0,01) và 0–14 phút sau mở lại (2026 về 0). Ví dụ ALL_CLEAN London hiệu ứng +0,07 / +0,12 / +0,06 / +0,10; 23h −0,55 / −0,31 / −0,06 / −0,30; BUY − SELL +0,00 / +0,11 / +0,12 / +0,05 (2023 về 0). Bảng đủ ở phụ lục.
- Spread phút T ở 0h, 23h có đuôi dày (p90 0,34 và 0,44 R) → trung bình chi phí ở 0h (0,19 R) lớn gấp 2–3 lần 12–16h.
- 21h gần như không có ứng viên (13 ca). Dữ liệu M1: phiên ngày nghỉ từ khoảng 21h tới 22h (509 lần) hoặc 22h tới 23h (234 lần, mùa đông); cuối tuần mở lại lúc 22h (132) hoặc 23h (68). Vậy 22h/23h chủ yếu là giờ mở lại phiên.
""")

    # hypotheses
    L.append("""## 13. Giả thuyết đáng test (3–5)

Mỗi giả thuyết phải được ghi luật trước khi đo, đo causal, báo theo năm và tick 2026. Không giả thuyết nào dưới đây là luật vào lệnh.

1. **Mức B làm kháng cự (SELL) giữ kém hơn mức B làm hỗ trợ (BUY), không phụ thuộc xu hướng.** Bằng chứng: BUY > SELL 4/4 năm ở CORE/GRADED/ALL, gross và tick 2026; không đổi khi chia theo xu hướng D1 pivot, H4 pivot hay D1 20 nến; SELL bị xuyên sâu hơn. PDF: Rare tr.3–6 (SBR/RBS; "chưa đóng lại qua mức thì chuyển động gốc còn tiếp"). Benchmark trả spread một lần cho cả hai chiều và bản gross bỏ hẳn spread, nên đây không phải cách tính khớp lệnh. Test tiếp: (1) chạy detector + route trên giá lật gương (giá → −giá) để tách bất đối xứng của thị trường khỏi bất đối xứng của mã; (2) nếu là thị trường, xem mức RBS (SELL) có cần xác nhận khác không (Rare tr.5: đóng nến lại qua mức). Lưu ý: BUY riêng vẫn âm (CORE −0,131 net), nên chỉ giải thích một phần.
2. **Chi phí theo biến động: spread cố định theo giá, dừng lỗ theo ATR5.** Bằng chứng: chi phí 0,14 → 0,06 R từ tam phân vị thấp lên cao; lợi thế "biến động cao" của ALL biến mất khi bỏ spread. Test tiếp: so dừng lỗ theo ATR5 với dừng lỗ tối thiểu theo spread (ví dụ dừng lỗ ≥ k × spread) — **chỉ một biến thể, ghi trước**.
3. **Giờ mở lại phiên và giờ khuya (22–23h, 0–14 phút sau khoảng nghỉ) làm hỏng phép đo và kết quả.** Bằng chứng: 23h tệ hơn 4/4 (ALL), gross vẫn −0,263; 30% ứng viên 22h là phút mở đã bên kia B; 0h gần như chỉ là spread. Test tiếp: loại cố định "15 phút đầu sau khoảng nghỉ" như một luật vận hành (không phải tối ưu), đo lại trên mọi năm.
4. **Dừng lỗ 1 ATR thường nằm giữa nến B (vùng PDF đánh dấu).** Bằng chứng: phần lỗ không dồn vào nhóm này, nhưng với nến B ≥ 1,5 ATR, 53–79% lệnh dừng lỗ bị cắt khi râu xa nến B còn nguyên. 411 tr.11–12 nói vào ở "vùng vàng" = cả nến ISL. Test tiếp: dừng lỗ = râu xa nến B + đệm cố định, có sàn tối thiểu cho nến B ngắn; đo theo năm (phản thực ở đây không ổn định).
5. **Ngược xu hướng D1 khi biến động không cao là bất lợi; thuận xu hướng không có lợi.** Bằng chứng: I1 ô "biến động không cao & D1 ngược" tệ hơn 4/4 cả 3 nhóm, tick CORE −0,498. Nhưng giả thuyết khai báo (biến động cao + ngược) bị bác, và thuận xu hướng không tốt hơn. PDF: 411 tr.14 (MTF), Rare tr.11–20 (cốt truyện HTF). Test tiếp chỉ khi có định nghĩa cốt truyện HTF từ PDF, không phải nhãn pivot 2 đỉnh/2 đáy.
""")

    L.append(f"""## 14. Số phép thử và giới hạn

- Cách chia đã xem: {NUM['n_partitions']} (a: 3, b: 4, c: 7, d: 3, e: 1, f: 3, tương tác: 2) + bảng gross/phản thực/ALL_CLEAN.
- Nhóm (cách chia × dải × nhóm) có kết quả: {NUM['n_groups']}; mỗi nhóm báo 4 năm + KHÁM PHÁ + cả kỳ.
- Lần chọn KHÁM PHÁ → KIỂM CHỨNG → GIỮ LẠI: {n_sel} ({nu} khác nhau), sống sót {n_surv} ({su}).
- Kiểm cơ chế thêm sau khi xem bảng net (ghi rõ trong bảng): gross theo atr5_rel, gross theo chiều × D1 20 nến, gross theo phiên, nhãn sau T theo chiều. Không dùng chúng để chọn dải.
- Không chọn ngưỡng. Không đề xuất bộ lọc. Không có mã gửi lệnh. Không chạy MT5, MetaEditor hay git.
- Giới hạn: tick chỉ có cho GRADED 2026; ALL không có tick. 2026 chỉ tháng 1–9. Nhiều ô CORE theo năm < 30 lệnh (giờ, thứ, I1) → khoảng tin cậy rất rộng. Các dải trong cùng cách chia không độc lập. Nhãn xu hướng pivot D1 cần 2 đỉnh + 2 đáy pivot(3) đã biết, nên phản ứng chậm.

## 15. File

- Script phân tích: `scripts/research-r411-causal-v2-r38-a5-regimes.py` (chạy ~20 giây, bộ nhớ < 1 GB).
- Script viết báo cáo: `scripts/research-r411-causal-v2-r38-a5-report.py`.
- Kết quả: `local/r411-causal-v2-r38/A5_numbers.json`, `A5_cells.csv` (mọi ô), `A5-regimes-tables.md` (phụ lục: mọi bảng đủ cho CORE, GRADED, ALL, ALL_CLEAN, tick 2026, gross, phản thực), `A5_run_log.txt`.
""")
    MD.write_text("\n".join(L), encoding="utf-8")
    print("written", MD, len("\n".join(L)))


if __name__ == "__main__":
    main()
