#!/usr/bin/env python3
"""R411 r38 A4 — điểm vào / dừng lỗ: các biến thể đăng ký trước (V0..V4) trên ứng viên causal-v2.

Nghiên cứu offline, chỉ đọc dữ liệu, không gửi lệnh, không sửa file có sẵn.
Biến thể (đăng ký trước trong đề bài A4; không thêm/bớt/chỉnh sau khi xem kết quả):
  V0  gốc: khớp B ở phút chạm T (BUY B+spread phút T, SELL B), dừng lỗ 1*ATR5[i-1], chốt lời 2R, 240 phút,
      xét lỗ trước trên M1 (giống route.outcome).
  V1  vào xác nhận (Rare tr.9/13): nến M5 đã đóng đầu tiên (từ nến chứa T, đóng <= T+60 phút) có giá đóng
      quay về phía lệnh của B (BUY: close > B); hủy nếu trước đó có nến M5 đóng vượt râu xa nến B (zone_far).
      Vào giá thị trường lúc nến đó đóng (BUY = close + spread phút cuối nến), dừng lỗ 1*ATR5 của nến đó,
      2R, 240 phút từ lúc vào.
  V2  dừng lỗ theo vùng (411 tr.11 "cả nến gồm râu"): vào như V0; dừng lỗ = zone_far -/+ (spread_prev + 0,10*atr_prev);
      2R của khoảng rủi ro đó. Bỏ nếu rủi ro < 0,3 hoặc > 4 atr_prev.
  V3  DEEP thay ACCURATE (411 tr.16): lệnh chờ ở giữa B và zone_far, chỉ khớp nếu giá tới trong 60 phút từ T;
      dừng lỗ tuyệt đối như V2; 2R từ giá khớp; 240 phút từ lúc khớp. Tập ứng viên = tập V2 dùng được.
  V4  = V1 + dừng lỗ V2 (tổ hợp, chỉ là dòng phụ, không phải luật ứng viên).
  C2  đối chứng (định nghĩa trước khi xem kết quả): vào như V0, dừng lỗ k*atr_prev với k = trung vị
      (rủi ro V2 / atr_prev) trên ALL 2023-2024. Để tách "vị trí vùng" khỏi "độ rộng dừng lỗ".
Causal: quyết định tại T chỉ dùng M1 đã đóng (spread_prev = phút trước T), ATR5 của nến M5 đã đóng, nến B
đã đóng trước ready_at. V1/V4 quyết định lúc nến M5 xác nhận đóng (chỉ dùng nến đã đóng tới lúc đó).
"Gộp" (gross) = mô phỏng lại toàn bộ với spread = 0 trên cùng tập lệnh của bản ròng.

Chạy:
  python -B scripts/research-r411-causal-v2-r38-a4-entry-sl.py sim       # mô phỏng nến, ghi a4/trades.csv
  python -B scripts/research-r411-causal-v2-r38-a4-entry-sl.py tickin    # ghi đầu vào tick 2026 (từ chối ghi đè)
  python -B scripts/research-r411-causal-v2-r38-a4-entry-sl.py report    # bảng theo năm + so tick nếu đã có kết quả
  python -B scripts/research-r411-causal-v2-r38-a4-entry-sl.py depth     # mô tả độ sâu vào nến B (nhãn sau T)
Chạy tick 2026 (từng lượt một, sau tickin):
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\\run-script.ps1 -Script BotVang\\R411CausalTickVerify -Period M1
     -Params 'InpInput=R411\\r38_tick_<V>_input.csv;InpOutput=R411\\r38_tick_<V>_d0_s0.csv;InpDelayMs=0;InpExtraSlipR=0' -TimeoutMin 30
"""
from __future__ import annotations

import csv
import importlib.util
import math
import os
import sys
import time as _time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "local" / "r411-causal-v2-r38" / "a4"
CAND = ROOT / "local" / "r411-causal-v2-route" / "run2" / "candidates.csv"
JOINED = ROOT / "local" / "r411-causal-v2-r38" / "joined.csv"
COMMON = Path(os.environ.get("APPDATA", "")) / "MetaQuotes" / "Terminal" / "Common" / "Files"
TICK_DIR = COMMON / "R411"
TICK_CUTOFF = "2026.01.05 00:00:00"
TICK_HEADER = "id;tf;bar_time;end_time;dir;level;atr;ohlc_r;road_r"
TICK_VARIANTS = ("V0", "V2", "V3")
H240 = 240 * 60
W60 = 60 * 60
YEARS = (2023, 2024, 2025, 2026)
VARIANTS = ("V0", "V1", "V2", "V3", "V4", "C2")
POPS = ("CORE", "GRADED", "ALL")
SEED, REPS = 38, 2000


def load_route():
    spec = importlib.util.spec_from_file_location("r411route", ROOT / "scripts" / "research-r411-causal-v2-route.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


# ---------------------------------------------------------------- simulator (mirror of route.outcome)
class Sim:
    def __init__(self, m1):
        self.t, self.o, self.h, self.l, self.c = m1.t, m1.o, m1.h, m1.l, m1.c
        self.sp_net = m1.sp
        self.sp_zero = np.zeros_like(m1.sp)

    def _scan(self, a, e, side, fill, sl, tp, risk, sp):
        h, l, c = self.h, self.l, self.c
        s = sp[a:e]
        hi = h[a:e] + (s if side < 0 else 0.0)
        lo = l[a:e] + (s if side < 0 else 0.0)
        if side > 0:
            loss, win = lo <= sl, hi >= tp
        else:
            loss, win = hi >= sl, lo <= tp
        ev = loss | win
        if ev.any():
            q = int(np.argmax(ev))
            if loss[q]:
                return -1.0, "SL", a + q
            return 2.0, "TP", a + q
        px = c[e - 1] + (sp[e - 1] if side < 0 else 0.0)
        return float(side * (px - fill) / risk), "TIMEOUT", e - 1

    def touch(self, k, side, fill, sl, tp, risk, sp):
        """Entry inside minute k (Bid reached the level in minute k); loss checked in minute k first."""
        t = self.t
        spm = sp[k]
        e = int(np.searchsorted(t, t[k] + H240, side="left"))
        if (self.l[k] <= sl) if side > 0 else (self.h[k] + spm >= sl):
            return -1.0, "SL", k
        a = k + 1
        if e <= a:
            px = self.c[k] + (spm if side < 0 else 0.0)
            return float(side * (px - fill) / risk), "TIMEOUT", k
        return self._scan(a, e, side, fill, sl, tp, risk, sp)

    def at_close(self, k, side, fill, sl, tp, risk, sp):
        """Entry at the close of minute k (market order when an M5 bar closes)."""
        t = self.t
        e = int(np.searchsorted(t, t[k] + 60 + H240, side="left"))
        a = k + 1
        if e <= a:
            px = self.c[k] + (sp[k] if side < 0 else 0.0)
            return float(side * (px - fill) / risk), "TIMEOUT", k
        return self._scan(a, e, side, fill, sl, tp, risk, sp)


# ---------------------------------------------------------------- sim
def cmd_sim():
    OUT.mkdir(parents=True, exist_ok=True)
    R = load_route()
    t0 = _time.time()
    m1 = R.load_m1(COMMON)
    m5 = R.build_m5(m1)
    sim = Sim(m1)
    print(f"M1={m1.n} M5={m5.n} ({_time.time() - t0:.1f}s)", flush=True)
    # M15 candles (drop forming last row), indexed by open time
    head, rows = R._read(COMMON / "R411" / "candles_XAUUSDm_M15.csv")
    rows = rows[:-1]
    ix = {k: i for i, k in enumerate(head)}
    m15 = {r[ix["time"]]: (float(r[ix["open"]]), float(r[ix["high"]]), float(r[ix["low"]]), float(r[ix["close"]]))
           for r in rows}
    del rows
    cands = read_csv(CAND)
    joined = {r["setup_id"]: r for r in read_csv(JOINED)}
    log = []

    # ---- V0 reproduction on every candidate with an outcome (all TFs)
    n_chk = n_ok = n_atr_bad = 0
    bad = []
    for x in cands:
        if x["result_R"] == "":
            continue
        n_chk += 1
        T = R.pt(x["T"])
        m = int(np.searchsorted(m1.t, T))
        assert m1.t[m] == T
        side = 1 if x["side"] == "BUY" else -1
        B = float(x["B"])
        i = int(np.searchsorted(m5.t, T - T % 300))
        assert m5.t[i] == T - T % 300 and m5.ct[i - 1] <= T
        atr = float(m5.atr[i - 1])
        if abs(atr - float(x["atr_prev"])) > 5e-6:
            n_atr_bad += 1
        risk = max(atr, 1e-9)
        fill = B + m1.sp[m] if side > 0 else B
        r, kind, _ = sim.touch(m, side, fill, fill - side * risk, fill + side * 2 * risk, risk, sim.sp_net)
        if abs(r - float(x["result_R"])) <= 5e-6 and kind == x["exit_kind"]:
            n_ok += 1
        elif len(bad) < 20:
            bad.append(f"{x['setup_id']} mine={r:.6f}/{kind} file={x['result_R']}/{x['exit_kind']}")
    log.append(f"V0 repro: {n_ok}/{n_chk} rows equal (|dR|<=5e-6 and same exit_kind) = {100 * n_ok / n_chk:.3f}%; "
               f"atr_prev mismatches > 5e-6: {n_atr_bad}")
    log += ["  mismatch " + b for b in bad]
    print(log[0], flush=True)

    # ---- M15 candidates: all variants
    m15c = [x for x in cands if x["tf"] == "M15"]
    assert len(m15c) == 4897
    recs = []
    chk = {"b_not_extreme": 0, "far_vs_joined_bad": 0, "sp_prev_vs_joined_bad": 0, "m_first_minute": 0}
    pre = []
    for x in m15c:
        sid = x["setup_id"]
        jr = joined[sid]
        T = R.pt(x["T"])
        m = int(np.searchsorted(m1.t, T))
        side = 1 if x["side"] == "BUY" else -1
        B = float(x["B"])
        i = int(np.searchsorted(m5.t, T - T % 300))
        atr = float(m5.atr[i - 1])
        bbar = sid.split("|")[4]
        o, h, l, c = m15[bbar]
        assert R.pt(bbar) + 900 <= R.pt(x["ready_at"]) <= T        # B candle closed before ready_at <= T
        near = h if side > 0 else l
        if abs(near - B) > 1e-6:
            chk["b_not_extreme"] += 1
        far = l if side > 0 else h
        if abs(abs(B - far) / atr - float(jr["zone_far_atr"])) > 1e-5:
            chk["far_vs_joined_bad"] += 1
        if m == 0:
            chk["m_first_minute"] += 1
        assert m1.t[m - 1] + 60 <= T
        sp_prev = float(m1.sp[m - 1])
        if jr["sp_prev"] != "" and abs(sp_prev - float(jr["sp_prev"])) > 1e-6:
            chk["sp_prev_vs_joined_bad"] += 1
        pre.append((x, jr, T, m, side, B, i, atr, far, sp_prev, o, h, l, c))

    # C2 width (defined before results): median V2 risk/atr_prev over ALL with year 2023-2024 (net, eligible)
    v2w = []
    for (x, jr, T, m, side, B, i, atr, far, sp_prev, *_r) in pre:
        if int(x["year"]) in (2023, 2024):
            fill = B + m1.sp[m] if side > 0 else B
            stop = far - side * (sp_prev + 0.10 * atr)
            rk = side * (fill - stop)
            if 0.3 * atr <= rk <= 4 * atr:
                v2w.append(rk / atr)
    k_c2 = float(np.median(v2w))
    log.append(f"C2 width k = median V2 risk/atr_prev on ALL 2023-2024 eligible = {k_c2:.4f} (n={len(v2w)})")

    for (x, jr, T, m, side, B, i, atr, far, sp_prev, o, h, l, c) in pre:
        base = {"setup_id": x["setup_id"], "side": x["side"], "year": x["year"], "T": x["T"],
                "core": x["core_cb"], "graded": x["grade_cb"], "fresh_after_T": x["fresh_after_T"],
                "open_beyond_B": int((m1.o[m] < B) if side > 0 else (m1.o[m] > B)),
                "through": x["through"], "atr_prev": f"{atr:.6f}", "B": f"{B:.3f}", "far": f"{far:.3f}",
                "brange_atr": f"{abs(B - far) / atr:.4f}", "sp_prev": f"{sp_prev:.3f}"}

        def emit(variant, status, k=None, how=None, fill=None, stop=None, risk=None, res=None, resg=None,
                 extra=None):
            d = dict(base)
            d.update(variant=variant, status=status, entry_t="", fill="", stop="", risk_atr="", R="", exit="",
                     exit_t="", Rg="", exitg="", k_minute="", how=how or "")
            if status == "entry":
                d.update(entry_t=R.ft(int(m1.t[k]) + (60 if how == "close" else 0)), k_minute=R.ft(int(m1.t[k])),
                         fill=f"{fill:.3f}", stop=f"{stop:.3f}", risk_atr=f"{risk / atr:.4f}", risk=f"{risk:.6f}",
                         R=f"{res[0]:.6f}", exit=res[1], exit_t=R.ft(int(m1.t[res[2]])),
                         Rg=f"{resg[0]:.6f}", exitg=resg[1])
            if extra:
                d.update(extra)
            recs.append(d)

        sp_n, sp_0 = sim.sp_net, sim.sp_zero

        # V0
        def v0(sp):
            rk = max(atr, 1e-9)
            fill = B + sp[m] if side > 0 else B
            return fill, fill - side * rk, rk, sim.touch(m, side, fill, fill - side * rk, fill + side * 2 * rk, rk, sp)
        f0, s0, rk0, r0 = v0(sp_n)
        _, _, _, r0g = v0(sp_0)
        emit("V0", "entry", m, "touch", f0, s0, rk0, r0, r0g)
        if abs(r0[0] - float(x["result_R"])) > 5e-6:
            log.append(f"  V0 M15 mismatch {x['setup_id']}")

        # V1 / V4: confirmation scan on closed M5 bars
        j, v1_status, v1_k, v1_j = i, "no_confirm", None, None
        while j < m5.n and m5.ct[j] <= T + W60:
            c5 = float(m5.c[j])
            if (c5 < far) if side > 0 else (c5 > far):
                v1_status = "cancel_far"
                break
            if (c5 > B) if side > 0 else (c5 < B):
                v1_status, v1_j = "entry", j
                v1_k = int(np.searchsorted(m1.t, m5.t[j] + 300, side="left")) - 1
                assert m1.t[v1_k] >= m5.t[j] and abs(m1.c[v1_k] - c5) < 1e-9 and m1.t[v1_k] + 60 <= m5.ct[j]
                break
            j += 1
        v1x = {"v1_bars": "" if v1_j is None else str(v1_j - i)}
        if v1_status == "entry":
            k = v1_k

            def v1(sp):
                rk = max(float(m5.atr[v1_j]), 1e-9)
                fill = m1.c[k] + (sp[k] if side > 0 else 0.0)
                return fill, fill - side * rk, rk, sim.at_close(k, side, fill, fill - side * rk, fill + side * 2 * rk, rk, sp)
            f1, s1, rk1, r1 = v1(sp_n)
            _, _, _, r1g = v1(sp_0)
            emit("V1", "entry", k, "close", f1, s1, rk1, r1, r1g, v1x)

            def v4(sp, spp):
                fill = m1.c[k] + (sp[k] if side > 0 else 0.0)
                stop = far - side * (spp + 0.10 * atr)
                rk = side * (fill - stop)
                return fill, stop, rk, sim.at_close(k, side, fill, stop, fill + side * 2 * rk, rk, sp)
            f4, s4, rk4, _ = v4(sp_n, sp_prev)
            if 0.3 * atr <= rk4 <= 4 * atr:
                _, _, _, r4 = v4(sp_n, sp_prev)
                _, _, _, r4g = v4(sp_0, 0.0)
                emit("V4", "entry", k, "close", f4, s4, rk4, r4, r4g, v1x)
            else:
                emit("V4", "skip_risk_lo" if rk4 < 0.3 * atr else "skip_risk_hi", extra=v1x)
        else:
            emit("V1", v1_status, extra=v1x)
            emit("V4", v1_status, extra=v1x)

        # V2
        def v2(sp, spp):
            fill = B + sp[m] if side > 0 else B
            stop = far - side * (spp + 0.10 * atr)
            rk = side * (fill - stop)
            return fill, stop, rk
        f2, s2, rk2 = v2(sp_n, sp_prev)
        v2_ok = 0.3 * atr <= rk2 <= 4 * atr
        if v2_ok:
            r2 = sim.touch(m, side, f2, s2, f2 + side * 2 * rk2, rk2, sp_n)
            f2g, s2g, rk2g = v2(sp_0, 0.0)
            r2g = sim.touch(m, side, f2g, s2g, f2g + side * 2 * rk2g, rk2g, sp_0)
            emit("V2", "entry", m, "touch", f2, s2, rk2, r2, r2g)
        else:
            emit("V2", "skip_risk_lo" if rk2 < 0.3 * atr else "skip_risk_hi")

        # V3 (V2-eligible set only)
        mid = (B + far) / 2.0
        if v2_ok:
            e60 = int(np.searchsorted(m1.t, T + W60, side="left"))
            seg = (m1.l[m:e60] <= mid) if side > 0 else (m1.h[m:e60] >= mid)
            if seg.any():
                k = m + int(np.argmax(seg))

                def v3(sp, spp):
                    fill = mid + sp[k] if side > 0 else mid
                    stop = far - side * (spp + 0.10 * atr)
                    rk = side * (fill - stop)
                    return fill, stop, rk, sim.touch(k, side, fill, stop, fill + side * 2 * rk, rk, sp)
                f3, s3, rk3, r3 = v3(sp_n, sp_prev)
                _, _, _, r3g = v3(sp_0, 0.0)
                emit("V3", "entry", k, "touch", f3, s3, rk3, r3, r3g, {"mid": f"{mid:.3f}"})
            else:
                emit("V3", "no_fill", extra={"mid": f"{mid:.3f}"})
        else:
            emit("V3", "skip_v2", extra={"mid": f"{mid:.3f}"})

        # C2 control: V0 entry, k_c2 * atr_prev stop
        def c2(sp):
            rk = k_c2 * atr
            fill = B + sp[m] if side > 0 else B
            return fill, fill - side * rk, rk, sim.touch(m, side, fill, fill - side * rk, fill + side * 2 * rk, rk, sp)
        fc, sc, rkc, rc = c2(sp_n)
        _, _, _, rcg = c2(sp_0)
        emit("C2", "entry", m, "touch", fc, sc, rkc, rc, rcg)

    log.append("checks: " + " ".join(f"{k}={v}" for k, v in chk.items()))
    cols = ["setup_id", "variant", "status", "side", "year", "T", "core", "graded", "fresh_after_T", "open_beyond_B",
            "through", "atr_prev", "B", "far", "mid", "brange_atr", "sp_prev", "how", "k_minute", "entry_t", "fill",
            "stop", "risk_atr", "risk", "R", "exit", "exit_t", "Rg", "exitg", "v1_bars"]
    with open(OUT / "trades.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, delimiter=";", extrasaction="ignore", restval="")
        w.writeheader()
        w.writerows(recs)
    with open(OUT / "sim_log.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(log) + "\n")
    print("\n".join(log[:4]))
    print(f"wrote {len(recs)} rows ({_time.time() - t0:.1f}s)")


# ---------------------------------------------------------------- stats
def maxdd(vals) -> float:
    if len(vals) == 0:
        return 0.0
    cum = np.concatenate([[0.0], np.cumsum(vals)])
    return float(np.max(np.maximum.accumulate(cum) - cum))


def boot_ci(vals, days):
    if len(vals) < 2:
        return (float("nan"), float("nan"))
    uniq, inv = np.unique(days, return_inverse=True)
    S = np.bincount(inv, weights=vals)
    C = np.bincount(inv).astype(float)
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, len(uniq), size=(REPS, len(uniq)))
    means = S[idx].sum(1) / C[idx].sum(1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def stat(rows, key="R"):
    rows = sorted(rows, key=lambda r: (r["entry_t"], r["setup_id"]))
    v = np.array([float(r[key]) for r in rows]) if rows else np.zeros(0)
    days = np.array([r["T"][:10] for r in rows])
    n = len(v)
    if n == 0:
        return {"n": 0, "mean": float("nan"), "win": float("nan"), "dd": 0.0, "lo": float("nan"),
                "hi": float("nan"), "sum": 0.0}
    lo, hi = boot_ci(v, days)
    return {"n": n, "mean": float(v.mean()), "win": float((v > 0).mean() * 100), "dd": maxdd(v),
            "lo": lo, "hi": hi, "sum": float(v.sum())}


def fnum(x, d=3, sign=True):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    s = f"{x:+.{d}f}" if sign else f"{x:.{d}f}"
    return s.replace(".", ",").replace("-", "−")


def in_pop(r, pop):
    return pop == "ALL" or (pop == "CORE" and r["core"] == "1") or (pop == "GRADED" and r["graded"] == "1")


# ---------------------------------------------------------------- tick inputs
def cmd_tickin():
    R = load_route()
    trades = read_csv(OUT / "trades.csv")
    cand = {x["setup_id"]: x for x in read_csv(CAND) if x["tf"] == "M15"}
    by = {}
    for r in trades:
        by.setdefault(r["variant"], []).append(r)
    for v in TICK_VARIANTS:
        inp = TICK_DIR / f"r38_tick_{v}_input.csv"
        mp = OUT / f"tick_map_{v}.csv"
        for p in (inp, mp):
            if p.exists():
                raise SystemExit("refuse: exists " + str(p))
        rows = [r for r in by[v] if r["T"] >= TICK_CUTOFF and r["status"] in ("entry", "no_fill")]
        rows.sort(key=lambda r: (r["T"], r["setup_id"]))
        out, mrows = [], []
        for n, r in enumerate(rows, 1):
            T = R.pt(r["T"])
            side = 1 if r["side"] == "BUY" else -1
            atr = float(r["atr_prev"])
            if v == "V0":
                level, risk, end = float(r["B"]), atr, T + H240
            elif v == "V2":
                level, risk, end = float(r["B"]), float(r["risk_atr"]) * atr, T + H240
            else:
                level = float(r["mid"])
                if r["status"] == "entry":
                    risk, end = float(r["risk_atr"]) * atr, R.pt(r["k_minute"]) + H240
                else:   # candle never reached mid within 60 min: trigger window only to T+60 min
                    stop = float(r["far"]) - side * (float(r["sp_prev"]) + 0.10 * atr)
                    risk, end = side * (level + (float(r["sp_prev"]) if side > 0 else 0.0) - stop), T + W60
            # full-precision risk of the candle trade (= atr_prev for V0)
            if r["status"] == "entry":
                risk = float(r["risk"])
            rec = {"id": n, "tf": "M15", "bar_time": R.ft(T - 60), "end_time": R.ft(end), "dir": side,
                   "level": f"{level:.3f}", "atr": f"{risk:.6f}",
                   "ohlc_r": f"{float(r['R']):.6f}" if r["R"] != "" else "0.000000",
                   "road_r": f"{float(cand[r['setup_id']]['road_r']):.6f}"}
            out.append(rec)
            mrows.append(dict(rec, setup_id=r["setup_id"], T=r["T"], year=r["year"], core=r["core"],
                              graded=r["graded"], status=r["status"], k_minute=r["k_minute"], R=r["R"]))
        with open(inp, "x", encoding="utf-8", newline="") as f:
            f.write(TICK_HEADER + "\r\n")
            for rec in out:
                f.write(";".join(str(rec[k]) for k in TICK_HEADER.split(";")) + "\r\n")
        mcols = TICK_HEADER.split(";") + ["setup_id", "T", "year", "core", "graded", "status", "k_minute", "R"]
        with open(mp, "x", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=mcols, delimiter=";")
            w.writeheader()
            w.writerows(mrows)
        print(f"{v}: {len(out)} rows -> {inp}")
    # sanity: V0 CORE rows must equal the existing causal_v2_tick_input_v1.csv rows
    old = read_csv(TICK_DIR / "causal_v2_tick_input_v1.csv")
    new = [r for r in read_csv(OUT / "tick_map_V0.csv") if r["core"] == "1"]
    ko = {(r["bar_time"], r["dir"], r["level"]): r for r in old}
    same = sum(1 for r in new if (r["bar_time"], r["dir"], r["level"]) in ko
               and ko[(r["bar_time"], r["dir"], r["level"])]["atr"] == r["atr"]
               and ko[(r["bar_time"], r["dir"], r["level"])]["end_time"] == r["end_time"])
    print(f"V0 core rows equal to causal_v2_tick_input_v1.csv: {same}/{len(new)} (old file {len(old)} rows)")


# ---------------------------------------------------------------- report
def year_table(rows_by_var, variants, pop, key="R", with_ns=True):
    lines = ["| Biến thể | Năm | n vào | không vào | R TB | thắng % | DD (R) | KTC 95% | ΣR | R spread=0 |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for v in variants:
        allr = [r for r in rows_by_var[v] if in_pop(r, pop)]
        for y in YEARS + ("Tổng",):
            sub = [r for r in allr if y == "Tổng" or r["year"] == str(y)]
            ent = [r for r in sub if r["status"] == "entry"]
            s = stat(ent)
            sg = stat(ent, "Rg")
            ne = len(sub) - len(ent)
            lines.append(f"| {v} | {y} | {s['n']} | {ne} | {fnum(s['mean'])} | {fnum(s['win'], 1, False)} | "
                         f"{fnum(s['dd'], 1, False)} | [{fnum(s['lo'], 2)}; {fnum(s['hi'], 2)}] | "
                         f"{fnum(s['sum'], 1)} | {fnum(sg['mean'])} |")
    return lines


def paired_lines(rows_by_var, va, vb, pop, label):
    """Same candidates entered in both variants: mean(vb) - mean(va) per year with day bootstrap of the diff."""
    A = {r["setup_id"]: r for r in rows_by_var[va] if r["status"] == "entry" and in_pop(r, pop)}
    Bv = {r["setup_id"]: r for r in rows_by_var[vb] if r["status"] == "entry" and in_pop(r, pop)}
    ids = sorted(set(A) & set(Bv))
    out = [f"| {label} | Năm | n chung | {va} R | {vb} R | chênh | KTC 95% chênh |", "|---|---|---|---|---|---|---|"]
    for y in YEARS + ("Tổng",):
        sel = [i for i in ids if y == "Tổng" or A[i]["year"] == str(y)]
        if not sel:
            out.append(f"| | {y} | 0 | — | — | — | — |")
            continue
        a = np.array([float(A[i]["R"]) for i in sel])
        b = np.array([float(Bv[i]["R"]) for i in sel])
        lo, hi = boot_ci(b - a, np.array([A[i]["T"][:10] for i in sel]))
        out.append(f"| | {y} | {len(sel)} | {fnum(a.mean())} | {fnum(b.mean())} | {fnum((b - a).mean())} | "
                   f"[{fnum(lo, 2)}; {fnum(hi, 2)}] |")
    return out


def cmd_report():
    trades = read_csv(OUT / "trades.csv")
    by = {}
    for r in trades:
        by.setdefault(r["variant"], []).append(r)
    L = []
    ntest = 0
    L.append("# A4 tables (auto)\n")
    L.append(open(OUT / "sim_log.txt", encoding="utf-8").read())
    # status counts
    L.append("## Status counts (ALL M15 / CORE / GRADED)\n")
    for v in VARIANTS:
        for pop in POPS:
            cnt = {}
            for r in by[v]:
                if in_pop(r, pop):
                    cnt[r["status"]] = cnt.get(r["status"], 0) + 1
            L.append(f"- {v} {pop}: " + ", ".join(f"{k}={n}" for k, n in sorted(cnt.items())))
    L.append("")
    for pop in POPS:
        L.append(f"## {pop}\n")
        L += year_table(by, VARIANTS, pop)
        ntest += len(VARIANTS) * 5
        L.append("")
    # paired diffs vs V0
    L.append("## Paired vs V0 (same candidates entered in both)\n")
    for pop in ("CORE", "ALL"):
        for vb in ("V1", "V2", "V3", "C2"):
            L += paired_lines(by, "V0", vb, pop, f"{pop} {vb}−V0")
            ntest += 5
            L.append("")
    L.append("## Paired V3 vs V2 (same stop; entry mid vs B)\n")
    for pop in ("CORE", "ALL"):
        L += paired_lines(by, "V2", "V3", pop, f"{pop} V3−V2")
        ntest += 5
        L.append("")
    # V3: V2 result split by V3 fill / no_fill  (no_fill = ACCURATE retest group)
    L.append("## V2 result split by V3 status (no_fill = price did not reach mid in 60 min)\n")
    v3s = {r["setup_id"]: r["status"] for r in by["V3"]}
    for pop in ("CORE", "ALL"):
        for st in ("entry", "no_fill"):
            L.append(f"### {pop} V2 where V3={st}")
            L.append("| Năm | n | R TB | thắng % | DD | KTC 95% |")
            L.append("|---|---|---|---|---|---|")
            for y in YEARS + ("Tổng",):
                sub = [r for r in by["V2"] if r["status"] == "entry" and in_pop(r, pop) and v3s[r["setup_id"]] == st
                       and (y == "Tổng" or r["year"] == str(y))]
                s = stat(sub)
                L.append(f"| {y} | {s['n']} | {fnum(s['mean'])} | {fnum(s['win'], 1, False)} | "
                         f"{fnum(s['dd'], 1, False)} | [{fnum(s['lo'], 2)}; {fnum(s['hi'], 2)}] |")
            ntest += 5
            L.append("")
    # V0 split by V1 status (selection effect of V1)
    L.append("## V0 result split by V1 status\n")
    v1s = {r["setup_id"]: r["status"] for r in by["V1"]}
    for pop in ("CORE", "ALL"):
        L.append(f"### {pop}")
        L.append("| V1 status | Năm | n | V0 R TB | KTC 95% |")
        L.append("|---|---|---|---|---|")
        for st in ("entry", "cancel_far", "no_confirm"):
            for y in YEARS + ("Tổng",):
                sub = [r for r in by["V0"] if in_pop(r, pop) and v1s[r["setup_id"]] == st
                       and (y == "Tổng" or r["year"] == str(y))]
                s = stat(sub)
                L.append(f"| {st} | {y} | {s['n']} | {fnum(s['mean'])} | [{fnum(s['lo'], 2)}; {fnum(s['hi'], 2)}] |")
            ntest += 5
        L.append("")
    # V1 by confirming bar index (0 = touch bar itself)
    L.append("## V1 by confirming M5 bar index (0 = bar containing T), ALL\n")
    L.append("| bar idx | Năm | n | R TB | KTC 95% |")
    L.append("|---|---|---|---|---|")
    for grp, f in (("0", lambda b: b == 0), ("1-11", lambda b: b >= 1)):
        for y in YEARS + ("Tổng",):
            sub = [r for r in by["V1"] if r["status"] == "entry" and f(int(r["v1_bars"]))
                   and (y == "Tổng" or r["year"] == str(y))]
            s = stat(sub)
            L.append(f"| {grp} | {y} | {s['n']} | {fnum(s['mean'])} | [{fnum(s['lo'], 2)}; {fnum(s['hi'], 2)}] |")
        ntest += 5
    L.append("")
    # risk width distribution
    L.append("## Risk / atr_prev distribution (entries, ALL)\n")
    for v in VARIANTS:
        x = np.array([float(r["risk_atr"]) for r in by[v] if r["status"] == "entry"])
        L.append(f"- {v}: n={len(x)} p10={np.percentile(x, 10):.2f} p50={np.percentile(x, 50):.2f} "
                 f"p90={np.percentile(x, 90):.2f}")
    L.append("")
    # artifact checks on ALL: exclude fresh_after_T and open_beyond_B
    L.append("## Artifact checks (ALL): mean R per year after excluding mechanical groups\n")
    L.append("| Biến thể | Loại bỏ | 2023 | 2024 | 2025 | 2026 | Tổng (n) |")
    L.append("|---|---|---|---|---|---|---|")
    for v in ("V0", "V1", "V2", "V3"):
        for lab, f in (("không", lambda r: True), ("fresh_after_T=1", lambda r: r["fresh_after_T"] != "1"),
                       ("phút T mở đã vượt B", lambda r: r["open_beyond_B"] != "1")):
            cells = []
            for y in YEARS + ("Tổng",):
                sub = [r for r in by[v] if r["status"] == "entry" and f(r) and (y == "Tổng" or r["year"] == str(y))]
                s = stat(sub)
                cells.append(f"{fnum(s['mean'])}" + (f" ({s['n']})" if y == "Tổng" else ""))
            L.append(f"| {v} | {lab} | " + " | ".join(cells) + " |")
            ntest += 5
    L.append("")
    # BUY/SELL totals per variant (ALL, CORE)
    L.append("## BUY / SELL per year (mean R)\n")
    L.append("| Pop | Biến thể | Chiều | 2023 | 2024 | 2025 | 2026 |")
    L.append("|---|---|---|---|---|---|---|")
    for pop in ("CORE", "ALL"):
        for v in ("V0", "V1", "V2", "V3"):
            for sd in ("BUY", "SELL"):
                cells = []
                for y in YEARS:
                    sub = [r for r in by[v] if r["status"] == "entry" and in_pop(r, pop) and r["side"] == sd
                           and r["year"] == str(y)]
                    s = stat(sub)
                    cells.append(f"{fnum(s['mean'])} ({s['n']})")
                L.append(f"| {pop} | {v} | {sd} | " + " | ".join(cells) + " |")
                ntest += 4
    L.append("")
    # discovery -> validation -> holdout
    L.append("## Discovery (2023+24) ranking among V1/V2/V3, then 2025 and 2026\n")
    L.append("| Pop | Biến thể | Khám phá 23-24 | Kiểm chứng 2025 | Giữ lại 2026 | V0 23-24 / 25 / 26 |")
    L.append("|---|---|---|---|---|---|")
    for pop in POPS:
        def m(v, ys):
            sub = [r for r in by[v] if r["status"] == "entry" and in_pop(r, pop) and int(r["year"]) in ys]
            return stat(sub)
        base = (m("V0", (2023, 2024)), m("V0", (2025,)), m("V0", (2026,)))
        res = sorted(((m(v, (2023, 2024)), v) for v in ("V1", "V2", "V3")), key=lambda t: -t[0]["mean"])
        for s, v in res:
            L.append(f"| {pop} | {v} | {fnum(s['mean'])} ({s['n']}) | {fnum(m(v, (2025,))['mean'])} | "
                     f"{fnum(m(v, (2026,))['mean'])} | {fnum(base[0]['mean'])} / {fnum(base[1]['mean'])} / "
                     f"{fnum(base[2]['mean'])} |")
    L.append("")
    L += tick_report()
    L.append(f"\nGroups/tests counted in this report (year cells incl. totals): {ntest}")
    with open(OUT / "tables.md", "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print(f"wrote {OUT / 'tables.md'} tests={ntest}")


def tick_report() -> list[str]:
    L = ["## Tick 2026 vs candle (T >= 2026.01.05)\n"]
    ok_st = ("target", "stop", "timeout")
    for v in TICK_VARIANTS:
        res_p = TICK_DIR / f"r38_tick_{v}_d0_s0.csv"
        mp = OUT / f"tick_map_{v}.csv"
        if not (res_p.exists() and mp.exists()):
            L.append(f"- {v}: chưa có kết quả tick ({res_p.name})")
            continue
        mrows = {r["id"]: r for r in read_csv(mp)}
        res = {r["id"]: r for r in read_csv(res_p)}
        L.append(f"### {v} ({len(res)} rows)")
        # trigger timing vs candle fill minute
        early = late = inside = 0
        tick_fill_no_candle = 0
        for i, r in res.items():
            mr = mrows[i]
            if r["status"] not in ok_st:
                continue
            if mr["status"] != "entry":
                tick_fill_no_candle += 1
                continue
            km = load_route_pt(mr["k_minute"]) * 1000
            tm = int(r["trigger_msc"])
            if tm < km:
                early += 1
            elif tm >= km + 60000:
                late += 1
            else:
                inside += 1
        L.append(f"- kích hoạt trong phút khớp của nến: {inside}, sớm hơn: {early}, muộn hơn: {late}; "
                 f"tick khớp nhưng nến không khớp: {tick_fill_no_candle}")
        st = {}
        for r in res.values():
            st[r["status"]] = st.get(r["status"], 0) + 1
        L.append("- trạng thái: " + ", ".join(f"{k}={n}" for k, n in sorted(st.items())))
        L.append("| Pop | n tick | thiếu | không kích hoạt | R tick | thắng % | DD tick | KTC 95% tick | R nến cùng lệnh | n nến | R nến (mọi lệnh nến) |")
        L.append("|---|---|---|---|---|---|---|---|---|---|---|")
        for pop in POPS:
            ids = [i for i, mr in mrows.items() if in_pop(mr, pop)]
            cand_entries = [i for i in ids if mrows[i]["status"] == "entry"]
            both = [i for i in cand_entries if res[i]["status"] in ok_st]
            miss = sum(res[i]["status"] == "missing" for i in cand_entries)
            notr = sum(res[i]["status"] == "no_trigger" for i in cand_entries)
            both.sort(key=lambda i: int(i))
            tr = np.array([float(res[i]["tick_r"]) for i in both])
            cr = np.array([float(mrows[i]["R"]) for i in both])
            ca = np.array([float(mrows[i]["R"]) for i in cand_entries])
            days = np.array([mrows[i]["T"][:10] for i in both])
            lo, hi = boot_ci(tr, days) if len(tr) > 1 else (float("nan"), float("nan"))
            L.append(f"| {pop} | {len(tr)} | {miss} | {notr} | {fnum(tr.mean() if len(tr) else float('nan'))} | "
                     f"{fnum(float((tr > 0).mean() * 100) if len(tr) else float('nan'), 1, False)} | "
                     f"{fnum(maxdd(tr), 1, False)} | [{fnum(lo, 2)}; {fnum(hi, 2)}] | "
                     f"{fnum(cr.mean() if len(cr) else float('nan'))} | {len(ca)} | "
                     f"{fnum(ca.mean() if len(ca) else float('nan'))} |")
        stops = [float(r["tick_r"]) for r in res.values() if r["status"] == "stop"]
        if stops:
            L.append(f"- dừng lỗ tick: n={len(stops)}, R TB {np.mean(stops):+.3f}, tệ nhất {min(stops):+.3f}")
        L.append("")
    return L


def cmd_depth():
    """Descriptive only (post-T labels): how deep Bid goes into the B candle within 60 min of T (411 p16
    MISS/DEEP/ACCURATE), and how far the V1 fill is from B. No filter, no rule."""
    R = load_route()
    m1 = R.load_m1(COMMON)
    trades = read_csv(OUT / "trades.csv")
    v0 = {r["setup_id"]: r for r in trades if r["variant"] == "V0"}
    v1 = {r["setup_id"]: r for r in trades if r["variant"] == "V1" and r["status"] == "entry"}
    bins = [(-1e9, 0.25, "<0,25"), (0.25, 0.5, "0,25–0,5"), (0.5, 1.0, "0,5–1 (giữa→râu xa)"), (1.0, 1e9, "≥1 (qua râu xa)")]
    L = ["## Độ sâu Bid vào nến B trong 60 phút từ T (đơn vị: chiều cao nến B; nhãn sau T, chỉ mô tả)\n"]
    for pop in ("CORE", "ALL"):
        L.append(f"### {pop}")
        L.append("| Năm | n | " + " | ".join(b[2] for b in bins) + " | trung vị (nến B) | trung vị (ATR5) |")
        L.append("|---|---|" + "---|" * len(bins) + "---|---|")
        for y in YEARS + ("Tổng",):
            pens, pens_atr = [], []
            for r in v0.values():
                if not in_pop(r, pop) or (y != "Tổng" and r["year"] != str(y)):
                    continue
                T = R.pt(r["T"])
                m = int(np.searchsorted(m1.t, T))
                e = int(np.searchsorted(m1.t, T + W60, side="left"))
                B, far, atr = float(r["B"]), float(r["far"]), float(r["atr_prev"])
                if r["side"] == "BUY":
                    d = B - float(m1.l[m:e].min())
                else:
                    d = float(m1.h[m:e].max()) - B
                pens.append(d / max(abs(B - far), 1e-9))
                pens_atr.append(d / atr)
            p = np.array(pens)
            cells = [f"{100 * np.mean((p >= lo) & (p < hi)):.1f}%" for lo, hi, _ in bins]
            L.append(f"| {y} | {len(p)} | " + " | ".join(cells) + f" | {np.median(p):.2f} | {np.median(pens_atr):.2f} |")
        L.append("")
    L.append("## V1: giá khớp so với B (ATR5 tại T, dương = bất lợi so với khớp ở B)\n")
    L.append("| Năm | n | trung vị | p25 | p75 | spread V1 / rủi ro (TB) | spread V0 / rủi ro (TB) |")
    L.append("|---|---|---|---|---|---|---|")
    for y in YEARS + ("Tổng",):
        dd, s1, s0 = [], [], []
        for sid, r in v1.items():
            if y != "Tổng" and r["year"] != str(y):
                continue
            side = 1 if r["side"] == "BUY" else -1
            atr = float(r["atr_prev"])
            dd.append(side * (float(r["fill"]) - float(v0[sid]["fill"])) / atr)
            s1.append(float(r["R"]) - float(r["Rg"]))
            s0.append(float(v0[sid]["R"]) - float(v0[sid]["Rg"]))
        d = np.array(dd)
        L.append(f"| {y} | {len(d)} | {np.median(d):+.2f} | {np.percentile(d, 25):+.2f} | {np.percentile(d, 75):+.2f} | "
                 f"{np.mean(s1):+.3f} | {np.mean(s0):+.3f} |")
    L.append("\n(Cột spread = R ròng − R gộp: phần R mất do spread trên cùng lệnh.)")
    with open(OUT / "depth.md", "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))


_PT = None


def load_route_pt(s: str) -> int:
    global _PT
    if _PT is None:
        _PT = load_route().pt
    return _PT(s)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "sim"
    {"sim": cmd_sim, "tickin": cmd_tickin, "report": cmd_report, "depth": cmd_depth}[cmd]()
