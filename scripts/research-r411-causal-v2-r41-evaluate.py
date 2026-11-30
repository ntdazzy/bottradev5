#!/usr/bin/env python3
"""R411 vòng 41: đánh giá vùng Engulf khung lớn (ISL + HSL) cho 411 M15, đúng giao thức đã đăng ký trước
trong local/r411-causal-v2-r41/spec_engulf.md (bản nháp 3, phần giữa LOCK-BEGIN và LOCK-END: mục 4, 6.7, 7, 8).

Đầu vào (tên tương đối; --root-fixture DIR đổi TẤT CẢ sang DIR/<cùng tên>, thư mục Common của MT5 -> DIR/Common/Files):
  local/r411-causal-v2-r41/engulf_flags_v2.csv      cờ NEW (in_base, new, zone_ids, ...)
  local/r411-causal-v2-r41/engulf_zones_v2.csv      vùng Engulf (known_at, dead_at, ...)
  local/r411-causal-v2-r41/definition_lock.txt      mã băm khóa (spec_sha256, flags_sha256, zones_sha256, evaluate_sha256)
  local/r411-causal-v2-route/run2/candidates.csv    result_R, through
  local/r411-causal-v2-r38/a4/trades.csv            V0: Rg (assert R = result_R, status = entry)
  local/r411-causal-v2-r38/joined.csv               post_path
  local/r411-causal-v2-route/run1/a1_controls.csv   sh_R_mean, sh_fills (mức ngẫu nhiên doc 37, seed 411)
  local/r411-causal-v2-r38/a4/tick_map_V0.csv + Common/Files/R411/r38_tick_V0_d0_s0.csv   tick 2026
  local/r411-causal-v2-r40/nested_htf_flags_v2.csv  nested_htf (chỉ tham chiếu)
  Common/Files/R411/candles_XAUUSDm_{D1,H4,H1}.csv  chỉ cột giờ, cho mô tả "ISL trên nến Chủ nhật" (7.10)
Ghi: local/r411-causal-v2-r41/eval/ (started.txt, tables.md, numbers.json). In VERDICT.

Thứ tự: (1) kiểm khóa, sai -> "LOCK MISMATCH", thoát 2; (2) eval/ đã có -> từ chối, thoát 3 (chạy đúng một lần);
(3) đọc cờ + vùng, kiểm khớp, điều kiện S (thiếu mẫu -> INSUFFICIENT_SAMPLE, KHÔNG mở file kết quả);
(4) tạo eval/ rồi mới mở file kết quả; (5) mục 7.3-7.10, tiêu chí mục 8, câu kết luận lấy nguyên văn từ phần khóa.
Chạy thật:  python -B scripts/research-r411-causal-v2-r41-evaluate.py
Tự kiểm:    python -B scripts/research-r411-causal-v2-r41-evaluate.py --selftest   (chỉ dữ liệu giả, eval_fixture/)
Mã băm:     python -B scripts/research-r411-causal-v2-r41-evaluate.py --hashes     (không đọc kết quả lệnh)
"""
from __future__ import annotations

import argparse
import calendar
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
SCRIPT = Path(__file__).resolve()
ROOT = SCRIPT.parents[1]
COMMON = Path(os.environ.get("APPDATA", str(Path.home() / "AppData/Roaming"))) / "MetaQuotes/Terminal/Common/Files"
FIX_COMMON = "Common/Files"

R41 = "local/r411-causal-v2-r41"
REL = {
    "spec": f"{R41}/spec_engulf.md",
    "lock": f"{R41}/definition_lock.txt",
    "flags": f"{R41}/engulf_flags_v2.csv",
    "zones": f"{R41}/engulf_zones_v2.csv",
    "cands": "local/r411-causal-v2-route/run2/candidates.csv",
    "trades": "local/r411-causal-v2-r38/a4/trades.csv",
    "joined": "local/r411-causal-v2-r38/joined.csv",
    "ctl": "local/r411-causal-v2-route/run1/a1_controls.csv",
    "tmap": "local/r411-causal-v2-r38/a4/tick_map_V0.csv",
    "r40": "local/r411-causal-v2-r40/nested_htf_flags_v2.csv",
    "outd": f"{R41}/eval",
}
TICK_REL = "R411/r38_tick_V0_d0_s0.csv"
CANDLE_REL = "R411/candles_XAUUSDm_{tf}.csv"

FLAG_COLS = ("setup_id", "side", "B", "T", "ready_at", "year", "fresh_after_T", "in_base", "new", "zone_flag",
             "n_zones", "zone_tfs", "top_tf", "zone_ids", "zone_keys", "engulf_types", "hsl_counts",
             "fresh_at_ready", "n_fresh", "sunday_zone", "r40_nested_htf")
ZONE_COLS = ("zone_id", "zone_key", "tf", "side", "role", "m_index", "m_open", "m_close", "isl", "zone_low",
             "zone_high", "width", "engulf_type", "hsl_count", "hsl_upper_tip", "hsl_lower_tip", "hsl_window_full",
             "sunday_m3_m1", "known_at", "dead_at", "touched_at")
NEED = {  # cột cần; tên lấy từ dòng tiêu đề của file thật
    "cands": ("setup_id", "tf", "side", "B", "T", "year", "ready_at", "fresh_after_T", "through", "result_R"),
    "trades": ("setup_id", "variant", "status", "R", "Rg"),
    "joined": ("setup_id", "post_path"),
    "ctl": ("setup_id", "sh_fills", "sh_R_mean"),
    "tmap": ("id", "setup_id"),
    "tick": ("id", "status", "tick_r"),
    "r40": ("setup_id", "nested_htf"),
}

YEARS = ("2023", "2024", "2025", "2026")
YEARS5 = YEARS + ("ALL",)
SIDES = ("BUY", "SELL")
SIDES3 = ("ALL",) + SIDES
CELLS = tuple((y, s) for y in YEARS for s in SIDES)          # 8 ô năm × chiều (7.4)
ZONE_TFS = ("D1", "H4", "H1")
TF_RANK = {"D1": 3, "H4": 2, "H1": 1}
PERIOD = {"D1": 86400, "H4": 14400, "H1": 3600}
SEED_BOOT, NBOOT = 38, 2000                                   # 7.5
SEED_ZONE = 4141                                              # 7.5b
SEED_SUB, NSUB = 41, 2000                                     # 7.6
N_ALL, N_YEAR, N_SIDE = 150, 30, 30                           # S, P4, Q7
METRICS = ("R", "Rg", "thr", "tick", "pair")
MNAME = {"R": "R sau chi phí (`result_R`)", "Rg": "R trước spread (`Rg`)", "thr": "tỷ lệ xuyên B (`through`)",
         "tick": "R tick 2026 (`tick_r`, dòng có tick)", "pair": "chênh cặp `result_R − sh_R_mean` (dòng `sh_fills > 0`)"}
LOCK_KEYS = ("spec_sha256", "flags_sha256", "zones_sha256", "evaluate_sha256")
LOCK_BEGIN, LOCK_END = "<!-- LOCK-BEGIN -->\n", "<!-- LOCK-END -->"
INSUFF_TEXT = "INSUFFICIENT_SAMPLE (tính là FAIL). Không sửa luật trong vòng này; chủ bot quyết định."   # mục 6.7
# Chỉ kiểm ở chế độ thật (mục 4 luật 12, mục 11.3): BASE và NEW theo ô năm × chiều
EXPECT_BASE = {("2023", "BUY"): 543, ("2023", "SELL"): 534, ("2024", "BUY"): 569, ("2024", "SELL"): 559,
               ("2025", "BUY"): 565, ("2025", "SELL"): 556, ("2026", "BUY"): 437, ("2026", "SELL"): 405}
EXPECT_NEW = {("2023", "BUY"): 124, ("2023", "SELL"): 110, ("2024", "BUY"): 77, ("2024", "SELL"): 174,
              ("2025", "BUY"): 75, ("2025", "SELL"): 82, ("2026", "BUY"): 215, ("2026", "SELL"): 96}


class Paths:
    """Mọi đường dẫn vào/ra. fixture = None: dữ liệu thật; ngược lại mọi thứ nằm dưới thư mục giả."""

    def __init__(self, fixture: Path | None):
        self.real = fixture is None
        base = ROOT if self.real else fixture
        common = COMMON if self.real else fixture / FIX_COMMON
        for k, v in REL.items():
            setattr(self, k, base / v)
        self.tick = common / TICK_REL
        self.candles = {tf: common / CANDLE_REL.format(tf=tf) for tf in ZONE_TFS}


# ---------------------------------------------------------------- tiện ích
def pt(s: str) -> int:
    return calendar.timegm(time.strptime(s.strip(), "%Y.%m.%d %H:%M:%S"))


def ft(t: int) -> str:
    return time.strftime("%Y.%m.%d %H:%M:%S", time.gmtime(int(t)))


def fnum(x):
    return float(x) if x not in ("", None) else None


def read_rows(path: Path, need: tuple) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f, delimiter=";")
        miss = [c for c in need if c not in (rd.fieldnames or [])]
        if miss:
            raise SystemExit(f"THIẾU CỘT {miss} trong {path}")
        return list(rd)


def cname(c: int) -> str:
    return f"{CELLS[c][0]} {CELLS[c][1]}"


def group(s: str, y: str) -> list[int]:
    """C(s, y) của mục 7.4: các ô (năm, chiều) thuộc nhóm."""
    return [i for i, (cy, cs) in enumerate(CELLS) if (s == "ALL" or cs == s) and (y == "ALL" or cy == y)]


def gt(a, b) -> bool:
    return a is not None and b is not None and a > b


def ge(a, b) -> bool:
    return a is not None and b is not None and a >= b


def lt(a, b) -> bool:
    return a is not None and b is not None and a < b


# ---------------------------------------------------------------- khóa (mục 6.8)
def sha_hex(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def lock_text(spec_bytes: bytes) -> str:
    s = spec_bytes.decode("utf-8")
    a = s.index(LOCK_BEGIN) + len(LOCK_BEGIN)
    return s[a:s.index(LOCK_END, a)]


def current_hashes(P: Paths) -> dict:
    return {"spec_sha256": sha_hex(lock_text(P.spec.read_bytes()).encode("utf-8")),
            "flags_sha256": sha_hex(P.flags.read_bytes()),
            "zones_sha256": sha_hex(P.zones.read_bytes()),
            "evaluate_sha256": sha_hex(SCRIPT.read_bytes())}


def read_lock(path: Path) -> dict:
    """Dòng 'khóa=giá trị'; chỉ lấy 4 khóa đã biết (lần xuất hiện đầu); dòng khác là chữ tự do."""
    want = {}
    for ln in path.read_text(encoding="utf-8-sig").splitlines():
        if "=" in ln:
            k, v = ln.split("=", 1)
            k = k.strip()
            if k in LOCK_KEYS and k not in want:
                want[k] = v.strip().lower()
    return want


def check_lock(P: Paths) -> dict:
    try:
        have, want = current_hashes(P), read_lock(P.lock)
    except (OSError, ValueError, UnicodeDecodeError) as e:
        print(f"LOCK MISMATCH: không đọc được file khóa / đặc tả / cờ / vùng ({type(e).__name__}: {e})")
        sys.exit(2)
    bad = [k for k in LOCK_KEYS if want.get(k) != have[k]]
    if bad:
        print("LOCK MISMATCH: " + "; ".join(f"{k} khóa={want.get(k)} hiện tại={have[k]}" for k in bad))
        sys.exit(2)
    return have


def conclusions(spec_bytes: bytes) -> dict:
    """Câu kết luận nguyên văn của mục 8 (lấy từ phần khóa đã kiểm mã băm): {nhãn: (câu trong ngoặc kép, phần sau)}."""
    sec = lock_text(spec_bytes)
    out = {}
    for key in ("FAIL", "PROMISING_BUT_NOT_PROVEN", "PASS"):
        pre = f'- {key}: "'
        ln = next(x for x in sec.splitlines() if x.startswith(pre))
        body = ln[len(pre):]
        q = body.index('"')
        out[key] = (body[:q], body[q + 1:].strip())
    return out


# ---------------------------------------------------------------- định nghĩa: cờ, vùng (không có kết quả lệnh)
def load_defs(P: Paths) -> dict:
    Z = {}
    for z in read_rows(P.zones, ZONE_COLS):
        assert z["zone_id"] not in Z, z["zone_id"]
        assert z["tf"] in ZONE_TFS and z["role"] == ("RES" if z["side"] == "SELL" else "SUP"), z["zone_id"]
        Z[z["zone_id"]] = {"id": z["zone_id"], "tf": z["tf"], "side": z["side"], "role": z["role"],
                           "m_index": int(z["m_index"]), "m_open": z["m_open"], "lo": float(z["zone_low"]),
                           "hi": float(z["zone_high"]), "width": float(z["width"]), "etype": z["engulf_type"],
                           "hsl": int(z["hsl_count"]), "known": pt(z["known_at"]),
                           "dead": pt(z["dead_at"]) if z["dead_at"] else None}
    flags = read_rows(P.flags, FLAG_COLS)
    rows = []
    for f in flags:
        assert f["in_base"] in ("0", "1") and f["new"] in ("0", "1") and f["zone_flag"] in ("0", "1"), f["setup_id"]
        assert (f["new"] == "1") == (f["in_base"] == "1" and f["zone_flag"] == "1"), f["setup_id"]   # NEW ⊆ BASE
        if f["in_base"] != "1":
            continue
        assert f["side"] in SIDES and f["year"] in YEARS, f["setup_id"]
        T, ready = pt(f["T"]), pt(f["ready_at"])
        assert ready <= T, f["setup_id"]
        r = {"sid": f["setup_id"], "side": f["side"], "B": f["B"], "Bf": float(f["B"]), "Ts": f["T"],
             "readys": f["ready_at"], "T": T, "ready": ready, "year": f["year"], "day": T // 86400,
             "new": f["new"] == "1", "fresh": f["fresh_at_ready"] == "1", "sunz": f["sunday_zone"] == "1",
             "r40f": f["r40_nested_htf"] == "1", "zones": [], "prim": None}
        if r["new"]:
            ids = f["zone_ids"].split(",")
            assert len(ids) == int(f["n_zones"]) and len(set(ids)) == len(ids), r["sid"]
            role = "RES" if r["side"] == "SELL" else "SUP"
            for i in ids:                                            # luật (10): mỗi vùng ghi trong cờ phải đạt cả bốn
                z = Z[i]
                assert (z["role"] == role and z["known"] <= ready and (z["dead"] is None or z["dead"] > T)
                        and z["lo"] <= r["Bf"] <= z["hi"]), (r["sid"], i)
            # 7.10 vùng chính: khung cao nhất; rồi known_at sớm nhất; rồi zone_id nhỏ nhất (so chuỗi)
            r["prim"] = min(ids, key=lambda i: (-TF_RANK[Z[i]["tf"]], Z[i]["known"], i))
            assert Z[r["prim"]]["tf"] == f["top_tf"], r["sid"]
            r["zones"] = ids
        rows.append(r)
    rows.sort(key=lambda r: (r["T"], r["sid"]))
    if P.real:
        cb = Counter((r["year"], r["side"]) for r in rows)
        cn = Counter((r["year"], r["side"]) for r in rows if r["new"])
        assert len(rows) == 4168 and cb == EXPECT_BASE and cn == EXPECT_NEW, (len(rows), cb, cn)
    return {"rows": rows, "Z": Z, "n_flags": len(flags)}


def sample_check(rows) -> tuple:
    """S (mục 8): n(NEW, ALL, ALL) >= 150 và n(NEW, ALL, y) >= 30 mọi năm. Chỉ dùng file cờ."""
    n_all = sum(r["new"] for r in rows)
    n_y = {y: sum(1 for r in rows if r["new"] and r["year"] == y) for y in YEARS}
    return n_all >= N_ALL and all(n_y[y] >= N_YEAR for y in YEARS), n_all, n_y


def candle_times(path: Path) -> list[str]:
    with open(path, encoding="utf-8-sig") as f:
        it = f.readline().strip().split(";").index("time")
        ts = [ln.split(";")[it] for ln in f.read().splitlines() if ln.strip()]
    return ts[:-1]                                                   # bỏ dòng cuối (nến đang chạy), luật 4.0


def isl_sunday(P: Paths, Z: dict, prims) -> dict:
    """7.10: nến m−1 của vùng chính là nến Chủ nhật? None nếu file nến không khớp (chỉ mô tả, không dừng)."""
    out, times = {}, {}
    for zid in sorted(prims):
        z = Z[zid]
        if z["tf"] not in times:
            try:
                times[z["tf"]] = candle_times(P.candles[z["tf"]])
            except (OSError, ValueError):
                times[z["tf"]] = None
        t, m = times[z["tf"]], z["m_index"]
        if t is None or not (1 <= m < len(t)) or t[m] != z["m_open"]:
            out[zid] = None
        else:
            out[zid] = time.gmtime(pt(t[m - 1])).tm_wday == 6
    return out


# ---------------------------------------------------------------- kết quả lệnh (chỉ mở sau khóa và sau S)
def load_outcomes(P: Paths, rows) -> dict:
    cands = [c for c in read_rows(P.cands, NEED["cands"]) if c["tf"] == "M15"]
    best = {}                                                        # luật 12: BASE tính lại phải trùng in_base
    for c in cands:
        if c["fresh_after_T"] != "0":
            continue
        key = (pt(c["T"]), c["side"], c["B"])
        if key not in best or c["setup_id"] < best[key]["setup_id"]:
            best[key] = c
    assert {c["setup_id"] for c in best.values()} == {r["sid"] for r in rows}, "BASE (candidates) khác in_base (cờ)"
    C = {c["setup_id"]: c for c in cands}
    v0 = {t["setup_id"]: t for t in read_rows(P.trades, NEED["trades"]) if t["variant"] == "V0"}
    path = {r["setup_id"]: r["post_path"] for r in read_rows(P.joined, NEED["joined"])}
    ctl = {r["setup_id"]: r for r in read_rows(P.ctl, NEED["ctl"])}
    tmap = {r["id"]: r["setup_id"] for r in read_rows(P.tmap, NEED["tmap"])}
    info = Counter()
    tick = {}
    for r in read_rows(P.tick, NEED["tick"]):
        if r["status"] in ("target", "stop", "timeout") and r["id"] in tmap:
            sid = tmap[r["id"]]
            info["tick_trung_setup"] += sid in tick
            tick[sid] = float(r["tick_r"])
    r40 = {r["setup_id"]: r["nested_htf"] == "1" for r in read_rows(P.r40, NEED["r40"])}
    for r in rows:
        c, v = C[r["sid"]], v0.get(r["sid"])
        assert (c["side"], c["B"], c["T"], c["ready_at"], c["year"]) == (r["side"], r["B"], r["Ts"], r["readys"],
                                                                         r["year"]), r["sid"]
        assert v is not None and v["status"] == "entry", r["sid"]
        assert abs(float(v["R"]) - float(c["result_R"])) < 1e-6, r["sid"]            # V0 = phép đo chuẩn
        r["R"], r["Rg"], r["thr"] = float(c["result_R"]), float(v["Rg"]), float(int(c["through"]))
        r["path"] = path[r["sid"]]
        k = ctl.get(r["sid"])
        shf = int(k["sh_fills"] or 0) if k else 0
        sh = fnum(k["sh_R_mean"]) if k else None
        info["khong_co_doi_chung"] += k is None
        info["sh_fills>0_thieu_sh"] += shf > 0 and sh is None
        r["pair"] = r["R"] - sh if (shf > 0 and sh is not None) else np.nan
        tk = tick.get(r["sid"])
        if tk is not None and r["year"] != "2026":
            info["tick_ngoai_2026_bo"] += 1
            tk = None
        r["tick"] = np.nan if tk is None else tk
        r["r40"] = r40.get(r["sid"], False)
        info["r40_thieu_dong"] += r["sid"] not in r40
        info["r40_khac_cot_co"] += r["r40"] != r["r40f"]
    return dict(info)


# ---------------------------------------------------------------- thống kê
def to_arrays(rows) -> dict:
    A = {k: np.array([r[k] for r in rows], float) for k in ("R", "Rg", "thr", "pair", "tick")}
    A["new"] = np.array([r["new"] for r in rows], bool)
    A["rest"] = ~A["new"]
    A["r40"] = np.array([r["r40"] for r in rows], bool)
    A["cell"] = np.array([CELLS.index((r["year"], r["side"])) for r in rows], int)
    A["day"] = np.array([r["day"] for r in rows], np.int64)
    A["path"] = np.array([r["path"] for r in rows])
    A["year"] = np.array([r["year"] for r in rows])
    return A


def maxdd(vals) -> float:
    eq = peak = dd = 0.0
    for v in vals:
        eq += v
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return dd


def ci95(v):
    return None if len(v) == 0 else [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))]


def day_weights(days: np.ndarray, seed: int = SEED_BOOT, nboot: int = NBOOT) -> np.ndarray:
    """7.5, y như lớp Boot của vòng 39: lấy lại ngày (của BASE) có hoàn lại; trọng số = số lần ngày được chọn."""
    ud, inv = np.unique(days, return_inverse=True)
    rng = np.random.default_rng(seed)
    nd = len(ud)
    W = np.empty((nboot, len(days)))
    for b in range(nboot):
        cnt = np.bincount(rng.integers(0, nd, nd), minlength=nd)
        W[b] = cnt[inv]
    return W


def zone_weights(prim, new, rest, days, seed: int = SEED_ZONE, nboot: int = NBOOT) -> tuple:
    """7.5b: mỗi lần lặp rút vùng chính của NEW (trước) rồi ngày của REST (sau), độc lập, có hoàn lại."""
    zids = sorted({prim[i] for i in np.flatnonzero(new)})
    zix = {z: i for i, z in enumerate(zids)}
    nidx = np.flatnonzero(new)
    zi = np.array([zix[prim[i]] for i in nidx], int)
    ridx = np.flatnonzero(rest)
    rdays, rinv = np.unique(days[ridx], return_inverse=True)
    K, ND = len(zids), len(rdays)
    rng = np.random.default_rng(seed)
    W = np.zeros((nboot, len(days)))
    for b in range(nboot):
        zc = np.bincount(rng.integers(0, K, K), minlength=K)
        dc = np.bincount(rng.integers(0, ND, ND), minlength=ND)
        W[b, nidx] = zc[zi]
        W[b, ridx] = dc[rinv]
    return W, K, ND


def cell_sums(W: np.ndarray, x: np.ndarray, mask: np.ndarray, cell: np.ndarray) -> tuple:
    """Tổng trọng số và tổng trọng số × x theo ô (cột = ô), chỉ dòng thuộc mask có x xác định."""
    ok = mask & ~np.isnan(x)
    M = np.zeros((len(x), len(CELLS)))
    M[np.flatnonzero(ok), cell[ok]] = 1.0
    return W @ M, W @ (M * np.where(ok, x, 0.0)[:, None])


def strat_point(SA, XA, SB, XB, G) -> tuple:
    """Δ* điểm (7.4): w_c ∝ số dòng A có X trong ô c; ô có A > 0 mà B = 0 -> BỎ_Ô, chia lại trọng số.
    Trả (Δ* hoặc None nếu bỏ hết ô / A rỗng, danh sách ô bị bỏ)."""
    G = list(G)
    sa, xa, sb, xb = SA[0, G], XA[0, G], SB[0, G], XB[0, G]
    use = sa > 0
    drop = use & (sb == 0)
    keep = use & ~drop
    bo = [G[i] for i in np.flatnonzero(drop)]
    if not keep.any():
        return None, bo
    w = sa[keep] / sa[keep].sum()
    return float((w * (xa[keep] / sa[keep] - xb[keep] / sb[keep])).sum()), bo


def strat_boot(SA, XA, SB, XB, G) -> tuple:
    """Δ* trên từng lần lặp (7.5/7.5b): w_c^b = trọng số A trong ô / tổng trên C(s, y).
    Bỏ lần lặp có ô với trọng số A > 0 mà B = 0 (và lần lặp A = 0 trên cả nhóm). Trả (mảng Δ*, số lần bỏ)."""
    G = list(G)
    sa, xa, sb, xb = SA[:, G], XA[:, G], SB[:, G], XB[:, G]
    tot = sa.sum(1)
    bad = ((sa > 0) & (sb == 0)).any(1) | (tot == 0)
    with np.errstate(divide="ignore", invalid="ignore"):
        ma = np.where(sa > 0, xa / sa, 0.0)
        mb = np.where(sb > 0, xb / sb, 0.0)
        d = ((sa / tot[:, None]) * (ma - mb)).sum(1)
    return d[~bad], int(bad.sum())


def raw_diff(x, pa, pb, cell, G):
    """Chênh thô (chỉ mô tả): trung bình A − trung bình B trên nhóm, không trọng số."""
    g = np.isin(cell, G) & ~np.isnan(x)
    a, b = x[pa & g], x[pb & g]
    return None if len(a) == 0 or len(b) == 0 else float(a.mean() - b.mean())


def mean_ci(S, X, G) -> tuple:
    s, x = S[:, G].sum(1), X[:, G].sum(1)
    ok = s > 0
    return ci95(x[ok] / s[ok]), int((~ok).sum())


def cell_stats(A, mask, sums, G) -> dict:
    """Số đo 7.3 của một ô (tập × chiều × năm). sums: tổng bootstrap theo ngày của tập này cho R, Rg, pair."""
    idx = np.flatnonzero(mask)
    out = {"n": int(len(idx))}
    if len(idx) == 0:
        return out
    R = A["R"][idx]
    out["R"], out["R_sum"] = float(R.mean()), float(R.sum())
    out["R_ci"], out["R_ci_drops"] = mean_ci(*sums["R"], G)
    out["Rg"] = float(A["Rg"][idx].mean())
    out["Rg_ci"], _ = mean_ci(*sums["Rg"], G)
    out["win"] = float((R > 0).mean())
    out["dd"] = maxdd(R)                                              # thứ tự (T, setup_id)
    out["thr"] = float(A["thr"][idx].mean())
    out["fast"] = float((A["path"][idx] == "STOP_FAST").mean())
    out["react"] = float((A["path"][idx] == "STOP_REACT").mean())
    pm = mask & ~np.isnan(A["pair"])
    out["pair_n"] = int(pm.sum())
    if pm.any():
        out["pair"] = float(A["pair"][pm].mean())
        out["pair_ci"], _ = mean_ci(*sums["pair"], G)
    tm = mask & ~np.isnan(A["tick"])
    out["tick_n"] = int(tm.sum())
    if tm.any():
        out["tick"] = float(A["tick"][tm].mean())
        out["tick_candle"] = float(A["R"][tm].mean())
    return out


def grp(A, mask) -> dict:
    """Mô tả một nhóm (7.8, 7.10): không tiêu chí."""
    idx = np.flatnonzero(mask)
    if len(idx) == 0:
        return {"n": 0}
    return {"n": int(len(idx)), "R": float(A["R"][idx].mean()), "Rg": float(A["Rg"][idx].mean()),
            "thr": float(A["thr"][idx].mean()), "win": float((A["R"][idx] > 0).mean())}


def random_control(A, seed: int = SEED_SUB, nsub: int = NSUB) -> dict:
    """7.6: 2.000 tập con của BASE; mỗi ô rút không hoàn lại đúng số dòng NEW của ô (thứ tự ô = CELLS)."""
    rng = np.random.default_rng(seed)
    idx = [np.flatnonzero(A["cell"] == c) for c in range(len(CELLS))]
    k = [int(A["new"][ix].sum()) for ix in idx]
    nR, nG = np.empty(nsub), np.empty(nsub)
    for b in range(nsub):
        pick = np.concatenate([rng.choice(idx[c], k[c], replace=False) for c in range(len(CELLS)) if k[c] > 0])
        nR[b], nG[b] = A["R"][pick].mean(), A["Rg"][pick].mean()
    newR, newG = float(A["R"][A["new"]].mean()), float(A["Rg"][A["new"]].mean())
    return {"R_new": newR, "R_mean": float(nR.mean()), "p90": float(np.percentile(nR, 90)),
            "p95": float(np.percentile(nR, 95)), "R_rank": float((nR < newR).mean()),
            "Rg_new": newG, "Rg_mean": float(nG.mean()), "Rg_p90": float(np.percentile(nG, 90)),
            "Rg_p95": float(np.percentile(nG, 95)), "Rg_rank": float((nG < newG).mean())}


def top_zone(cnt: Counter, Z: dict):
    """Vùng nhiều dòng nhất; hòa: known_at sớm hơn, rồi zone_id nhỏ hơn (7.10)."""
    return min(cnt, key=lambda z: (-cnt[z], Z[z]["known"], z)) if cnt else None


def evaluate(rows, Z, sun) -> dict:
    A = to_arrays(rows)
    n, cell, new, rest = len(rows), A["cell"], A["new"], A["rest"]
    ONE = np.ones((1, n))
    W = day_weights(A["day"])
    pops = {"NEW": new, "REST": rest, "BASE": np.ones(n, bool), "R40-NEW": A["r40"]}
    # 7.2-7.3: bảng từng tập × chiều × năm
    tab = {}
    for p, pm in pops.items():
        sums = {m: cell_sums(W, A[m], pm, cell) for m in ("R", "Rg", "pair")}
        for s in SIDES3:
            for y in YEARS5:
                G = group(s, y)
                tab[f"{p}|{s}|{y}"] = cell_stats(A, pm & np.isin(cell, G), sums, G)
    # 7.4-7.5: chênh phân tầng NEW − REST, KTC theo ngày (cùng trọng số ngày cho NEW và REST)
    delta, pts = {}, {}
    for m in METRICS:
        pts[m] = (*cell_sums(ONE, A[m], new, cell), *cell_sums(ONE, A[m], rest, cell))
        bs = (*cell_sums(W, A[m], new, cell), *cell_sums(W, A[m], rest, cell))
        for s in SIDES3:
            for y in YEARS5:
                G = group(s, y)
                d, bo = strat_point(*pts[m], G)
                ds, drops = strat_boot(*bs, G)
                delta[f"{m}|{s}|{y}"] = {"strat": d, "bo_o": [cname(c) for c in bo], "ci": ci95(ds),
                                         "ci_drops": drops, "raw": raw_diff(A[m], new, rest, cell, G)}
    del W
    # D*₋ᵧ (mục 8): chênh phân tầng result_R trên 6 ô của ba năm còn lại
    dmy = {}
    for y in YEARS:
        d, bo = strat_point(*pts["R"], [i for i, c in enumerate(CELLS) if c[0] != y])
        dmy[y] = {"strat": d, "bo_o": [cname(c) for c in bo]}
    # 7.5b: KTC theo vùng chính (bootstrap cụm), seed 4141
    prim = [r["prim"] for r in rows]
    Wz, K, ND = zone_weights(prim, new, rest, A["day"])
    dz, zdrops = strat_boot(*cell_sums(Wz, A["R"], new, cell), *cell_sums(Wz, A["R"], rest, cell), range(len(CELLS)))
    del Wz
    zboot = {"ci": ci95(dz), "drops": zdrops, "n_zones": K, "n_rest_days": ND}
    # 7.6: đối chứng chọn ngẫu nhiên, seed 41
    rnd = random_control(A)
    # 7.10: vùng chính, độ dồn, L, L_y
    parr = np.array([p or "" for p in prim], dtype=object)
    cnt_all = Counter(prim[i] for i in np.flatnonzero(new))
    L = top_zone(cnt_all, Z)
    nm = new & (parr != L)                                            # NEW⁻: bỏ hẳn, không chuyển sang REST
    dmin, dmin_bo = strat_point(*cell_sums(ONE, A["R"], nm, cell), *pts["R"][2:], range(len(CELLS)))
    per_year = {}
    for y in YEARS:
        ym = new & (A["year"] == y)
        cy = Counter(prim[i] for i in np.flatnonzero(ym))
        Ly = top_zone(cy, Z)
        nmy = ym & (parr != Ly)                                       # NEW⁻ʸ
        dy, dy_bo = strat_point(*cell_sums(ONE, A["R"], nmy, cell), *pts["R"][2:], group("ALL", y))
        srt = sorted(cy.values(), reverse=True)
        per_year[y] = {"n_new": int(ym.sum()), "n_zones": len(cy), "L_y": Ly, "n_L_y": cy.get(Ly, 0),
                       "top1": srt[0] / ym.sum() if srt else None, "top3": sum(srt[:3]) / ym.sum() if srt else None,
                       "new_minus_n": int(nmy.sum()),
                       "R_new_minus": float(A["R"][nmy].mean()) if nmy.any() else None,
                       "D_minus_y": dy, "D_minus_y_bo": [cname(c) for c in dy_bo]}
    srt_all = sorted(cnt_all.values(), reverse=True)
    top10 = sorted(cnt_all, key=lambda z: (-cnt_all[z], Z[z]["known"], z))[:10]
    zone_desc = {
        "n_zones": len(cnt_all), "L": L, "n_L": cnt_all.get(L, 0),
        "top1": srt_all[0] / new.sum() if srt_all else None, "top3": sum(srt_all[:3]) / new.sum() if srt_all else None,
        "new_minus_n": int(nm.sum()), "R_new_minus": float(A["R"][nm].mean()) if nm.any() else None,
        "D_minus": dmin, "D_minus_bo": [cname(c) for c in dmin_bo], "per_year": per_year,
        "top10": [{"zone_id": z, "tf": Z[z]["tf"], "width": Z[z]["width"], "n": cnt_all[z],
                   "R": float(A["R"][parr == z].mean())} for z in top10]}
    # 7.8 + 7.10: mô tả theo nhóm (không tiêu chí)
    pz = [Z[p] if p else None for p in prim]
    sel = lambda f: np.array([bool(r["new"] and f(r, z)) for r, z in zip(rows, pz)], bool)
    desc = {
        "Khung cao nhất (= khung vùng chính)": {tf: grp(A, sel(lambda r, z, tf=tf: z["tf"] == tf)) for tf in ZONE_TFS},
        "Nhãn vùng chính (ISL_RÂU = PERFECT, ISL_THÂN = DOMINANT)": {
            "ISL_RÂU": grp(A, sel(lambda r, z: z["etype"] == "PERFECT")),
            "ISL_THÂN": grp(A, sel(lambda r, z: z["etype"] == "DOMINANT"))},
        "fresh_at_ready": {"1": grp(A, sel(lambda r, z: r["fresh"])), "0": grp(A, sel(lambda r, z: not r["fresh"]))},
        "Số HSL vùng chính": {"2": grp(A, sel(lambda r, z: z["hsl"] == 2)), "≥ 3": grp(A, sel(lambda r, z: z["hsl"] >= 3))},
        "NEW vòng 40 (nested_htf)": {"trùng": grp(A, new & A["r40"]), "không trùng": grp(A, new & ~A["r40"])},
        "Có nến Chủ nhật trong m−3..m+1 (sunday_zone)": {"1": grp(A, sel(lambda r, z: r["sunz"])),
                                                          "0": grp(A, sel(lambda r, z: not r["sunz"]))},
        "ISL trên nến Chủ nhật (nến m−1 của vùng chính)": {
            "có": grp(A, sel(lambda r, z: sun.get(r["prim"]) is True)),
            "không": grp(A, sel(lambda r, z: sun.get(r["prim"]) is False)),
            "không rõ (file nến không khớp)": grp(A, sel(lambda r, z: sun.get(r["prim"]) is None))},
        "Vùng chính H1: tuổi tại ready_at": {
            "< 1 nến H1": grp(A, sel(lambda r, z: z["tf"] == "H1" and r["ready"] - z["known"] < PERIOD["H1"])),
            "≥ 1 nến H1": grp(A, sel(lambda r, z: z["tf"] == "H1" and r["ready"] - z["known"] >= PERIOD["H1"]))},
    }
    M = {"tab": tab, "delta": delta, "D_minus_year_out": dmy, "zone_boot": zboot, "random": rnd,
         "zones": zone_desc, "desc": desc}
    M["criteria"], M["short_sides"] = criteria(M)
    return M


# ---------------------------------------------------------------- tiêu chí (mục 8, áp máy móc)
def criteria(M) -> tuple:
    tab, dl = M["tab"], M["delta"]
    nN = lambda s, y: tab[f"NEW|{s}|{y}"]["n"]
    RN = lambda s, y: tab[f"NEW|{s}|{y}"].get("R")
    D = lambda m, s, y: dl[f"{m}|{s}|{y}"]["strat"]
    ci_lo = (dl["R|ALL|ALL"]["ci"] or [None])[0]
    ci_lo_zone = (M["zone_boot"]["ci"] or [None])[0]
    TK = tab["NEW|ALL|ALL"].get("tick")
    PAIR = tab["NEW|ALL|ALL"].get("pair")
    dPAIR, dTK = D("pair", "ALL", "ALL"), D("tick", "ALL", "2026")
    p90, p95 = M["random"]["p90"], M["random"]["p95"]
    zd = M["zones"]
    py = zd["per_year"]
    dmy = {y: M["D_minus_year_out"][y]["strat"] for y in YEARS}
    v = lambda x: None if x is None else round(float(x), 6)
    yr = lambda f: {y: v(f(y)) for y in YEARS}
    c = {}
    nY = {y: nN("ALL", y) for y in YEARS}
    c["S"] = {"ok": nN("ALL", "ALL") >= N_ALL and all(nY[y] >= N_YEAR for y in YEARS),
              "value": {"n_NEW": nN("ALL", "ALL"), "theo_nam": nY}, "rule": "n ≥ 150; mỗi năm ≥ 30"}
    c["P1"] = {"ok": all(gt(RN("ALL", y), 0) for y in YEARS), "value": yr(lambda y: RN("ALL", y)),
               "rule": "R(NEW, ALL, y) > 0 mọi năm"}
    c["P2"] = {"ok": gt(TK, 0), "value": v(TK), "rule": "TK(NEW) > 0"}
    c["P3"] = {"ok": gt(D("R", "ALL", "ALL"), 0) and gt(ci_lo, 0) and gt(ci_lo_zone, 0),
               "value": {"D*": v(D("R", "ALL", "ALL")), "CI_lo": v(ci_lo), "CI_lo_zone": v(ci_lo_zone)},
               "rule": "D*(ALL, ALL) > 0, CI_lo > 0, CI_lo_zone > 0"}
    c["P4"] = {"ok": nN("BUY", "ALL") >= N_SIDE and nN("SELL", "ALL") >= N_SIDE
               and gt(RN("BUY", "ALL"), 0) and gt(RN("SELL", "ALL"), 0),
               "value": {s: {"n": nN(s, "ALL"), "R": v(RN(s, "ALL"))} for s in SIDES},
               "rule": "mỗi chiều n ≥ 30 và R > 0"}
    c["P5"] = {"ok": all(ge(D("R", "ALL", y), 0) for y in YEARS), "value": yr(lambda y: D("R", "ALL", y)),
               "rule": "D*(ALL, y) ≥ 0 mọi năm"}
    c["P6"] = {"ok": gt(RN("ALL", "ALL"), p95) and gt(PAIR, 0) and gt(dPAIR, 0),
               "value": {"R_NEW": v(RN("ALL", "ALL")), "p95": v(p95), "PAIR": v(PAIR), "ΔPAIR*": v(dPAIR)},
               "rule": "R(NEW) > p95, PAIR(NEW) > 0, ΔPAIR* > 0"}
    c["P7"] = {"ok": all(gt(py[y]["R_new_minus"], 0) for y in YEARS) and gt(zd["D_minus"], 0),
               "value": {"R(NEW⁻ʸ)": yr(lambda y: py[y]["R_new_minus"]), "D*⁻(ALL, ALL)": v(zd["D_minus"])},
               "rule": "R(NEW⁻ʸ) > 0 mọi năm và D*⁻(ALL, ALL) > 0"}
    c["Q1"] = {"ok": sum(gt(D("R", "ALL", y), 0) for y in YEARS) >= 3 and gt(D("R", "ALL", "ALL"), 0),
               "value": {"theo_nam": yr(lambda y: D("R", "ALL", y)), "ALL": v(D("R", "ALL", "ALL"))},
               "rule": "≥ 3 năm D*(ALL, y) > 0 và D*(ALL, ALL) > 0"}
    c["Q2"] = {"ok": sum(lt(D("thr", "ALL", y), 0) for y in YEARS) >= 3 and lt(D("thr", "ALL", "ALL"), 0),
               "value": {"theo_nam": yr(lambda y: D("thr", "ALL", y)), "ALL": v(D("thr", "ALL", "ALL"))},
               "rule": "≥ 3 năm ΔTHR*(ALL, y) < 0 và ΔTHR*(ALL, ALL) < 0"}
    c["Q3"] = {"ok": gt(D("Rg", "ALL", "ALL"), 0), "value": v(D("Rg", "ALL", "ALL")), "rule": "ΔG*(ALL, ALL) > 0"}
    c["Q4"] = {"ok": ge(dTK, 0), "value": v(dTK), "rule": "ΔTK* ≥ 0"}
    c["Q5"] = {"ok": gt(RN("ALL", "ALL"), p90), "value": {"R_NEW": v(RN("ALL", "ALL")), "p90": v(p90)},
               "rule": "R(NEW, ALL, ALL) > p90 (chặt)"}
    c["Q6"] = {"ok": gt(PAIR, 0) and gt(dPAIR, 0), "value": {"PAIR": v(PAIR), "ΔPAIR*": v(dPAIR)},
               "rule": "PAIR(NEW) > 0 và ΔPAIR* > 0"}
    short = [s for s in SIDES if nN(s, "ALL") < N_SIDE]
    c["Q7"] = {"ok": all(gt(D("R", s, "ALL"), 0) for s in SIDES if s not in short),
               "value": {s: ("THIẾU_MẪU_CHIỀU" if s in short else v(D("R", s, "ALL"))) for s in SIDES},
               "rule": "D*(s, ALL) > 0 với mỗi chiều n ≥ 30"}
    c["Q8"] = {"ok": all(gt(dmy[y], 0) for y in YEARS), "value": {y: v(dmy[y]) for y in YEARS},
               "rule": "D*₋ᵧ > 0 mọi năm"}
    c["Q9"] = {"ok": gt(zd["D_minus"], 0) and sum(gt(py[y]["D_minus_y"], 0) for y in YEARS) >= 3,
               "value": {"D*⁻(ALL, ALL)": v(zd["D_minus"]), "D*⁻ʸ(ALL, y)": yr(lambda y: py[y]["D_minus_y"])},
               "rule": "D*⁻(ALL, ALL) > 0 và ≥ 3 năm D*⁻ʸ(ALL, y) > 0"}
    for k in c:
        c[k]["ok"] = bool(c[k]["ok"])
    return c, short


def verdict(c: dict, short: list) -> tuple:
    if not c["S"]["ok"]:
        v = "INSUFFICIENT_SAMPLE"
    elif all(c[f"P{i}"]["ok"] for i in range(1, 8)):
        v = "PASS"
    elif all(c[f"Q{i}"]["ok"] for i in range(1, 10)):
        v = "PROMISING_BUT_NOT_PROVEN"
    else:
        v = "FAIL"
    return v, v + (" (một chiều thiếu mẫu)" if short else "")


# ---------------------------------------------------------------- báo cáo
def f3(x):
    return "—" if x is None else f"{x:+.3f}".replace(".", ",")


def f1(x):
    return "—" if x is None else f"{x:.1f}".replace(".", ",")


def pc(x):
    return "—" if x is None else f"{100 * x:.1f}%".replace(".", ",")


def fci(c):
    return "—" if c is None else f"[{c[0]:+.3f}; {c[1]:+.3f}]".replace(".", ",")


def zc(zid) -> str:
    return str(zid).replace("|", "\\|")                               # mã vùng có '|': thoát để không vỡ bảng


def fmt_metric(m, x):
    if x is None:
        return "không xác định"
    return f"{100 * x:+.1f} điểm %".replace(".", ",") if m == "thr" else f3(x)


def fmt_ci_metric(m, c):
    if c is None:
        return "—"
    if m == "thr":
        return f"[{100 * c[0]:+.1f}; {100 * c[1]:+.1f}]".replace(".", ",")
    return fci(c)


def report(M, meta) -> str:
    L = ["# R411 vòng 41 — đánh giá vùng Engulf BASIC + ISL + HSL (sinh tự động, giao thức đã khóa)", ""]
    L.append(f"- Chế độ: **{meta['mode']}**. Khóa: " + "; ".join(f"{k} `{v[:12]}…`" for k, v in meta["hashes"].items()))
    L.append(f"- Số dòng: {meta['counts']}")
    L.append(f"- Ghi chú nối dữ liệu: {meta['join_info']}")
    L.append("- NEW = dòng BASE có cờ luật (10); REST = BASE − NEW; R40-NEW (nested_htf = 1) chỉ để tham chiếu.")
    L.append("- KTC 95%: bootstrap theo ngày UTC của T, seed 38, 2.000 lần (7.5). Sụt vốn cộng dồn theo (T, setup_id).")
    L.append("")
    tab = M["tab"]
    for s in SIDES3:
        L.append(f"## Chiều {s}: số đo mục 7.3")
        L.append("")
        L.append("| Tập | Năm | n | R sau chi phí [KTC 95%] | Tổng R | R trước spread [KTC] | Thắng | Sụt vốn (R) | Xuyên B "
                 "| STOP_FAST | STOP_REACT | Chênh cặp mức ngẫu nhiên [KTC] (n) | Tick 2026: n; R tick; R nến cùng lệnh |")
        L.append("|---|---|---:|---|---:|---|---:|---:|---:|---:|---:|---|---|")
        for p in ("NEW", "REST", "BASE", "R40-NEW"):
            for y in YEARS5:
                c = tab[f"{p}|{s}|{y}"]
                if c["n"] == 0:
                    L.append(f"| {p} | {y} | 0 | | | | | | | | | | |")
                    continue
                pair = (f"{f3(c.get('pair'))} {fci(c.get('pair_ci'))} ({c['pair_n']})" if c["pair_n"] else "—")
                tk = (f"{c['tick_n']}; {f3(c['tick'])}; {f3(c['tick_candle'])}" if c["tick_n"] else "—")
                L.append(f"| {p} | {y} | {c['n']} | {f3(c['R'])} {fci(c['R_ci'])} | {f1(c['R_sum'])} | "
                         f"{f3(c['Rg'])} {fci(c['Rg_ci'])} | {pc(c['win'])} | {f1(c['dd'])} | {pc(c['thr'])} | "
                         f"{pc(c['fast'])} | {pc(c['react'])} | {pair} | {tk} |")
        L.append("")
    L.append("## Chênh NEW − REST (mục 7.4–7.5)")
    L.append("")
    L.append("Δ* = Σ w_c (X̄ NEW − X̄ REST) trên ô năm × chiều, w_c = số dòng NEW có X trong ô / tổng. "
             "KTC theo ngày dùng cùng trọng số ngày cho NEW và REST; lần lặp có ô NEW > 0 mà REST = 0 bị bỏ (cột “Lần bỏ”). "
             "Chênh thô chỉ để mô tả, không dùng trong tiêu chí. Xuyên B ghi theo điểm %.")
    L.append("")
    for m in METRICS:
        L.append(f"### {MNAME[m]}")
        L.append("")
        L.append("| Chiều | Năm | Δ* phân tầng | KTC 95% theo ngày | Lần bỏ | Chênh thô (mô tả) | BỎ_Ô |")
        L.append("|---|---|---|---|---:|---|---|")
        for s in SIDES3:
            for y in YEARS5:
                d = M["delta"][f"{m}|{s}|{y}"]
                bo = ", ".join(f"BỎ_Ô {x}" for x in d["bo_o"]) or "—"
                L.append(f"| {s} | {y} | {fmt_metric(m, d['strat'])} | {fmt_ci_metric(m, d['ci'])} | {d['ci_drops']} | "
                         f"{fmt_metric(m, d['raw'])} | {bo} |")
        L.append("")
    L.append("### D*₋ᵧ: chênh phân tầng `result_R` trên 6 ô của ba năm còn lại (Q8)")
    L.append("")
    L.append("| Bỏ năm | D*₋ᵧ | BỎ_Ô |")
    L.append("|---|---|---|")
    for y in YEARS:
        d = M["D_minus_year_out"][y]
        L.append(f"| {y} | {fmt_metric('R', d['strat'])} | {', '.join(d['bo_o']) or '—'} |")
    L.append("")
    zb = M["zone_boot"]
    L.append("## KTC theo vùng chính (bootstrap cụm, mục 7.5b, seed 4141)")
    L.append("")
    L.append(f"- D*(ALL, ALL) = {f3(M['delta']['R|ALL|ALL']['strat'])}; KTC theo ngày {fci(M['delta']['R|ALL|ALL']['ci'])} "
             f"(bỏ {M['delta']['R|ALL|ALL']['ci_drops']} lần); KTC theo vùng {fci(zb['ci'])} (bỏ {zb['drops']} lần).")
    L.append(f"- Số vùng chính của NEW: {zb['n_zones']}; số ngày của REST: {zb['n_rest_days']}.")
    L.append("")
    r = M["random"]
    L.append("## Đối chứng")
    L.append("")
    L.append("Chọn ngẫu nhiên (7.6): 2.000 tập con của BASE, mỗi ô năm × chiều rút không hoàn lại đúng số dòng NEW, seed 41.")
    L.append("")
    L.append("| Số đo | NEW | Trung bình tập con | p90 | p95 | NEW cao hơn (tỷ lệ tập con) |")
    L.append("|---|---|---|---|---|---|")
    L.append(f"| R sau chi phí | {f3(r['R_new'])} | {f3(r['R_mean'])} | {f3(r['p90'])} | {f3(r['p95'])} | {pc(r['R_rank'])} |")
    L.append(f"| R trước spread (chỉ báo thêm) | {f3(r['Rg_new'])} | {f3(r['Rg_mean'])} | {f3(r['Rg_p90'])} | "
             f"{f3(r['Rg_p95'])} | {pc(r['Rg_rank'])} |")
    L.append("")
    L.append("Mức ngẫu nhiên (7.7): PAIR = trung bình (`result_R − sh_R_mean`), dòng `sh_fills > 0`.")
    L.append("")
    L.append("| Năm | PAIR(NEW) (n) | PAIR(REST) (n) | ΔPAIR* phân tầng | KTC theo ngày |")
    L.append("|---|---|---|---|---|")
    for y in YEARS5:
        a, b, d = tab[f"NEW|ALL|{y}"], tab[f"REST|ALL|{y}"], M["delta"][f"pair|ALL|{y}"]
        L.append(f"| {y}{' (mô tả)' if y != 'ALL' else ''} | {f3(a.get('pair'))} ({a.get('pair_n', 0)}) | "
                 f"{f3(b.get('pair'))} ({b.get('pair_n', 0)}) | {fmt_metric('pair', d['strat'])} | {fci(d['ci'])} |")
    L.append("")
    L.append("## Mô tả (mục 7.8 và 7.10; không tiêu chí, không kết luận riêng)")
    L.append("")
    for title, groups in M["desc"].items():
        L.append(f"**{title}**")
        L.append("")
        L.append("| Nhóm (NEW) | n | R sau chi phí | R trước spread | Xuyên B | Thắng |")
        L.append("|---|---:|---|---|---:|---:|")
        for g, d in groups.items():
            L.append(f"| {g} | {d['n']} | {f3(d.get('R'))} | {f3(d.get('Rg'))} | {pc(d.get('thr'))} | {pc(d.get('win'))} |")
        L.append("")
    zd = M["zones"]
    L.append("**Vùng chính và độ dồn (7.10)**")
    L.append("")
    L.append("| Năm | n NEW | Số vùng chính | Tỷ lệ 1 vùng lớn nhất | Tỷ lệ 3 vùng lớn nhất | L_y (n) | n NEW⁻ʸ | R(NEW⁻ʸ) | D*⁻ʸ(ALL, y) |")
    L.append("|---|---:|---:|---:|---:|---|---:|---|---|")
    for y in YEARS:
        p = zd["per_year"][y]
        L.append(f"| {y} | {p['n_new']} | {p['n_zones']} | {pc(p['top1'])} | {pc(p['top3'])} | `{zc(p['L_y'])}` ({p['n_L_y']}) | "
                 f"{p['new_minus_n']} | {f3(p['R_new_minus'])} | {fmt_metric('R', p['D_minus_y'])}"
                 f"{' ' + ', '.join('BỎ_Ô ' + x for x in p['D_minus_y_bo']) if p['D_minus_y_bo'] else ''} |")
    L.append(f"| Gộp | {sum(zd['per_year'][y]['n_new'] for y in YEARS)} | {zd['n_zones']} | {pc(zd['top1'])} | "
             f"{pc(zd['top3'])} | L = `{zc(zd['L'])}` ({zd['n_L']}) | {zd['new_minus_n']} | {f3(zd['R_new_minus'])} | "
             f"D*⁻(ALL, ALL) {fmt_metric('R', zd['D_minus'])} |")
    L.append("")
    L.append("10 vùng chính lớn nhất:")
    L.append("")
    L.append("| Mã vùng | Khung | Độ rộng | Số dòng NEW | R trung bình |")
    L.append("|---|---|---:|---:|---|")
    for z in zd["top10"]:
        width = f"{z['width']:.3f}".replace(".", ",")
        L.append(f"| `{zc(z['zone_id'])}` | {z['tf']} | {width} | {z['n']} | {f3(z['R'])} |")
    L.append("")
    L.append("## Tiêu chí (mục 8, áp máy móc)")
    L.append("")
    L.append("| Điều | Luật | Số đo | Kết quả |")
    L.append("|---|---|---|---|")
    for k, c in M["criteria"].items():
        val = json.dumps(c["value"], ensure_ascii=False).replace('"', "")
        L.append(f"| {k} | {c['rule']} | {val} | {'Đạt' if c['ok'] else 'Không'} |")
    L.append("")
    L.append(f"**Kết luận: {meta['label']}**")
    L.append("")
    L.append(f"> {meta['sentence']}")
    if meta.get("after"):
        L.append("")
        L.append(meta["after"])
    return "\n".join(L) + "\n"


def jsonable(x):
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, (np.bool_, bool)):
        return bool(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating, float)):
        return None if np.isnan(x) else float(x)
    return x


# ---------------------------------------------------------------- chạy
def run(P: Paths) -> int:
    hashes = check_lock(P)                                            # (1) trước mọi việc khác
    if P.outd.exists():                                               # (2) chạy đúng một lần (7.9)
        print(f"TỪ CHỐI: {P.outd} đã có. Đánh giá chỉ chạy đúng một lần (mục 7.9); không ghi đè.")
        return 3
    concl = conclusions(P.spec.read_bytes())
    D = load_defs(P)                                                  # (3) chỉ định nghĩa
    rows, Z = D["rows"], D["Z"]
    ok_s, n_all, n_y = sample_check(rows)
    sun = isl_sunday(P, Z, {r["prim"] for r in rows if r["new"]})
    mode = "thật" if P.real else "dữ liệu giả"
    counts = (f"cờ {D['n_flags']}; BASE {len(rows)}; NEW {n_all}; REST {len(rows) - n_all}; NEW theo năm "
              + ", ".join(f"{y} {n_y[y]}" for y in YEARS))
    P.outd.mkdir(parents=True)                                        # (4) từ đây coi như đã chạy
    (P.outd / "started.txt").write_text(f"Bắt đầu {time.strftime('%Y-%m-%d %H:%M:%S')} (giờ máy); chế độ {mode}\n"
                                        + "".join(f"{k}={v}\n" for k, v in hashes.items()), encoding="utf-8")
    if not ok_s:                                                      # 6.7: dừng trước khi mở kết quả
        c = {"S": {"ok": False, "value": {"n_NEW": n_all, "theo_nam": n_y}, "rule": "n ≥ 150; mỗi năm ≥ 30"}}
        meta = {"mode": mode, "hashes": hashes, "counts": counts, "join_info": "không mở file kết quả",
                "label": "INSUFFICIENT_SAMPLE", "sentence": INSUFF_TEXT, "after": ""}
        txt = ["# R411 vòng 41 — đánh giá vùng Engulf (sinh tự động)", "", f"- Chế độ: {mode}. {counts}", "",
               "| Điều | Luật | Số đo | Kết quả |", "|---|---|---|---|",
               f"| S | {c['S']['rule']} | {json.dumps(c['S']['value'], ensure_ascii=False)} | Không |", "",
               f"**Kết luận: INSUFFICIENT_SAMPLE (tính là FAIL)**", "", f"> {INSUFF_TEXT}", ""]
        (P.outd / "tables.md").write_text("\n".join(txt), encoding="utf-8")
        js = {"mode": mode, "hashes": hashes, "counts": counts, "criteria": c, "verdict": "INSUFFICIENT_SAMPLE",
              "counts_as": "FAIL", "label": "INSUFFICIENT_SAMPLE", "conclusion": INSUFF_TEXT}
        (P.outd / "numbers.json").write_text(json.dumps(jsonable(js), ensure_ascii=False, indent=1), encoding="utf-8")
        print(counts)
        print("VERDICT INSUFFICIENT_SAMPLE (tính là FAIL)")
        print(INSUFF_TEXT)
        return 0
    info = load_outcomes(P, rows)                                     # (5) mở kết quả
    M = evaluate(rows, Z, sun)
    v, label = verdict(M["criteria"], M["short_sides"])
    sentence, after = concl[v]
    meta = {"mode": mode, "hashes": hashes, "counts": counts, "join_info": json.dumps(info, ensure_ascii=False),
            "label": label, "sentence": sentence, "after": after}
    (P.outd / "tables.md").write_text(report(M, meta), encoding="utf-8")
    js = {"mode": mode, "hashes": hashes, "counts": counts, "join_info": info, **M, "verdict": v, "label": label,
          "conclusion": sentence, "conclusion_after": after}
    (P.outd / "numbers.json").write_text(json.dumps(jsonable(js), ensure_ascii=False, indent=1), encoding="utf-8")
    print(counts)
    for k, c in M["criteria"].items():
        print(f"{k} {'Đạt' if c['ok'] else 'Không'} {json.dumps(jsonable(c['value']), ensure_ascii=False)}")
    print("VERDICT", label)
    print(sentence)
    print("->", P.outd / "tables.md")
    return 0


# ---------------------------------------------------------------- tự kiểm trên dữ liệu giả (không đụng dữ liệu thật)
FIX = ROOT / R41 / "eval_fixture"
H_CANDS = ("setup_id;tf;side;A;B;ready_at;fresh_at;fresh_after_T;touch_bar;touch_m1;entry_how;T;year;m5_i_time;struct;"
           "struct_fresh;rare_fresh;higher;n_zones;zones_cb;pt_struct_fresh;pt_rare_fresh;pt_higher;pt_touched_zones;"
           "grade_cb;grade_pt;approach;close5_prev;open5_i;burst;r6;r24;road_r;road_tf;road_level;road_pivot_t;road_dist;"
           "atr_prev;spread;spread_R;fail_pre_cb;fail_pre_pt;dedup_spec_kept;dedup_chain_kept;first_fail_reason;core_cb;"
           "core_pt;core_chain;risk_scale;rg_count;rg_rate;through;through_known;fill;sl;tp;result_R;mfe_R;mae_R;t_2r;"
           "t_exit;exit_kind")
H_TRADES = ("setup_id;variant;status;side;year;T;core;graded;fresh_after_T;open_beyond_B;through;atr_prev;B;far;mid;"
            "brange_atr;sp_prev;how;k_minute;entry_t;fill;stop;risk_atr;risk;R;exit;exit_t;Rg;exitg;v1_bars")
H_JOINED = ("setup_id;tf;side;A;B;ready_at;post_fresh_at;fresh_after_T;T;year;post_through;post_result_R;post_path;"
            "post_pen30_atr;post_hit_zone_far")
H_CTL = "setup_id;year;side;core;result_R;dir_R;mk_R;mk_opp_R;sh_fills;sh_R_mean;sh_R_first;day_fills;day_R_mean;day_R_pick"
H_TMAP = "id;tf;bar_time;end_time;dir;level;atr;ohlc_r;road_r;setup_id;T;year;core;graded;status;k_minute;R"
H_TICK = ("id;tf;bar_time;dir;level;atr;ohlc_r;status;ticks;trigger_msc;fill_msc;entry;stop;target;tick_r;exit_msc;"
          "mfe_r;mae_r;spread")
H_R40 = "setup_id;side;T;year;fresh_after_T;nested_htf;zone_id;zone_tf"
FX_START = calendar.timegm((2022, 11, 1, 0, 0, 0))
FX_END = calendar.timegm((2023, 3, 1, 0, 0, 0))


def _wcsv(path: Path, head: str, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = head.split(";")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(head + "\n")
        for r in rows:
            f.write(";".join(str(r.get(c, "")) for c in cols) + "\n")


def fx_build(root: Path, kind: str, seed: int = 7) -> None:
    """Dựng một bộ dữ liệu giả đủ mọi file đầu vào (tên giống hệt) dưới root. kind: pos, null, onezone, mix, boo, insuff."""
    rng = np.random.default_rng(seed)
    P = Paths(root)
    # nến liên tục (có nến Chủ nhật) + 1 dòng cuối "đang chạy"
    for tf in ZONE_TFS:
        p = PERIOD[tf]
        P.candles[tf].parent.mkdir(parents=True, exist_ok=True)
        with open(P.candles[tf], "w", encoding="utf-8", newline="") as f:
            f.write("time;open;high;low;close;tick_volume;spread;real_volume\n")
            for i in range((FX_END - FX_START) // p + 1):
                f.write(f"{ft(FX_START + i * p)};1.000;1.000;1.000;1.000;0;0;0\n")
    zones, mnext = {}, defaultdict(lambda: 3)
    step = {"D1": 1, "H4": 2, "H1": 3}

    def mkzone(tf, side, lo, hi, m=None, dead=None):
        if m is None:
            m = mnext[(tf, side)]
            mnext[(tf, side)] += step[tf]
        p, role = PERIOD[tf], ("RES" if side == "SELL" else "SUP")
        tm = FX_START + m * p
        sun3 = int(any(time.gmtime(FX_START + k * p).tm_wday == 6 for k in range(m - 3, m + 2)))
        z = {"zone_id": f"{tf}|{side}|{ft(tm)}|v1", "zone_key": f"{tf}|{ft(tm)}|{role}", "tf": tf, "side": side,
             "role": role, "m_index": m, "m_open": ft(tm), "m_close": ft(tm + p), "isl": f"{(lo + hi) / 2:.3f}",
             "zone_low": f"{lo:.3f}", "zone_high": f"{hi:.3f}", "width": f"{hi - lo:.3f}",
             "engulf_type": "PERFECT" if rng.random() < 0.35 else "DOMINANT",
             "hsl_count": int(rng.choice([2, 3, 5, 9, 14])), "hsl_upper_tip": 1, "hsl_lower_tip": 1,
             "hsl_window_full": 0, "sunday_m3_m1": sun3, "known_at": ft(tm + 2 * p),
             "dead_at": ft(dead) if dead else "", "touched_at": "", "_lo": lo, "_hi": hi, "_known": tm + 2 * p}
        assert z["zone_id"] not in zones
        zones[z["zone_id"]] = z
        return z

    def price_zone(side, base):
        lo = round(base + rng.uniform(0, 5), 3)
        return lo, round(lo + rng.uniform(4, 15), 3)

    n_new = {("2023", "BUY"): 70, ("2023", "SELL"): 60, ("2024", "BUY"): 50, ("2024", "SELL"): 90,
             ("2025", "BUY"): 45, ("2025", "SELL"): 50, ("2026", "BUY"): 110, ("2026", "SELL"): 55}
    n_rest = {c: (150 if c[0] == "2026" else 200) for c in CELLS}
    if kind == "mix":
        n_new = {c: 25 for c in CELLS}
        n_new[("2026", "BUY")] = 240
        n_rest = {c: 220 for c in CELLS}
        n_rest[("2026", "BUY")] = 30
    if kind == "boo":
        n_rest[("2025", "SELL")] = 0
    if kind == "insuff":
        n_new[("2025", "BUY")] = n_new[("2025", "SELL")] = 10
    rows, used = [], set()

    def add(side, year, T, ready, B, zl, extra=None):
        key = (T, side, f"{B:.3f}")
        if key in used:
            return False
        used.add(key)
        sid = f"M15|{side}|{ft(ready - 3600)}|{ft(ready)}|x{len(rows):05d}"
        rows.append({"sid": sid, "side": side, "year": year, "T": T, "ready": ready, "B": f"{B:.3f}", "zl": zl,
                     "new": bool(zl), "fresh_after_T": "0", "in_base": "1", **(extra or {})})
        return True

    def rtime(days):
        while True:
            T = int(rng.choice(days)) + int(rng.integers(3600, 22 * 3600)) // 60 * 60
            yield T, T - int(rng.integers(1, 40)) * 900

    L_zone = mkzone("D1", "BUY", 900.0, 960.0) if kind == "onezone" else None
    for yi, y in enumerate(YEARS):
        yy = int(y)
        end = calendar.timegm((yy, 9, 20, 0, 0, 0) if y == "2026" else (yy, 12, 20, 0, 0, 0))
        days = [d for d in range(calendar.timegm((yy, 1, 3, 0, 0, 0)), end, 86400) if time.gmtime(d).tm_wday < 5]
        gen = rtime(days)
        for s in SIDES:
            nz = 10 if kind != "mix" else 5
            pool = []
            for k in range(nz):
                tf = ZONE_TFS[k % 3]
                lo, hi = price_zone(s, (1000 if s == "BUY" else 5000) + 400 * yi + 30 * k)
                dead = calendar.timegm((2027, 6, 1, 0, 0, 0)) if k % 4 == 1 else None
                z = mkzone(tf, s, lo, hi, dead=dead)
                comp = None
                if k % 3 == 0:                                        # vùng đi kèm: khung thấp hơn
                    comp = mkzone("H4", s, lo, hi)
                elif k % 3 == 2:                                      # cùng khung H1, biết muộn hơn
                    comp = mkzone("H1", s, lo, hi)
                pool.append((z, comp))
            wts = rng.dirichlet(np.full(nz, 3.0))
            cnt = 0
            while cnt < n_new[(y, s)]:
                z, comp = pool[int(rng.choice(nz, p=wts))]
                T, ready = next(gen)
                zl = [z] + ([comp] if comp is not None and rng.random() < 0.6 else [])
                cnt += add(s, y, T, ready, rng.uniform(z["_lo"], z["_hi"]), zl)
            if kind == "onezone" and s == "BUY":                     # vùng L: một vùng D1 qua cả 4 năm
                cnt = 0
                while cnt < 35:
                    T, ready = next(gen)
                    cnt += add(s, y, T, ready, rng.uniform(900.0, 960.0), [L_zone], {"L": True})
            cnt = 0
            while cnt < n_rest[(y, s)]:
                T, ready = next(gen)
                cnt += add(s, y, T, ready, rng.uniform(100, 9000), [])
            if y == "2023":                                           # vùng H1 trẻ: tuổi < 1 nến và ≥ 1 nến
                for j in range(2):
                    m = (calendar.timegm((2023, 1, 9, 0, 0, 0)) - FX_START) // 3600 + 50 * j + (7 if s == "SELL" else 0)
                    lo, hi = price_zone(s, 8000 + 50 * j + (500 if s == "SELL" else 0))
                    z = mkzone("H1", s, lo, hi, m=m)
                    for q in range(3):
                        ready = z["_known"] + (1800 if j == 0 else 7200) + 900 * q
                        add(s, y, ready + 600 * (q + 1), ready, rng.uniform(lo, hi), [z])
    # dòng ngoài BASE: fresh_after_T = 1 và dòng trùng (T, chiều, B) có setup_id lớn hơn
    base_rows = list(rows)
    for i in range(20):
        r = dict(base_rows[int(rng.integers(len(base_rows)))])
        r.update({"sid": r["sid"] + f"|fresh{i}", "fresh_after_T": "1", "in_base": "0", "new": False, "T": r["T"] + 60})
        rows.append(r)
    for i in range(10):
        r = dict(base_rows[int(rng.integers(len(base_rows)))])
        r.update({"sid": r["sid"] + f"|dup{i}", "in_base": "0", "new": False})
        rows.append(r)
    # kết quả giả
    p_new, p_rest, t_new, t_rest = {"pos": (0.6, 0.3, 0.25, 0.55), "boo": (0.6, 0.3, 0.25, 0.55),
                                    "null": (0.3, 0.3, 0.5, 0.5), "onezone": (0.2, 0.3, 0.5, 0.5),
                                    "mix": (0.3, 0.3, 0.5, 0.5), "insuff": (0.6, 0.3, 0.25, 0.55)}[kind]

    def draw(p):
        if rng.random() < 0.1:
            return rng.uniform(-0.8, 1.5)
        return 2 - rng.uniform(0.02, 0.1) if rng.random() < p else -1 - rng.uniform(0.02, 0.1)

    for r in rows:
        r["R"] = (1.9 + rng.uniform(0, 0.05)) if r.get("L") else draw(p_new if r["new"] else p_rest)
        r["thr"] = int(rng.random() < (t_new if r["new"] else t_rest))
    if kind == "mix":                                                 # trung bình ô chính xác: NEW = REST − 0,1
        lvl = {c: (0.8 if c == ("2026", "BUY") else -0.3) for c in CELLS}
        bucket = defaultdict(list)
        for r in rows:
            if r["in_base"] == "1":
                bucket[((r["year"], r["side"]), r["new"])].append(r)
        for (c, isnew), rs in bucket.items():
            e = rng.choice([1.5, -1.5], len(rs)) * rng.uniform(0.8, 1.2, len(rs))
            e -= e.mean()
            for r, x in zip(rs, e):
                r["R"] = lvl[c] - (0.1 if isnew else 0.0) + float(x)
    for r in rows:
        r["Rg"] = r["R"] + rng.uniform(0.03, 0.12)
        r["path"] = str(rng.choice(["TARGET", "STOP_FAST", "STOP_REACT", "STOP_SLOW", "TIMEOUT"]))
        r["sh_fills"] = int(rng.integers(0, 6)) if rng.random() < 0.3 else int(rng.integers(1, 6))
        r["sh"] = -0.2 + rng.normal(0, 0.15)
        r["r40"] = int(rng.random() < 0.15)
        no_tick = kind == "boo" and not r["new"] and r["year"] == "2026" and r["side"] == "SELL"
        r["tick"] = (r["R"] + rng.normal(0, 0.05)) if (r["year"] == "2026" and rng.random() < 0.7 and not no_tick) else None
    # ghi file
    rank = lambda z: -TF_RANK[z["tf"]]
    frows = []
    for r in rows:
        zl = list(r["zl"])
        order = [zl[i] for i in rng.permutation(len(zl))]             # thứ tự cố ý xáo: script phải tự chọn vùng chính
        fresh = int(rng.random() < 0.1) if r["new"] else 0
        frows.append({"setup_id": r["sid"], "side": r["side"], "B": r["B"], "T": ft(r["T"]), "ready_at": ft(r["ready"]),
                      "year": r["year"], "fresh_after_T": r["fresh_after_T"], "in_base": r["in_base"],
                      "new": int(r["new"]), "zone_flag": int(bool(zl)), "n_zones": len(zl),
                      "zone_tfs": ",".join(sorted({z["tf"] for z in zl}, key=lambda t: -TF_RANK[t])),
                      "top_tf": min(zl, key=rank)["tf"] if zl else "",
                      "zone_ids": ",".join(z["zone_id"] for z in order), "zone_keys": ",".join(z["zone_key"] for z in order),
                      "engulf_types": ",".join(z["engulf_type"] for z in order),
                      "hsl_counts": ",".join(str(z["hsl_count"]) for z in order), "fresh_at_ready": fresh,
                      "n_fresh": fresh, "sunday_zone": int(any(z["sunday_m3_m1"] for z in zl)),
                      "r40_nested_htf": r["r40"]})
    frows = [frows[i] for i in rng.permutation(len(frows))]
    _wcsv(P.flags, ";".join(FLAG_COLS), frows)
    _wcsv(P.zones, ";".join(ZONE_COLS), sorted(zones.values(), key=lambda z: (z["m_open"], z["side"], z["tf"])))
    P.spec.write_bytes((ROOT / REL["spec"]).read_bytes())
    if kind != "insuff":                                              # ca thiếu mẫu: KHÔNG có file kết quả
        cands = [{"setup_id": r["sid"], "tf": "M15", "side": r["side"], "A": f"{float(r['B']) + 5:.3f}", "B": r["B"],
                  "ready_at": ft(r["ready"]), "fresh_after_T": r["fresh_after_T"], "T": ft(r["T"]), "year": r["year"],
                  "through": r["thr"], "result_R": f"{r['R']:.6f}"} for r in rows]
        cands += [{"setup_id": f"M30|BUY|x{i}", "tf": "M30", "side": "BUY", "B": "1.000", "ready_at": ft(FX_END),
                   "fresh_after_T": "0", "T": ft(FX_END), "year": "2023", "through": 0, "result_R": "9.0"} for i in range(8)]
        _wcsv(P.cands, H_CANDS, cands)
        tr = [{"setup_id": r["sid"], "variant": "V0", "status": "entry", "side": r["side"], "year": r["year"],
               "R": f"{r['R']:.6f}", "Rg": f"{r['Rg']:.6f}"} for r in rows]
        tr += [{"setup_id": r["sid"], "variant": "V1", "status": "entry", "R": "5.0", "Rg": "5.0"} for r in rows[::7]]
        _wcsv(P.trades, H_TRADES, tr)
        _wcsv(P.joined, H_JOINED, [{"setup_id": r["sid"], "tf": "M15", "post_path": r["path"]} for r in rows])
        _wcsv(P.ctl, H_CTL, [{"setup_id": r["sid"], "year": r["year"], "side": r["side"], "sh_fills": r["sh_fills"],
                              "sh_R_mean": f"{r['sh']:.6f}" if r["sh_fills"] > 0 else ""}
                             for i, r in enumerate(rows) if i % 20 != 3])
        tm, tk = [], []
        for i, r in enumerate(rows):
            if r["tick"] is not None:
                tm.append({"id": f"k{i}", "setup_id": r["sid"], "year": r["year"]})
                tk.append({"id": f"k{i}", "status": str(rng.choice(["target", "stop", "timeout"])),
                           "tick_r": f"{r['tick']:.6f}"})
            elif r["year"] == "2026" and i % 5 == 0:                   # dòng tick không khớp lệnh: phải bị bỏ
                tm.append({"id": f"k{i}", "setup_id": r["sid"], "year": r["year"]})
                tk.append({"id": f"k{i}", "status": "nofill", "tick_r": "7.0"})
        _wcsv(P.tmap, H_TMAP, tm)
        _wcsv(P.tick, H_TICK, tk)
        _wcsv(P.r40, H_R40, [{"setup_id": r["sid"], "side": r["side"], "T": ft(r["T"]), "year": r["year"],
                              "fresh_after_T": r["fresh_after_T"], "nested_htf": r["r40"]} for r in rows])
    fx_lock(root)


def fx_lock(root: Path, override: dict | None = None) -> None:
    P = Paths(root)
    h = {**current_hashes(P), **(override or {})}
    P.lock.write_text("R411 vòng 41 - KHÓA GIẢ cho tự kiểm (không phải khóa thật)\n"
                      + "".join(f"{k}={v}\n" for k, v in h.items()) + "chữ tự do = không phải khóa\n", encoding="utf-8")


def fx_run(root: Path) -> tuple:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
    p = subprocess.run([sys.executable, "-B", str(SCRIPT), "--root-fixture", str(root)], capture_output=True,
                       text=True, encoding="utf-8", env=env)
    nj = Paths(root).outd / "numbers.json"
    return p.returncode, p.stdout + p.stderr, (json.loads(nj.read_text(encoding="utf-8")) if nj.exists() else None)


def selftest() -> int:
    assert FIX.name == "eval_fixture" and FIX.parent == ROOT / R41
    real_eval_before = (ROOT / REL["outd"]).exists()
    if FIX.exists():
        shutil.rmtree(FIX)
    FIX.mkdir(parents=True)
    res = []

    def check(name, ok, detail=""):
        res.append((name, bool(ok), detail))
        print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")

    # U1: Δ* tính tay. Ô 0: NEW [1, 3], REST [1]; ô 1: NEW [0], REST [-1, 1, 2]; ô 2: NEW [5], REST rỗng.
    x = np.array([1, 3, 1, 0, -1, 1, 2, 5], float)
    cell = np.array([0, 0, 0, 1, 1, 1, 1, 2])
    a = np.array([1, 1, 0, 1, 0, 0, 0, 1], bool)
    b = ~a
    one = np.ones((1, len(x)))
    s = (*cell_sums(one, x, a, cell), *cell_sums(one, x, b, cell))
    d01, bo01 = strat_point(*s, [0, 1])
    d012, bo012 = strat_point(*s, [0, 1, 2])
    d2, bo2 = strat_point(*s, [2])
    raw = raw_diff(x, a, b, cell, [0, 1])
    check("U1 Δ* tính tay = 4/9", abs(d01 - 4 / 9) < 1e-12 and bo01 == [], f"Δ*={d01:.6f}")
    check("U1 chênh thô = 7/12", abs(raw - 7 / 12) < 1e-12, f"thô={raw:.6f}")
    check("U1 BỎ_Ô: ô REST rỗng bị bỏ, chia lại trọng số", abs(d012 - 4 / 9) < 1e-12 and bo012 == [2], f"{d012:.6f} {bo012}")
    check("U1 bỏ hết ô -> không xác định", d2 is None and bo2 == [2] and not gt(d2, 0) and not ge(d2, 0))
    W1 = np.ones((3, len(x)))
    db, dr = strat_boot(*cell_sums(W1, x, a, cell), *cell_sums(W1, x, b, cell), [0, 1])
    db2, dr2 = strat_boot(*cell_sums(W1, x, a, cell), *cell_sums(W1, x, b, cell), [0, 1, 2])
    check("U2 Δ* bootstrap trọng số 1 = Δ* điểm; ô REST = 0 -> bỏ lần lặp",
          np.allclose(db, 4 / 9) and dr == 0 and len(db2) == 0 and dr2 == 3)
    # U3: bootstrap tất định
    rng = np.random.default_rng(5)
    days = rng.integers(19000, 19400, 600)
    xx = rng.normal(size=600)
    nw = rng.random(600) < 0.3
    cc = rng.integers(0, 8, 600)
    pr = [f"z{int(i) % 37}" if m else None for i, m in zip(rng.integers(0, 999, 600), nw)]
    W_a, W_b = day_weights(days), day_weights(days)
    ci_a = ci95(strat_boot(*cell_sums(W_a, xx, nw, cc), *cell_sums(W_a, xx, ~nw, cc), range(8))[0])
    ci_b = ci95(strat_boot(*cell_sums(W_b, xx, nw, cc), *cell_sums(W_b, xx, ~nw, cc), range(8))[0])
    Z_a, Z_b = zone_weights(pr, nw, ~nw, days)[0], zone_weights(pr, nw, ~nw, days)[0]
    Z_c = zone_weights(pr, nw, ~nw, days, seed=4142)[0]
    check("U3 bootstrap ngày tất định (cùng seed cùng KTC)", np.array_equal(W_a, W_b) and ci_a == ci_b, f"KTC {ci_a}")
    check("U3 bootstrap vùng tất định; seed khác thì khác", np.array_equal(Z_a, Z_b) and not np.array_equal(Z_a, Z_c))
    # U4: câu kết luận lấy được từ phần khóa của đặc tả thật
    cs = conclusions((ROOT / REL["spec"]).read_bytes())
    check("U4 câu kết luận mục 8 đọc được nguyên văn",
          cs["FAIL"][0].startswith("Vùng Engulf BASIC") and "không tạo lợi thế" in cs["FAIL"][0]
          and "hứa hẹn" in cs["PROMISING_BUT_NOT_PROVEN"][0] and "đạt PASS" in cs["PASS"][0]
          and cs["FAIL"][1].startswith("Dừng."), "")
    # Ca 1-5, 8, 9 trên dữ liệu giả
    def safe(f):
        try:
            return bool(f())
        except Exception:                                             # thiếu số / thiếu file -> ca không đạt
            return False

    def g(M, *path):
        try:
            for p in path:
                M = M[p]
            return f"{M:+.4f}" if isinstance(M, float) else str(M)
        except Exception:
            return "?"

    ok_ = lambda M, k: M["criteria"][k]["ok"]
    for kind in ("pos", "null", "onezone", "mix", "boo", "insuff"):
        fx_build(FIX / kind, kind)
    rc, out, M = fx_run(FIX / "pos")
    check("C1 hiệu ứng dương mạnh -> PASS", safe(lambda: rc == 0 and M["verdict"] == "PASS"),
          f"rc={rc} verdict={g(M, 'verdict')} D*={g(M, 'delta', 'R|ALL|ALL', 'strat')} "
          f"CI_lo={g(M, 'delta', 'R|ALL|ALL', 'ci', 0)} CI_lo_zone={g(M, 'zone_boot', 'ci', 0)} {'' if M else out[-800:]}")
    rc, out, M = fx_run(FIX / "null")
    check("C2 không hiệu ứng -> FAIL", safe(lambda: rc == 0 and M["verdict"] == "FAIL"),
          f"rc={rc} verdict={g(M, 'verdict')} D*={g(M, 'delta', 'R|ALL|ALL', 'strat')} "
          f"Không đạt: {[k for k, c in (M or {}).get('criteria', {}).items() if not c['ok']]}")
    rc, out, M = fx_run(FIX / "onezone")
    check("C3 lợi thế dồn vào một vùng -> P7 và Q9 không đạt, không PASS/PROMISING",
          safe(lambda: rc == 0 and not ok_(M, "P7") and not ok_(M, "Q9") and M["verdict"] == "FAIL"),
          f"rc={rc} L={g(M, 'zones', 'L')} D*={g(M, 'delta', 'R|ALL|ALL', 'strat')} "
          f"CI_lo(ngày)={g(M, 'delta', 'R|ALL|ALL', 'ci', 0)} CI_lo_zone={g(M, 'zone_boot', 'ci', 0)} "
          f"D*⁻={g(M, 'zones', 'D_minus')} verdict={g(M, 'verdict')}")
    rc, out, M = fx_run(FIX / "mix")
    check("C4 chỉ do cơ cấu năm × chiều: thô > 0, Δ* ≤ 0 -> Q1, P3 không đạt",
          safe(lambda: rc == 0 and M["delta"]["R|ALL|ALL"]["raw"] > 0 and M["delta"]["R|ALL|ALL"]["strat"] <= 0
               and not ok_(M, "Q1") and not ok_(M, "P3") and M["verdict"] == "FAIL"),
          f"rc={rc} thô={g(M, 'delta', 'R|ALL|ALL', 'raw')} Δ*={g(M, 'delta', 'R|ALL|ALL', 'strat')} verdict={g(M, 'verdict')}")
    rc, out, M = fx_run(FIX / "boo")

    def boo_ok():
        t, dl = M["tab"], M["delta"]
        e25 = t["NEW|BUY|2025"]["R"] - t["REST|BUY|2025"]["R"]
        etk = t["NEW|BUY|2026"]["tick"] - t["REST|BUY|2026"]["tick"]
        md = (Paths(FIX / "boo").outd / "tables.md").read_text(encoding="utf-8")
        return (rc == 0 and dl["R|ALL|2025"]["bo_o"] == ["2025 SELL"] and abs(dl["R|ALL|2025"]["strat"] - e25) < 1e-9
                and dl["R|SELL|2025"]["strat"] is None and dl["tick|ALL|2026"]["bo_o"] == ["2026 SELL"]
                and abs(dl["tick|ALL|2026"]["strat"] - etk) < 1e-9 and "BỎ_Ô 2025 SELL" in md
                and dl["R|ALL|ALL"]["ci_drops"] > 0 and "không xác định" in md)
    check("C5 BỎ_Ô: ô REST rỗng bị bỏ, chia lại trọng số, ghi BỎ_Ô; bỏ hết ô -> không xác định", safe(boo_ok),
          f"rc={rc} D*(ALL,2025)={g(M, 'delta', 'R|ALL|2025', 'strat')} BỎ_Ô={g(M, 'delta', 'R|ALL|2025', 'bo_o')}; "
          f"D*(SELL,2025)={g(M, 'delta', 'R|SELL|2025', 'strat')}; ΔTK*={g(M, 'delta', 'tick|ALL|2026', 'strat')} "
          f"BỎ_Ô={g(M, 'delta', 'tick|ALL|2026', 'bo_o')}; lần bỏ KTC D*(ALL,ALL)={g(M, 'delta', 'R|ALL|ALL', 'ci_drops')}; "
          f"verdict={g(M, 'verdict')} {'' if M else out[-800:]}")
    rc, out, M = fx_run(FIX / "insuff")
    check("C8 thiếu mẫu -> INSUFFICIENT_SAMPLE, không mở file kết quả (file kết quả không tồn tại)",
          safe(lambda: rc == 0 and M["verdict"] == "INSUFFICIENT_SAMPLE" and not Paths(FIX / "insuff").cands.exists()),
          f"rc={rc} {'' if M else out[-800:]}")
    # C6: lệch khóa -> thoát 2
    lk = FIX / "lock"
    fx_build(lk, "pos")
    P = Paths(lk)
    keep = {k: getattr(P, k).read_bytes() for k in ("flags", "zones", "spec", "lock")}

    def restore():
        for k, v in keep.items():
            getattr(P, k).write_bytes(v)

    muts = {"cờ đổi 1 byte": lambda: P.flags.write_bytes(keep["flags"] + b"\n"),
            "vùng đổi 1 byte": lambda: P.zones.write_bytes(keep["zones"] + b"\n"),
            "phần khóa của đặc tả đổi": lambda: P.spec.write_bytes(keep["spec"].replace(
                LOCK_BEGIN.encode(), LOCK_BEGIN.encode() + b" ", 1)),
            "mã băm script trong khóa sai": lambda: fx_lock(lk, {"evaluate_sha256": "0" * 64}),
            "thiếu file khóa": lambda: P.lock.unlink()}
    for name, f in muts.items():
        restore()
        f()
        rc, out, _ = fx_run(lk)
        check(f"C6 lệch khóa ({name}) -> LOCK MISMATCH, thoát 2", rc == 2 and "LOCK MISMATCH" in out
              and not P.outd.exists(), f"rc={rc}")
    restore()
    sp = keep["spec"].replace("## 9. Rủi ro còn mở".encode(), "## 9. Rủi ro còn mở (sửa ngoài khóa)".encode(), 1)
    P.spec.write_bytes(sp)
    P.outd.mkdir(parents=True)
    rc, out, _ = fx_run(lk)
    check("C6 sửa NGOÀI phần khóa: khóa vẫn khớp (dừng ở bước chạy-một-lần, thoát 3)", rc == 3 and sp != keep["spec"], f"rc={rc}")
    shutil.rmtree(P.outd)
    restore()
    # C7: chạy lại -> từ chối; C9: tất định đầu-cuối
    before = (Paths(FIX / "pos").outd / "numbers.json").read_bytes()
    rc, out, _ = fx_run(FIX / "pos")
    check("C7 chạy lần hai -> từ chối (thoát 3), không ghi đè",
          rc == 3 and (Paths(FIX / "pos").outd / "numbers.json").read_bytes() == before, f"rc={rc}")
    fx_build(FIX / "pos_b", "pos")
    rc, out, _ = fx_run(FIX / "pos_b")
    check("C9 tất định: cùng dữ liệu giả -> numbers.json giống từng byte",
          rc == 0 and (Paths(FIX / "pos_b").outd / "numbers.json").read_bytes() == before, f"rc={rc}")
    check("Không tạo eval/ thật", (ROOT / REL["outd"]).exists() == real_eval_before)
    n_ok = sum(r[1] for r in res)
    lines = [f"{'PASS' if o else 'FAIL'}  {n}  {d}" for n, o, d in res]
    lines.append(f"Tổng: {n_ok}/{len(res)} PASS. Script sha256 {sha_hex(SCRIPT.read_bytes())}")
    (FIX / "selftest_results.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(lines[-1])
    return 0 if n_ok == len(res) else 1


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(description="R411 vòng 41: đánh giá vùng Engulf theo giao thức đã khóa")
    ap.add_argument("--root-fixture", metavar="DIR", help="đổi mọi đầu vào/đầu ra sang DIR (cùng tên tương đối)")
    ap.add_argument("--selftest", action="store_true", help="tự kiểm trên dữ liệu giả trong eval_fixture/")
    ap.add_argument("--hashes", action="store_true", help="in 4 mã băm để ghi definition_lock.txt (không đọc kết quả)")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    P = Paths(Path(a.root_fixture).resolve() if a.root_fixture else None)
    if a.hashes:
        for k, v in current_hashes(P).items():
            print(f"{k}={v}")
        return 0
    return run(P)


if __name__ == "__main__":
    sys.exit(main())
