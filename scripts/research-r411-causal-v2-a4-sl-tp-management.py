#!/usr/bin/env python3
"""R411 causal-v2 A4: stop / target / horizon sensitivity of the M15 route (ANALYSIS ONLY).

Not an optimisation and not a recommendation to change any SPEC parameter.
Re-simulates on M1 the M15 candidates of run1/candidates.csv (CB core and all CB-graded M15 candidates) with
the same fill / cost / ordering rules as research-r411-causal-v2-route.py:
  fill BUY = B + spread(m) (Ask), SELL = B (Bid); in minute m only the stop counts; from m+1 loss before win;
  BUY uses Bid high/low, SELL uses high/low + that minute's spread; timeout = last minute with open < T + H,
  exit at its close (+spread for SELL); SL/TP fill exactly at the level (no gap slippage).
Stops: k x ATR5[i-1] (k = 0.6/0.8/1.0/1.2/1.5) and structural = beyond the far edge of the matched FRESH
structural zone (SWING_/CLUSTER_, role == side, listed in zones_cb) + max(spread(m), 0.05*ATR5[i-1]);
BUY SL = min(bottom, B) - buf, SELL SL = max(top, B) + buf. STRUCT = tightest such zone, STRUCT_WIDE = widest.
All stop inputs are known at T (zone visible at T, spread of minute m, ATR of the last closed M5 bar).
Targets: 1R/1.5R/2R/3R/hold (no target, exit at timeout). Horizons: 60/120/240/480 min.
Self-check: stop 1.0 ATR, target 2R, 240 min must reproduce result_R/exit_kind/t_exit/mfe_R/mae_R of
candidates.csv for every M15 candidate.

Usage: python -B scripts/research-r411-causal-v2-a4-sl-tp-management.py [--run DIR] [--export DIR]
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import math
import sys
import time as _time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("r411_causal_v2_route",
                                               ROOT / "scripts" / "research-r411-causal-v2-route.py")
RT = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = RT
_spec.loader.exec_module(RT)

ATR_STOPS = (0.6, 0.8, 1.0, 1.2, 1.5)
STOP_NAMES = tuple(f"{k:.1f}ATR" for k in ATR_STOPS) + ("STRUCT", "STRUCT_WIDE")
TARGETS = (1.0, 1.5, 2.0, 3.0, None)          # None = hold to timeout
HORIZONS = (60, 120, 240, 480)
HMAX = max(HORIZONS)
YEARS = RT.YEARS
BUF_ATR = 0.05
BIG = 1 << 30


def tname(t):
    return "hold" if t is None else f"{t:g}R"


# ---------------------------------------------------------------- data
def load_zone_edges(export: Path, need: set[str]) -> dict[str, tuple[float, float]]:
    out = {}
    with open(export / "zones.csv", "r", encoding="utf-8-sig", newline="") as f:
        head = f.readline().strip().split(";")
        ix = {k: i for i, k in enumerate(head)}
        for line in f:
            p = line.rstrip("\r\n").split(";")
            if p[0] in need:
                out[p[0]] = (float(p[ix["bottom"]]), float(p[ix["top"]]))
    return out


def build_trades(rows, m1, m5, export: Path):
    need = set()
    for r in rows:
        for it in filter(None, r["zones_cb"].split("+")):
            need.add(it.rsplit(":", 1)[0])
    edges = load_zone_edges(export, need)
    trs = []
    for r in rows:
        assert r["T"] and r["atr_prev"], r["setup_id"]
        T = RT.pt(r["T"])
        m = int(np.searchsorted(m1.t, T))
        assert m1.t[m] == T
        side = 1 if r["side"] == "BUY" else -1
        B = float(r["B"])
        b5 = T - T % 300
        i = int(np.searchsorted(m5.t, b5))
        assert m5.t[i] == b5 and m5.ct[i - 1] <= T
        atr = float(m5.atr[i - 1])
        assert abs(atr - float(r["atr_prev"])) <= 5e-7, r["setup_id"]
        e = int(np.searchsorted(m1.t, T + HMAX * 60, side="left"))
        nH = {H: int(np.searchsorted(m1.t, T + H * 60, side="left")) - m for H in HORIZONS}
        sp = float(m1.sp[m])
        fill = B + sp if side > 0 else B
        assert abs(fill - float(r["fill"])) < 6e-4
        tr = {"sid": r["setup_id"], "year": int(r["year"]), "T": T, "m": m, "e": e, "nH": nH, "side": side, "B": B,
              "atr": atr, "sp": sp, "fill": fill, "core": r["core_cb"] == "1", "graded": r["grade_cb"] == "1",
              "through": int(r["through"]), "row": r}
        # structural stop from the matched fresh structural zones (role == side is guaranteed by zones_cb)
        buf = max(sp, BUF_ATR * atr)
        sls, tfs = [], []
        for it in filter(None, r["zones_cb"].split("+")):
            zid, flag = it.rsplit(":", 1)
            fam = zid.split("|")[1]
            if fam not in RT.STRUCT_FAM or not flag.startswith("F"):
                continue
            bot, top = edges[zid]
            sls.append(min(bot, B) - buf if side > 0 else max(top, B) + buf)
            tfs.append((zid.split("|")[0], (bot > B) if side > 0 else (top < B)))
        if sls:
            dists = [side * (fill - s) for s in sls]
            k_t, k_w = int(np.argmin(dists)), int(np.argmax(dists))
            tr["d_STRUCT"], tr["d_STRUCT_WIDE"] = dists[k_t], dists[k_w]
            tr["struct_tf"], tr["struct_beyond"] = tfs[k_t]
            tr["n_fresh_struct"] = len(sls)
        elif tr["graded"]:
            raise AssertionError(f"graded without fresh structural zone: {r['setup_id']}")
        trs.append(tr)
    return trs


def path(m1, tr, gross=False):
    """Window minutes m..e-1 (open < T + HMAX). Returns fill, adverse key, favourable key, exit prices, lo, hi.
    adverse key: first stop index = searchsorted(akey, -side*sl); favourable key (from index 1):
    first target index = 1 + searchsorted(fkey, side*tp)."""
    m, e, side = tr["m"], tr["e"], tr["side"]
    l, h, c = m1.l[m:e], m1.h[m:e], m1.c[m:e]
    if side > 0:
        fill = tr["B"] + (0.0 if gross else float(m1.sp[m]))
        lo, hi, px = l, h, c
        adv = np.minimum.accumulate(lo)
        fav = np.maximum.accumulate(hi[1:])
    else:
        fill = tr["B"]
        if gross:
            lo, hi, px = l, h, c
        else:
            sp = m1.sp[m:e]
            lo, hi, px = l + sp, h + sp, c + sp
        adv = np.maximum.accumulate(hi)
        fav = np.minimum.accumulate(lo[1:])
    return {"fill": fill, "akey": -side * adv, "fkey": side * fav, "adv": adv, "fav": fav, "px": px,
            "lo": lo, "hi": hi}


def first_hits(tr, P, d, t_R):
    side, fill = tr["side"], P["fill"]
    sl = fill - side * d
    s = int(np.searchsorted(P["akey"], -side * sl, side="left"))
    if t_R is None:
        w = BIG
    else:
        tp = fill + side * t_R * d
        w = 1 + int(np.searchsorted(P["fkey"], side * tp, side="left"))
    return s, w, sl


def resolve(tr, P, d, t_R, s, w, nH):
    """-> (R, kind, q) with q = window index of the exit minute."""
    if s < nH and s <= w:
        return -1.0, "SL", s
    if w < nH:
        return float(t_R), "TP", w
    q = nH - 1
    return float(tr["side"] * (P["px"][q] - P["fill"]) / d), "TIMEOUT", q


def mfe_mae(tr, P, d, kind, q):
    """route convention: MFE excludes the entry minute and the stop minute; MAE includes both."""
    side, fill = tr["side"], P["fill"]
    upto = q - 1 if kind == "SL" else q          # favourable over window indices 1..upto
    mfe = float(side * (P["fav"][upto - 1] - fill) / d) if upto >= 1 else 0.0
    mae = float(side * (fill - P["adv"][q]) / d)
    return mfe, mae


# ---------------------------------------------------------------- stats / formatting
def maxdd(vals) -> float:
    eq = peak = dd = 0.0
    for v in vals:
        eq += v
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return dd


def st(res):
    """res: list of (R, kind) in T order."""
    n = len(res)
    if not n:
        return {"n": 0}
    R = np.array([x[0] for x in res])
    k = [x[1] for x in res]
    return {"n": n, "avg": float(R.mean()), "se": float(R.std(ddof=1) / math.sqrt(n)) if n > 1 else float("nan"),
            "win": 100.0 * float((R > 0).mean()), "tp": 100.0 * k.count("TP") / n, "sl": 100.0 * k.count("SL") / n,
            "to": 100.0 * k.count("TIMEOUT") / n, "sum": float(R.sum()), "dd": maxdd(R.tolist())}


def f3(x):
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:+.3f}"


def mdtable(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(str(x) for x in r) + " |" for r in rows]
    return out


def q(a, p):
    return float(np.percentile(a, p)) if len(a) else float("nan")


# ---------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default=str(RT.DEFAULT_OUT))
    ap.add_argument("--export", default=str(RT.DEFAULT_EXPORT))
    ap.add_argument("--common", default=str(RT.COMMON))
    a = ap.parse_args(argv)
    run, export = Path(a.run), Path(a.export)
    t0 = _time.time()
    L = []

    def log(s=""):
        print(s, flush=True)

    m1 = RT.load_m1(Path(a.common))
    m5 = RT.build_m5(m1)
    with open(run / "candidates.csv", "r", encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f, delimiter=";") if r["tf"] == "M15"]
    trs = build_trades(rows, m1, m5, export)
    log(f"loaded M1={m1.n} M5={m5.n} M15 candidates={len(trs)} ({_time.time() - t0:.1f}s)")

    # ---- self-check against the route output (all M15 candidates)
    bad = []
    for tr in trs:
        P = path(m1, tr)
        s, w, _ = first_hits(tr, P, tr["atr"], 2.0)
        R, kind, qq = resolve(tr, P, tr["atr"], 2.0, s, w, tr["nH"][240])
        mfe, mae = mfe_mae(tr, P, tr["atr"], kind, qq)
        r = tr["row"]
        got = (f"{R:.6f}", kind, RT.ft(int(m1.t[tr["m"] + qq])), f"{mfe:.6f}", f"{mae:.6f}")
        exp = (r["result_R"], r["exit_kind"], r["t_exit"], r["mfe_R"], r["mae_R"])
        if got != exp:
            bad.append((tr["sid"], got, exp))
    log(f"self-check 1.0ATR/2R/240: {len(trs) - len(bad)}/{len(trs)} identical")
    for b in bad[:10]:
        log(f"  MISMATCH {b}")
    selfcheck = (len(trs) - len(bad), len(trs))

    samples = {"CORE": [t for t in trs if t["core"]], "GRADED": [t for t in trs if t["graded"]]}
    G = [t for t in trs if t["graded"]]
    # ---- grid: results[(stop, target, H)][sid] = (R, kind, q, d)
    res: dict = {}
    gross: dict = {}
    extra: dict = {}          # per-trade extras at the benchmark and 1.5 ATR / STRUCT with 2R 240
    for tr in G:
        P = path(m1, tr)
        PG = path(m1, tr, gross=True)
        for sn in STOP_NAMES:
            d = tr["d_" + sn] if sn.startswith("STRUCT") else float(sn[:-3]) * tr["atr"]
            for t_R in TARGETS:
                s, w, sl = first_hits(tr, P, d, t_R)
                for H in HORIZONS:
                    R, kind, qq = resolve(tr, P, d, t_R, s, w, tr["nH"][H])
                    res.setdefault((sn, t_R, H), {})[tr["sid"]] = (R, kind, qq, d)
                    if H == 240 and t_R == 2.0 and sn in ("1.0ATR", "1.5ATR", "STRUCT", "0.6ATR"):
                        mfe, mae = mfe_mae(tr, P, d, kind, qq)
                        nh = tr["nH"][240]
                        up_incl = mfe
                        if kind == "SL" and qq >= 1:
                            up_incl = float(tr["side"] * (P["fav"][qq - 1] - P["fill"]) / d)
                        path_fav = float(tr["side"] * (P["fav"][nh - 2] - P["fill"]) / d) if nh >= 2 else 0.0
                        path_adv = float(tr["side"] * (P["fill"] - P["adv"][nh - 1]) / d)
                        gap = False
                        if kind == "SL" and qq >= 1:
                            k = tr["m"] + qq
                            op = m1.o[k] + (m1.sp[k] if tr["side"] < 0 else 0.0)
                            gap = bool(op <= sl) if tr["side"] > 0 else bool(op >= sl)
                        extra[(sn, tr["sid"])] = {"mfe": mfe, "mae": mae, "mfe_incl": up_incl, "path_fav": path_fav,
                                                  "path_adv": path_adv, "gap": gap,
                                                  "tmin": (int(m1.t[tr["m"] + qq]) - tr["T"]) / 60.0}
            # gross = zero spread: fill at B, SELL exits on Bid; the stop distance d is kept as in the net run
            for t_R in TARGETS:
                s, w, _ = first_hits(tr, PG, d, t_R)
                R, kind, qq = resolve(tr, PG, d, t_R, s, w, tr["nH"][240])
                gross.setdefault((sn, t_R), {})[tr["sid"]] = (R, kind, qq, d)
    log(f"grid done: {len(res)} configs x {len(G)} graded trades ({_time.time() - t0:.1f}s)")

    def rows_of(sample, store, key, year=None):
        return [store[key][t["sid"]][:2] for t in samples[sample] if year is None or t["year"] == year]

    # ---- grid CSV
    grid_path = run / "A4-grid.csv"
    with open(grid_path, "w", encoding="utf-8", newline="") as f:
        wr = csv.writer(f, delimiter=";")
        wr.writerow(["sample", "stop", "target", "horizon_min", "year", "n", "avgR", "se", "win_pct", "tp_pct",
                     "sl_pct", "to_pct", "sumR", "maxdd_R"])
        for sample in samples:
            for key in res:
                for y in YEARS + (None,):
                    s_ = st(rows_of(sample, res, key, y))
                    wr.writerow([sample, key[0], tname(key[1]), key[2], y or "ALL", s_["n"], f"{s_['avg']:.4f}",
                                 f"{s_['se']:.4f}", f"{s_['win']:.1f}", f"{s_['tp']:.1f}", f"{s_['sl']:.1f}",
                                 f"{s_['to']:.1f}", f"{s_['sum']:.2f}", f"{s_['dd']:.2f}"])

    nyear = {s: {y: sum(1 for t in samples[s] if t["year"] == y) for y in YEARS} for s in samples}

    def grid_table(sample, keys, label_fn, store=res):
        head = ["stop", "target", "horizon"] + [f"{y} (n={nyear[sample][y]})" for y in YEARS] + \
               ["ALL avgR", "SE", "win%", "TP/SL/TO %", "sumR", "maxDD R"]
        out = []
        for key in keys:
            ys = [f3(st(rows_of(sample, store, key, y))["avg"]) for y in YEARS]
            a_ = st(rows_of(sample, store, key))
            out.append(label_fn(key) + ys + [f3(a_["avg"]), f"{a_['se']:.3f}", f"{a_['win']:.1f}",
                                             f"{a_['tp']:.0f}/{a_['sl']:.0f}/{a_['to']:.0f}", f"{a_['sum']:+.1f}",
                                             f"{a_['dd']:.1f}"])
        return mdtable(head, out)

    lab3 = lambda k: [k[0], tname(k[1]), f"{k[2]}m"]
    K_stop_tgt = [(sn, t_R, 240) for sn in STOP_NAMES for t_R in TARGETS]
    K_h_atr = [("1.0ATR", t_R, H) for t_R in TARGETS for H in HORIZONS]
    K_h_st = [("STRUCT", t_R, H) for t_R in TARGETS for H in HORIZONS]

    # ---- report
    L += ["# R411 causal-v2 A4 - stop / target / management sensitivity (ANALYSIS ONLY)", "",
          "**None of the variants below is a recommendation to change any SPEC parameter.** This is a description "
          "of how the causal-v2 M15 candidates behave after entry, to find causes. The candidate set, grades, gates, "
          "dedup and risk-governor scale are those of `run1/candidates.csv` and do not depend on SL/TP "
          "(dedup uses kept entry times; the governor uses `through`), so only the exit changes. With ~140 "
          "stop/target/horizon cells, the best cell is expected to look better than it is by chance alone "
          "(multiple comparisons); read the SE column.", "",
          "<!-- FINDINGS -->", "",
          "## Method", "",
          "- Script: `scripts/research-r411-causal-v2-a4-sl-tp-management.py` (new file; imports the M1 loader, M5 "
          "builder and research ATR from `research-r411-causal-v2-route.py`, reads `run1/candidates.csv` and "
          "`m1_parity_v2/zones.csv`).",
          "- Command: `python -B scripts/research-r411-causal-v2-a4-sl-tp-management.py` "
          f"(runtime {{RUNTIME}} s). Full grid: `run1/A4-grid.csv` (sample x stop x target x horizon x year).",
          "- Same exit rules as the route: fill BUY = B + spread(m) (Ask), SELL = B (Bid); minute m: stop only; "
          "from m+1 loss before win in the same minute; BUY uses Bid high/low, SELL high/low + that minute's spread; "
          "timeout = last M1 with open < T + horizon, exit at its close (+spread for SELL); SL/TP fill exactly at "
          "the level.",
          "- Stops: k x ATR5[i-1] (last closed M5 bar). STRUCT = beyond the far edge of the matched fresh structural "
          "zone (SWING_/CLUSTER_, role == side, from `zones_cb`) + max(spread(m), 0.05 x ATR5[i-1]); BUY SL = "
          "min(bottom, B) - buf, SELL SL = max(top, B) + buf; if several fresh structural zones match, STRUCT uses "
          "the tightest and STRUCT_WIDE the widest. All inputs known at T. R = the trade's own stop distance.",
          "- Targets 1R/1.5R/2R/3R or `hold` (no target, exit at horizon). Horizons 60/120/240/480 min (clock time).",
          f"- Samples: CORE = M15 CB core (`core_cb=1`, n={len(samples['CORE'])}); GRADED = all CB-graded M15 "
          f"candidates before approach/burst/roadblock/dedup (`grade_cb=1`, n={len(samples['GRADED'])}, trades "
          "overlap, maxDD is only indicative). 2026 = Jan-Sep.",
          f"- Self-check: stop 1.0 ATR / 2R / 240 min reproduces result_R, exit_kind, t_exit, mfe_R, mae_R of "
          f"`candidates.csv` for **{selfcheck[0]}/{selfcheck[1]}** M15 candidates (string-identical at the file's "
          "precision).", ""]

    L += ["## 0. Sign check over the whole grid (7 stops x 5 targets x 4 horizons = 140 cells per sample)", ""]
    head = ["sample", "ALL-year cells > 0", "per-year cells > 0", "positive per-year cells (avgR, SE)",
            "least negative ALL cells (avgR, SE)"]
    out = []
    for sample in samples:
        pos, allpos, best = [], 0, []
        for key in res:
            for y in YEARS:
                s_ = st(rows_of(sample, res, key, y))
                if s_["avg"] > 0:
                    pos.append(f"{key[0]}/{tname(key[1])}/{key[2]}m {y}: {s_['avg']:+.3f} ({s_['se']:.3f})")
            s_ = st(rows_of(sample, res, key))
            allpos += s_["avg"] > 0
            best.append((s_["avg"], s_["se"], key))
        best.sort(key=lambda x: -x[0])
        out.append([sample, f"{allpos}/{len(res)}", f"{len(pos)}/{len(res) * len(YEARS)}", "; ".join(pos) or "none",
                    "; ".join(f"{k[0]}/{tname(k[1])}/{k[2]}m {a_:+.3f} ({s_:.3f})" for a_, s_, k in best[:3])])
    L += mdtable(head, out) + [""]

    L += ["## 1. Stop x target, horizon 240 min - CORE (avg R per trade, own-stop R)", ""]
    L += grid_table("CORE", K_stop_tgt, lab3) + [""]
    L += ["## 2. Stop x target, horizon 240 min - GRADED (all graded M15 candidates)", ""]
    L += grid_table("GRADED", K_stop_tgt, lab3) + [""]
    L += ["## 3. Horizon x target, stop 1.0 ATR - CORE", ""]
    L += grid_table("CORE", K_h_atr, lab3) + [""]
    L += ["## 4. Horizon x target, stop STRUCT - CORE", ""]
    L += grid_table("CORE", K_h_st, lab3) + [""]
    L += ["## 5. Horizon x target, stop 1.0 ATR - GRADED", ""]
    L += grid_table("GRADED", K_h_atr, lab3) + [""]

    # ---- spread decomposition
    L += ["## 6. Cost share: net vs zero-spread (gross) re-simulation, target 2R and hold, 240 min", "",
          "Gross = same path and same stop distance with spread set to 0 (fill at B, SELL exits on Bid). Diagnostic "
          "only; spread is a real cost. With no directional edge and no cost, the expected R of any fixed stop/target "
          "rule is ~0, so the gross column measures direction and the net-gross gap measures cost.", ""]
    for sample in samples:
        head = ["stop", "target"] + [f"{y} net / gross" for y in YEARS] + ["ALL net / gross", "ALL gross SE",
                                                                            "spread / stop mean (median)"]
        out = []
        for sn in STOP_NAMES:
            for t_R in (2.0, None):
                cells = []
                for y in YEARS + (None,):
                    a_n = st(rows_of(sample, res, (sn, t_R, 240), y))["avg"]
                    a_g = st(rows_of(sample, gross, (sn, t_R), y))["avg"]
                    cells.append(f"{f3(a_n)} / {f3(a_g)}")
                sr = np.array([t["sp"] / res[(sn, t_R, 240)][t["sid"]][3] for t in samples[sample]])
                out.append([sn, tname(t_R)] + cells + [f"{st(rows_of(sample, gross, (sn, t_R)))['se']:.3f}",
                                                       f"{sr.mean():.3f} ({np.median(sr):.3f})"])
        L += [f"### {sample}", ""] + mdtable(head, out) + [""]

    # ---- structural stop characteristics
    L += ["## 7. Structural stop characteristics (stop distance in ATR5[i-1] units)", ""]
    head = ["sample", "year", "n", "STRUCT p25 / median / p75", "share < 0.6 ATR", "share > 1.5 ATR",
            "share > 3 ATR", "STRUCT_WIDE median", "WIDE != STRUCT", "B beyond far edge", "stop zone TF M30/H1/H4/D1"]
    out = []
    for sample in samples:
        for y in YEARS + (None,):
            ts = [t for t in samples[sample] if y is None or t["year"] == y]
            dd_ = np.array([t["d_STRUCT"] / t["atr"] for t in ts])
            dw = np.array([t["d_STRUCT_WIDE"] / t["atr"] for t in ts])
            diff = sum(1 for t in ts if t["d_STRUCT_WIDE"] > t["d_STRUCT"] + 1e-9)
            bey = sum(1 for t in ts if t["struct_beyond"])
            tfc = {k: sum(1 for t in ts if t["struct_tf"] == k) for k in ("M30", "H1", "H4", "D1")}
            out.append([sample, y or "ALL", len(ts), f"{q(dd_, 25):.2f} / {q(dd_, 50):.2f} / {q(dd_, 75):.2f}",
                        f"{100 * (dd_ < 0.6).mean():.0f}%", f"{100 * (dd_ > 1.5).mean():.0f}%",
                        f"{100 * (dd_ > 3).mean():.0f}%", f"{q(dw, 50):.2f}", f"{100 * diff / len(ts):.0f}%",
                        f"{100 * bey / len(ts):.1f}%", "/".join(str(tfc[k]) for k in ("M30", "H1", "H4", "D1"))])
    L += mdtable(head, out) + [""]
    L += ["STRUCT outcome (2R, 240 min) split by where B sits relative to the stop zone's far edge. `beyond` = B is "
          "already past the far edge (matched only through the 0.08 x zone-ATR pad), so the stop collapses to "
          "B -/+ max(spread, 0.05 ATR) plus the entry spread.", ""]
    head = ["sample", "year", "inside n", "inside avgR", "inside median stop (ATR)", "beyond n", "beyond avgR",
            "beyond median stop (ATR)", "beyond: stopped in entry minute"]
    out = []
    for sample in samples:
        for y in YEARS + (None,):
            ts = [t for t in samples[sample] if y is None or t["year"] == y]
            cells = []
            for bey in (False, True):
                g = [t for t in ts if t["struct_beyond"] == bey]
                rr = [res[("STRUCT", 2.0, 240)][t["sid"]] for t in g]
                cells += [len(g), f3(st([r_[:2] for r_ in rr])["avg"]) if g else "n/a",
                          f"{np.median([t['d_STRUCT'] / t['atr'] for t in g]):.2f}" if g else "n/a"]
                if bey:
                    e0 = sum(1 for r_ in rr if r_[1] == "SL" and r_[2] == 0)
                    cells.append(f"{100 * e0 / max(len(g), 1):.1f}%")
            out.append([sample, y or "ALL"] + cells)
    L += mdtable(head, out) + [""]

    # ---- MFE / MAE at the benchmark
    def mfe_section(sample, sn):
        head = ["year", "n", "losers", "losers MFE>=+0.5R", "losers MFE>=+1R", "(upper bound incl. stop minute) >=0.5R / >=1R",
                "losers MFE p50 / p75 / p90", "winners (TP)", "winners MAE p50 / p75 / p90",
                "winners MAE>=0.6R / >=0.8R", "path 240m ignoring stop: fav p50 / adv p50",
                "path: reach +2R / reach -1R"]
        out = []
        for y in YEARS + (None,):
            ts = [t for t in samples[sample] if y is None or t["year"] == y]
            ex = [(res[(sn, 2.0, 240)][t["sid"]], extra[(sn, t["sid"])]) for t in ts]
            lo_ = [e for r_, e in ex if r_[1] == "SL"]
            wi_ = [e for r_, e in ex if r_[1] == "TP"]
            lm = np.array([e["mfe"] for e in lo_])
            lmi = np.array([e["mfe_incl"] for e in lo_])
            wm = np.array([e["mae"] for e in wi_])
            pf = np.array([e["path_fav"] for e in (e for _, e in ex)])
            pa = np.array([e["path_adv"] for e in (e for _, e in ex)])
            nl = max(len(lo_), 1)
            nw = max(len(wi_), 1)
            out.append([y or "ALL", len(ts), len(lo_), f"{100 * (lm >= 0.5).sum() / nl:.1f}%",
                        f"{100 * (lm >= 1.0).sum() / nl:.1f}%",
                        f"{100 * (lmi >= 0.5).sum() / nl:.1f}% / {100 * (lmi >= 1.0).sum() / nl:.1f}%",
                        f"{q(lm, 50):.2f} / {q(lm, 75):.2f} / {q(lm, 90):.2f}", len(wi_),
                        f"{q(wm, 50):.2f} / {q(wm, 75):.2f} / {q(wm, 90):.2f}",
                        f"{100 * (wm >= 0.6).sum() / nw:.1f}% / {100 * (wm >= 0.8).sum() / nw:.1f}%",
                        f"{q(pf, 50):.2f} / {q(pa, 50):.2f}",
                        f"{100 * (pf >= 2).mean():.1f}% / {100 * (pa >= 1).mean():.1f}%"])
        return mdtable(head, out)

    L += ["## 8. MFE / MAE, target 2R, 240 min (R = own stop)", "",
          "MFE excludes the entry minute and the stop minute (route convention, conservative: inside one M1 bar the "
          "order of high and low is unknown); the upper bound adds the stop minute's favourable extreme. "
          "`path ... ignoring stop` = max favourable / adverse excursion over the whole 240 min window whether or not "
          "the stop was hit (favourable from minute m+1, adverse from minute m).", ""]
    for sample in samples:
        for sn in ("1.0ATR", "STRUCT"):
            L += [f"### {sample}, stop {sn}", ""] + mfe_section(sample, sn) + [""]

    # ---- loss timing
    def timing_section(sample, sn):
        head = ["year", "losses", "entry minute (0)", "1-4 min", "<5 min total", "5-14 min", "15-59 min", "60-239 min",
                "median min to stop", "stop minute opened beyond SL (gap)"]
        out = []
        for y in YEARS + (None,):
            ts = [t for t in samples[sample] if y is None or t["year"] == y]
            tm = np.array([extra[(sn, t["sid"])]["tmin"] for t in ts if res[(sn, 2.0, 240)][t["sid"]][1] == "SL"])
            gp = sum(1 for t in ts if res[(sn, 2.0, 240)][t["sid"]][1] == "SL" and extra[(sn, t["sid"])]["gap"])
            n = max(len(tm), 1)
            b = lambda lo_, hi_: f"{100 * ((tm >= lo_) & (tm < hi_)).sum() / n:.1f}%"
            out.append([y or "ALL", len(tm), b(0, 1), b(1, 5), b(0, 5), b(5, 15), b(15, 60), b(60, 240),
                        f"{q(tm, 50):.0f}", f"{gp} ({100 * gp / n:.1f}%)"])
        return mdtable(head, out)

    L += ["## 9. When are losses taken? (target 2R, 240 min; minutes from T to the stop minute's open)", ""]
    for sample in samples:
        for sn in ("1.0ATR", "1.5ATR", "STRUCT"):
            L += [f"### {sample}, stop {sn}", ""] + timing_section(sample, sn) + [""]

    # ---- through cross-tab (diagnostic: through is known only after M5 bar i closes, not at T)
    L += ["## 10. Diagnostic: outcome vs `through` (touch M5 bar closes beyond B). Known only after the touch "
          "M5 bar closes, i.e. NOT available at T; shown only to locate where the losses come from.", ""]
    head = ["sample", "year", "through=1 n", "through=1 avgR", "through=1 stop <5 min", "through=0 n", "through=0 avgR",
            "through=0 stop <5 min"]
    out = []
    for sample in samples:
        for y in YEARS + (None,):
            ts = [t for t in samples[sample] if y is None or t["year"] == y]
            cells = []
            for th in (1, 0):
                g = [t for t in ts if t["through"] == th]
                rr = [res[("1.0ATR", 2.0, 240)][t["sid"]] for t in g]
                fast = sum(1 for t, r_ in zip(g, rr) if r_[1] == "SL" and extra[("1.0ATR", t["sid"])]["tmin"] < 5)
                cells += [len(g), f3(st([r_[:2] for r_ in rr])["avg"]) if g else "n/a",
                          f"{100 * fast / max(len(g), 1):.1f}%"]
            out.append([sample, y or "ALL"] + cells)
    L += mdtable(head, out) + [""]

    # ---- time to 2R
    L += ["## 11. Time to 2R (stop 1.0 ATR; minutes from T to the TP minute's open)", ""]
    head = ["sample", "year", "TP within 240m", "p25 / median / p75 min", "<=15 min", "15-60 min", "60-120 min",
            "120-240 min", "extra TPs with 480m horizon (240-480 min)", "480m: SL after 240m"]
    out = []
    for sample in samples:
        for y in YEARS + (None,):
            ts = [t for t in samples[sample] if y is None or t["year"] == y]
            r240 = [res[("1.0ATR", 2.0, 240)][t["sid"]] for t in ts]
            r480 = [res[("1.0ATR", 2.0, 480)][t["sid"]] for t in ts]
            tm = np.array([(int(m1.t[t["m"] + r_[2]]) - t["T"]) / 60.0 for t, r_ in zip(ts, r240) if r_[1] == "TP"])
            late_tp = sum(1 for a_, b_ in zip(r240, r480) if a_[1] == "TIMEOUT" and b_[1] == "TP")
            late_sl = sum(1 for a_, b_ in zip(r240, r480) if a_[1] == "TIMEOUT" and b_[1] == "SL")
            n = max(len(tm), 1)
            b = lambda lo_, hi_: f"{100 * ((tm >= lo_) & (tm < hi_)).sum() / n:.0f}%"
            out.append([sample, y or "ALL", len(tm), f"{q(tm, 25):.0f} / {q(tm, 50):.0f} / {q(tm, 75):.0f}",
                        b(0, 15), b(15, 60), b(60, 120), b(120, 240), late_tp, late_sl])
    L += mdtable(head, out) + [""]

    L += ["## Caveats", "",
          "- M1 OHLC only (no ticks): same-minute SL/TP is resolved loss-first; SL/TP fill exactly at the level (the "
          "gap column in section 9 counts stop minutes that opened beyond the stop, where a real fill would be worse).",
          "- Horizons are clock time; a window crossing a weekend/daily break contains fewer M1 bars. Trades near the "
          "data end (2026-09-29) have truncated 480 min windows.",
          "- GRADED trades overlap in time and include setups the core rejects; its maxDD is not an account curve.",
          "- The risk-governor scale is not applied here (all numbers unscaled R); the scale does not depend on SL/TP.",
          "- 2026 is Jan-Sep only. Per-year SE for CORE at a 2R target is roughly 0.07-0.09R.", ""]

    runtime = _time.time() - t0
    text = "\n".join(L).replace("{RUNTIME}", f"{runtime:.0f}") + "\n"
    (run / "A4-sl-tp-management.md").write_text(text, encoding="utf-8")
    log(f"written {run / 'A4-sl-tp-management.md'} and {grid_path} ({runtime:.1f}s)")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
