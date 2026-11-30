#!/usr/bin/env python3
"""R411 vòng 39: đánh giá mức NM-B theo đúng cách đo và tiêu chí đã khóa ở doc 39 mục 3.

Đầu vào (đều đã có, không mô phỏng lại lệnh):
  local/r411-causal-v2-r39/nmb_flags.csv            cờ NM-B (scripts/research-r411-causal-v2-r39-nmb-level.py)
  local/r411-causal-v2-route/run2/candidates.csv    ứng viên M15 + kết quả phép đo chuẩn + cổng doc 37
  local/r411-causal-v2-r38/joined.csv               nhãn đường đi sau T (post_path)
  local/r411-causal-v2-r38/a4/trades.csv            V0: R sau chi phí và R trước spread (Rg)
  local/r411-causal-v2-route/run1/a1_controls.csv   đối chứng mức ngẫu nhiên doc 37 (sh_R_mean, seed 411)
  Common/Files/R411/r38_tick_V0_d0_s0.csv + local/r411-causal-v2-r38/a4/tick_map_V0.csv   tick 2026
Ghi: local/r411-causal-v2-r39/eval/ (tables.md, numbers.json). In kết luận PASS / PROMISING_BUT_NOT_PROVEN / FAIL.
Chạy: python -B scripts/research-r411-causal-v2-r39-evaluate.py
"""
from __future__ import annotations

import csv
import importlib.util
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("r411route", ROOT / "scripts/research-r411-causal-v2-route.py")
RT = importlib.util.module_from_spec(_spec)
sys.modules["r411route"] = RT
_spec.loader.exec_module(RT)

LOC = ROOT / "local"
OUTD = LOC / "r411-causal-v2-r39/eval"
YEARS = ("2023", "2024", "2025", "2026")
SEED_BOOT, NBOOT, SEED_SUB, NSUB = 38, 2000, 39, 2000


def read(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def fnum(x):
    return float(x) if x not in ("", None) else None


# ---------------------------------------------------------------- dữ liệu
def load():
    flags = {r["setup_id"]: r for r in read(LOC / "r411-causal-v2-r39/nmb_flags.csv")}
    cands = [r for r in read(LOC / "r411-causal-v2-route/run2/candidates.csv") if r["tf"] == "M15"]
    path = {r["setup_id"]: r["post_path"] for r in read(LOC / "r411-causal-v2-r38/joined.csv")}
    v0 = {r["setup_id"]: r for r in read(LOC / "r411-causal-v2-r38/a4/trades.csv") if r["variant"] == "V0"}
    ctl = {r["setup_id"]: r for r in read(LOC / "r411-causal-v2-route/run1/a1_controls.csv")}
    tmap = {r["id"]: r["setup_id"] for r in read(LOC / "r411-causal-v2-r38/a4/tick_map_V0.csv")}
    tick = {}
    for r in read(RT.COMMON / "R411/r38_tick_V0_d0_s0.csv"):
        if r["status"] in ("target", "stop", "timeout") and r["id"] in tmap:
            tick[tmap[r["id"]]] = float(r["tick_r"])
    rows = []
    for c in cands:
        sid = c["setup_id"]
        f, v = flags[sid], v0.get(sid)
        k = ctl.get(sid, {})
        assert v is not None and v["status"] == "entry", sid
        assert abs(float(v["R"]) - float(c["result_R"])) < 1e-6, sid           # V0 = phép đo chuẩn
        rows.append({
            "sid": sid, "T": RT.pt(c["T"]), "day": RT.pt(c["T"]) // 86400, "year": c["year"],
            "side": 1 if c["side"] == "BUY" else -1, "B": c["B"], "fresh_after_T": c["fresh_after_T"] == "1",
            "core": c["core_cb"] == "1", "nmb": f["nmb"] == "1", "older_pivots": int(f["older_pivots"]),
            "ab_atr15": abs(float(c["A"]) - float(c["B"])) / (float(f["tol"]) / 0.18),   # chỉ để mô tả
            "R": float(c["result_R"]), "Rg": float(v["Rg"]), "through": int(c["through"]),
            "path": path[sid], "sh": fnum(k.get("sh_R_mean")), "sh_fills": int(k.get("sh_fills") or 0),
            "tick": tick.get(sid), "open_beyond_B": v["open_beyond_B"] == "1",
            # cho phép thử phụ (cổng doc 37)
            "approach": c["approach"] == "1", "burst": fnum(c["burst"]), "road_r": float(c["road_r"]),
            "through_known": RT.pt(c["through_known"]) if c["through_known"] else 0,
        })
    rows.sort(key=lambda r: (r["T"], r["sid"]))
    return rows


def base_of(rows):
    """BASE: bỏ fresh_after_T = 1; bỏ trùng (T, chiều, B), giữ setup_id nhỏ nhất."""
    best = {}
    for r in rows:
        if r["fresh_after_T"]:
            continue
        key = (r["T"], r["side"], r["B"])
        if key not in best or r["sid"] < best[key]["sid"]:
            best[key] = r
    return sorted(best.values(), key=lambda r: (r["T"], r["sid"]))


# ---------------------------------------------------------------- thống kê
def maxdd(vals) -> float:
    eq = peak = dd = 0.0
    for v in vals:
        eq += v
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return dd


class Boot:
    """Bootstrap theo ngày: lấy lại ngày có hoàn lại; mỗi lệnh có trọng số = số lần ngày của nó được chọn."""
    def __init__(self, days: np.ndarray):
        self.ud, self.inv = np.unique(days, return_inverse=True)
        rng = np.random.default_rng(SEED_BOOT)
        nd = len(self.ud)
        self.W = np.empty((NBOOT, len(days)))
        for b in range(NBOOT):
            cnt = np.bincount(rng.integers(0, nd, nd), minlength=nd)
            self.W[b] = cnt[self.inv]

    def mean_ci(self, x, mask):
        w = self.W[:, mask]
        xs = x[mask]
        sw = w.sum(1)
        ok = sw > 0
        m = (w @ xs)[ok] / sw[ok]
        return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))

    def diff_ci(self, x, ma, mb):
        wa, wb = self.W[:, ma], self.W[:, mb]
        sa, sb = wa.sum(1), wb.sum(1)
        ok = (sa > 0) & (sb > 0)
        d = (wa @ x[ma])[ok] / sa[ok] - (wb @ x[mb])[ok] / sb[ok]
        return float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))


def cell(rows, mask, boot, arrs):
    idx = np.nonzero(mask)[0]
    n = len(idx)
    if n == 0:
        return {"n": 0}
    R, Rg, thr, pth = arrs["R"], arrs["Rg"], arrs["through"], arrs["path"]
    out = {"n": n, "R": float(R[idx].mean()), "R_ci": boot.mean_ci(R, mask), "Rg": float(Rg[idx].mean()),
           "Rg_ci": boot.mean_ci(Rg, mask), "win": float((R[idx] > 0).mean()), "dd": maxdd(R[idx]),
           "through": float(thr[idx].mean()), "react": float((pth[idx] == "STOP_REACT").mean()),
           "fast": float((pth[idx] == "STOP_FAST").mean())}
    sh = arrs["sh"]
    m2 = mask & ~np.isnan(sh)
    if m2.any():
        d = R - np.nan_to_num(sh)
        out["paired_n"] = int(m2.sum())
        out["paired"] = float(d[m2].mean())
        out["paired_ci"] = boot.mean_ci(d, m2)
    tk = arrs["tick"]
    m3 = mask & ~np.isnan(tk)
    if m3.any():
        out["tick_n"] = int(m3.sum())
        out["tick"] = float(tk[m3].mean())
        out["tick_candle"] = float(R[m3].mean())             # nến của chính các lệnh có tick
        out["tick_dd"] = maxdd(tk[m3])
    return out


def evaluate(base):
    arrs = {
        "R": np.array([r["R"] for r in base]), "Rg": np.array([r["Rg"] for r in base]),
        "through": np.array([r["through"] for r in base], float), "path": np.array([r["path"] for r in base]),
        "sh": np.array([np.nan if r["sh"] is None or r["sh_fills"] == 0 else r["sh"] for r in base]),
        "tick": np.array([np.nan if r["tick"] is None else r["tick"] for r in base]),
    }
    year = np.array([r["year"] for r in base])
    side = np.array([r["side"] for r in base])
    nmb = np.array([r["nmb"] for r in base])
    boot = Boot(np.array([r["day"] for r in base]))
    pops = {"NEW": nmb, "REST": ~nmb, "BASE": np.ones(len(base), bool)}
    sides = {"ALL": np.ones(len(base), bool), "BUY": side > 0, "SELL": side < 0}
    tab = {}
    for pn, pm in pops.items():
        for sn, sm in sides.items():
            for y in YEARS + ("ALL",):
                ym = np.ones(len(base), bool) if y == "ALL" else (year == y)
                tab[(pn, sn, y)] = cell(base, pm & sm & ym, boot, arrs)
    # chênh NEW - REST
    diffs = {}
    for sn, sm in sides.items():
        for y in YEARS + ("ALL",):
            ym = np.ones(len(base), bool) if y == "ALL" else (year == y)
            ma, mb = nmb & sm & ym, ~nmb & sm & ym
            if ma.any() and mb.any():
                diffs[(sn, y)] = {
                    "through": float(arrs["through"][ma].mean() - arrs["through"][mb].mean()),
                    "through_ci": boot.diff_ci(arrs["through"], ma, mb),
                    "Rg": float(arrs["Rg"][ma].mean() - arrs["Rg"][mb].mean()),
                    "Rg_ci": boot.diff_ci(arrs["Rg"], ma, mb),
                    "R": float(arrs["R"][ma].mean() - arrs["R"][mb].mean()),
                    "R_ci": boot.diff_ci(arrs["R"], ma, mb),
                }
    # đối chứng chọn ngẫu nhiên: cùng số lệnh theo ô năm x chiều
    rng = np.random.default_rng(SEED_SUB)
    cells = defaultdict(list)
    for i, r in enumerate(base):
        cells[(r["year"], r["side"])].append(i)
    k = {key: int(nmb[np.array(ix)].sum()) for key, ix in cells.items()}
    nullR, nullRg = [], []
    for _ in range(NSUB):
        pick = np.concatenate([rng.choice(np.array(ix), k[key], replace=False) for key, ix in cells.items() if k[key] > 0])
        nullR.append(arrs["R"][pick].mean())
        nullRg.append(arrs["Rg"][pick].mean())
    nullR, nullRg = np.array(nullR), np.array(nullRg)
    newR, newRg = float(arrs["R"][nmb].mean()), float(arrs["Rg"][nmb].mean())
    null = {"R_p95": float(np.percentile(nullR, 95)), "R_pct": float((nullR < newR).mean()),
            "Rg_p95": float(np.percentile(nullRg, 95)), "Rg_pct": float((nullRg < newRg).mean()),
            "R_mean": float(nullR.mean()), "Rg_mean": float(nullRg.mean())}
    return tab, diffs, null


def gated(rows):
    """Phép thử phụ: NM-B thay grade trong bộ cổng doc 37 (tiếp cận, burst, roadblock, lọc trùng, phanh)."""
    def passes(c):
        return (c["nmb"] and c["approach"] and c["burst"] is not None and c["burst"] >= RT.BURST_MIN
                and not (1.0 <= c["road_r"] < 2.0))
    cands = [{"setup_id": r["sid"], "T": r["T"], "side": r["side"], "through": r["through"],
              "through_known": r["through_known"], **r} for r in rows]
    kept, _ = RT.sequence(cands, passes, "spec", True)
    out = {}
    for y in YEARS + ("ALL",):
        sel = [r for r in rows if r["sid"] in kept and (y == "ALL" or r["year"] == y)]
        core = [r for r in rows if r["core"] and (y == "ALL" or r["year"] == y)]
        out[y] = {"n": len(sel), "R": float(np.mean([r["R"] for r in sel])) if sel else None,
                  "R_scaled": float(np.mean([r["R"] * kept[r["sid"]][0] for r in sel])) if sel else None,
                  "dd": maxdd([r["R"] for r in sel]),
                  "core_n": len(core), "core_R": float(np.mean([r["R"] for r in core])) if core else None}
    return out


# ---------------------------------------------------------------- tiêu chí (doc 39 mục 3)
def verdict(tab, diffs, null):
    yrs = YEARS
    new = {y: tab[("NEW", "ALL", y)] for y in yrs + ("ALL",)}
    rest = {y: tab[("REST", "ALL", y)] for y in yrs + ("ALL",)}
    d = {y: diffs[("ALL", y)] for y in yrs + ("ALL",)}
    res = {}
    res["n_ok"] = new["ALL"]["n"] >= 150 and all(new[y]["n"] >= 30 for y in yrs)
    # "đúng hướng" phải đúng cả 4 năm (chữ của chủ bot: cùng chiều qua 2023-2026)
    res["C1"] = (d["ALL"]["through"] <= -0.05 and d["ALL"]["through_ci"][1] < 0
                 and all(d[y]["through"] < 0 for y in yrs))
    res["C2"] = all(d[y]["Rg"] > 0 for y in yrs) and d["ALL"]["Rg_ci"][0] > 0
    res["C3"] = (new["ALL"].get("paired_ci", (-1, -1))[0] > 0
                 and all(new[y].get("paired", -1) > 0 for y in yrs)
                 and new["ALL"].get("paired", -1) > rest["ALL"].get("paired", 9))
    side_ok = lambda s: diffs[(s, "ALL")]["through"] < 0
    side_ok2 = lambda s: diffs[(s, "ALL")]["Rg"] > 0
    res["C4"] = (side_ok("BUY") and side_ok("SELL")) or (side_ok2("BUY") and side_ok2("SELL"))
    # C5: trên cùng các lệnh 2026 có kết quả tick, R tick của NEW - REST > 0
    tn, tr = new["2026"].get("tick"), rest["2026"].get("tick")
    res["C5"] = tn is not None and tr is not None and (tn - tr) > 0
    res["C6"] = new["ALL"]["R"] > null["R_p95"]
    pos_all = all(new[y]["R"] > 0 for y in yrs) and (new["2026"].get("tick") or -1) > 0
    if not res["n_ok"]:
        res["verdict"] = "FAIL"
        res["why"] = "không đủ mẫu (cần >= 150 lệnh tổng và >= 30 mỗi năm)"
    elif all(res[c] for c in ("C1", "C2", "C3", "C4", "C5", "C6")) and pos_all:
        res["verdict"] = "PASS"
    elif (res["C1"] or res["C2"]) and res["C3"] and res["C4"] and res["C5"]:
        res["verdict"] = "PROMISING_BUT_NOT_PROVEN"
    else:
        res["verdict"] = "FAIL"
    return res


# ---------------------------------------------------------------- báo cáo
def f3(x):
    return "—" if x is None else f"{x:+.3f}".replace(".", ",")


def pct(x):
    return "—" if x is None else f"{100 * x:.1f}%".replace(".", ",")


def ci(c):
    return "—" if c is None else f"[{c[0]:+.2f}; {c[1]:+.2f}]".replace(".", ",")


def report(tab, diffs, null, gate, res, counts, desc):
    L = ["# R411 vòng 39 — kết quả NM-B (sinh tự động)", ""]
    L.append(f"Số dòng: {counts}")
    L.append("")
    L.append("Mô tả (không phải cổng): " + "; ".join(f"{k}: {v}" for k, v in desc.items()))
    L.append("")
    for sn in ("ALL", "BUY", "SELL"):
        L.append(f"## Chiều: {sn}")
        L.append("")
        L.append("| Tập | Năm | n | R sau chi phí [KTC 95%] | R trước spread [KTC] | Thắng | Sụt vốn (R) | Xuyên mức | Phản ứng rồi thua | Dừng lỗ nhanh | Chênh cặp với mức ngẫu nhiên [KTC] (n) | Tick 2026 (n) |")
        L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
        for pn in ("NEW", "REST", "BASE"):
            for y in YEARS + ("ALL",):
                c = tab[(pn, sn, y)]
                if c["n"] == 0:
                    L.append(f"| {pn} | {y} | 0 | | | | | | | | | |")
                    continue
                pair = f"{f3(c.get('paired'))} {ci(c.get('paired_ci'))} ({c.get('paired_n', 0)})" if "paired" in c else "—"
                tk = (f"{f3(c.get('tick'))} (nến cùng lệnh {f3(c.get('tick_candle'))}; {c.get('tick_n', 0)})"
                      if "tick" in c else "—")
                L.append(f"| {pn} | {y} | {c['n']} | {f3(c['R'])} {ci(c['R_ci'])} | {f3(c['Rg'])} {ci(c['Rg_ci'])} | "
                         f"{pct(c['win'])} | {c['dd']:.1f} | {pct(c['through'])} | {pct(c['react'])} | {pct(c['fast'])} | {pair} | {tk} |")
        L.append("")
        L.append("Chênh NEW − REST:")
        L.append("")
        L.append("| Năm | Xuyên mức [KTC] | R trước spread [KTC] | R sau chi phí [KTC] |")
        L.append("|---|---|---|---|")
        for y in YEARS + ("ALL",):
            dd_ = diffs.get((sn, y))
            if dd_:
                L.append(f"| {y} | {100 * dd_['through']:+.1f} điểm % {ci([100 * v for v in dd_['through_ci']])} | "
                         f"{f3(dd_['Rg'])} {ci(dd_['Rg_ci'])} | {f3(dd_['R'])} {ci(dd_['R_ci'])} |")
        L.append("")
    L.append("## Đối chứng chọn ngẫu nhiên (2.000 tập con cùng số lệnh theo năm × chiều, seed 39)")
    L.append("")
    L.append(f"- R sau chi phí: NEW {f3(tab[('NEW', 'ALL', 'ALL')]['R'])}; trung bình tập ngẫu nhiên {f3(null['R_mean'])}; "
             f"phân vị 95% {f3(null['R_p95'])}; NEW cao hơn {pct(null['R_pct'])} số tập.")
    L.append(f"- R trước spread: NEW {f3(tab[('NEW', 'ALL', 'ALL')]['Rg'])}; trung bình {f3(null['Rg_mean'])}; "
             f"phân vị 95% {f3(null['Rg_p95'])}; NEW cao hơn {pct(null['Rg_pct'])} số tập.")
    L.append("")
    L.append("## Phép thử phụ: NM-B thay grade trong bộ cổng doc 37 (chỉ tham khảo)")
    L.append("")
    L.append("| Năm | n | R | R có phanh | Sụt vốn | Lõi doc 37 n | Lõi doc 37 R |")
    L.append("|---|---|---|---|---|---|---|")
    for y in YEARS + ("ALL",):
        g = gate[y]
        L.append(f"| {y} | {g['n']} | {f3(g['R'])} | {f3(g['R_scaled'])} | {g['dd']:.1f} | {g['core_n']} | {f3(g['core_R'])} |")
    L.append("")
    L.append("## Tiêu chí (đã khóa)")
    L.append("")
    for k in ("n_ok", "C1", "C2", "C3", "C4", "C5", "C6"):
        L.append(f"- {k}: {'ĐẠT' if res[k] else 'KHÔNG ĐẠT'}")
    L.append(f"- **Kết luận: {res['verdict']}**" + (f" ({res['why']})" if "why" in res else ""))
    return "\n".join(L) + "\n"


def check_lock() -> str:
    """Định nghĩa trong doc 39 phải trùng mã băm đã khóa; khác thì dừng."""
    import hashlib
    s = (ROOT / "docs/research/39-r411-pdf-level-redefinition.md").read_text(encoding="utf-8")
    a = s.index("<!-- LOCK-BEGIN -->") + len("<!-- LOCK-BEGIN -->\n")
    h = hashlib.sha256(s[a:s.index("<!-- LOCK-END -->")].encode("utf-8")).hexdigest()
    want = (LOC / "r411-causal-v2-r39/definition_lock.txt").read_text(encoding="utf-8").splitlines()[1].split("=", 1)[1]
    if h != want:
        raise SystemExit(f"LOCK MISMATCH: doc {h} != lock {want}")
    return h


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    print("definition sha256", check_lock())
    rows = load()
    base = base_of(rows)
    counts = (f"M15 {len(rows)}; BASE {len(base)} (bỏ fresh_after_T và dòng trùng); "
              f"NEW {sum(r['nmb'] for r in base)}; REST {sum(not r['nmb'] for r in base)}")
    tab, diffs, null = evaluate(base)
    gate = gated(rows)
    res = verdict(tab, diffs, null)
    med = lambda v: f"{float(np.median(v)):.2f}".replace(".", ",")
    desc = {"trung vị |A−B|/ATR15 NEW": med([r["ab_atr15"] for r in base if r["nmb"]]),
            "REST": med([r["ab_atr15"] for r in base if not r["nmb"]]),
            "lõi doc 37 trong NEW": sum(r["core"] for r in base if r["nmb"]),
            "phút T mở đã qua B (NEW/REST)": f"{sum(r['open_beyond_B'] for r in base if r['nmb'])}/"
                                            f"{sum(r['open_beyond_B'] for r in base if not r['nmb'])}"}
    OUTD.mkdir(parents=True, exist_ok=True)
    (OUTD / "tables.md").write_text(report(tab, diffs, null, gate, res, counts, desc), encoding="utf-8")
    js = {"counts": counts, "desc": desc, "tab": {"|".join(k): v for k, v in tab.items()},
          "diffs": {"|".join(k): v for k, v in diffs.items()}, "null": null, "gated": gate,
          "criteria": {k: (bool(v) if not isinstance(v, str) else v) for k, v in res.items()}}
    (OUTD / "numbers.json").write_text(json.dumps(js, ensure_ascii=False, indent=1), encoding="utf-8")
    print(counts)
    for k in ("n_ok", "C1", "C2", "C3", "C4", "C5", "C6"):
        print(k, res[k])
    print("VERDICT", res["verdict"], res.get("why", ""))
    print("->", OUTD / "tables.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
