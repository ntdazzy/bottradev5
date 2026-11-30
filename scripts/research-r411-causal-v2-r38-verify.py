#!/usr/bin/env python3
"""R411 r38 / V: adversarial lookahead + correctness check of the two causal feature tables, then the join.

Checks feat_path.csv (B1, scripts/research-r411-causal-v2-r38-features-path.py) and feat_htf.csv
(B2, scripts/research-r411-causal-v2-r38-features-htf.py). Offline research only: never sends orders, never starts
MT5 / MetaEditor, never runs git, never edits an existing file. Builders are imported read-only (source exec in
memory, no bytecode); mutation tests patch the source text in memory only.

Causality rule checked (T = open time of the entry M1 minute):
  M1 usable iff open + 60 <= T; M5 (from M1) iff open + 300 <= T; M15..D1 iff open + period <= T;
  zone iff known_at <= T; zone event iff time <= T (time = close of the zone-TF bar); pivot iff known_at <= T;
  setup iff ready_at <= T; setup events: *_m1 + 60, *_bar + period, fresh_at / max(ready_at, ambiguous_at) as is.

Sections:
  A  raw data semantics (bar files, setups, pivots, zones, zone_events stream, ATR / M5 prefix causality)
  B  truncation tests: builder truncate on all rows; INDEPENDENT truncate (own cut rules, own setups parse,
     M5 and every ATR rebuilt from the cut data) on a 300-row sample stratified by year (seed 38) + edge rows;
     CSV reproduction of every row
  C  mutation tests (8 deliberate lookaheads, 2 of them shared by truncate and features)
  D  mirror tests (own mirror code; B2 with spread 0 because BUY fills at Ask)
  E  sanity (completeness, NaN, constant columns, route flags, post_path, BUY/SELL symmetry of aligned features,
     column naming: every non-key, non-decision column starts with post_)
  F  candidates.csv columns (decision vs post-T) and post_spread_R (minute T) vs spread_prev_R
  G  candidate-field access (truncation cannot see a value copied from the candidate dict): tracked reads,
     minimal dict, perturbed post-T fields; 2 extra mutations that copy post-T candidate fields
  V  verdict: every pass condition evaluated in code (verify_results.json "verdict")
Round 2 (after the B1 fix): B1 no longer has result_R / spread_R; minute-T spread is the label post_spread_R.
Usage:
  python -B scripts/research-r411-causal-v2-r38-verify.py [--quick]   # checks -> verify_results.json, verify_log.txt
  python -B scripts/research-r411-causal-v2-r38-verify.py --join      # joined.csv + joined_README.md (only after a pass)
  python -B scripts/research-r411-causal-v2-r38-verify.py --spread-evidence   # per-year stats of the spread_R leak
"""
from __future__ import annotations

import argparse
import calendar
import csv
import json
import math
import os
import sys
import time as _time
import types
from collections import Counter
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
SCR = ROOT / "scripts"
OUT = ROOT / "local" / "r411-causal-v2-r38"
P_PATH = SCR / "research-r411-causal-v2-r38-features-path.py"
P_HTF = SCR / "research-r411-causal-v2-r38-features-htf.py"
CANDS = ROOT / "local" / "r411-causal-v2-route" / "run2" / "candidates.csv"
F_PATH = OUT / "feat_path.csv"
F_HTF = OUT / "feat_htf.csv"
COMMON = Path(os.environ.get("APPDATA", "")) / "MetaQuotes" / "Terminal" / "Common" / "Files"
EXPORT = COMMON / "R411" / "m1_parity_v4"
PER = {"M1": 60, "M5": 300, "M15": 900, "M30": 1800, "H1": 3600, "H4": 14400, "D1": 86400}
HTF = ("M15", "M30", "H1", "H4", "D1")
ZTFS = ("M30", "H1", "H4", "D1")
YEARS = (2023, 2024, 2025, 2026)
SEED = 38
INF = np.iinfo(np.int64).max
NAN = float("nan")


# ---------------------------------------------------------------- helpers
class Log:
    def __init__(self):
        self.t0 = _time.time()
        self.lines: list[str] = []

    def __call__(self, msg: str):
        line = f"[{_time.time() - self.t0:7.1f}s] {msg}"
        print(line, flush=True)
        self.lines.append(line)


_DAYC: dict[str, int] = {}


def ptime(s: str) -> int:
    """'YYYY.MM.DD HH:MM:SS' (server time) -> epoch seconds (own parser)."""
    d = _DAYC.get(s[:10])
    if d is None:
        d = calendar.timegm((int(s[0:4]), int(s[5:7]), int(s[8:10]), 0, 0, 0))
        _DAYC[s[:10]] = d
    return d + int(s[11:13]) * 3600 + int(s[14:16]) * 60 + int(s[17:19])


def ftime(t) -> str:
    return _time.strftime("%Y.%m.%d %H:%M:%S", _time.gmtime(int(t)))


def load_module(path: Path, name: str, mutate=()):
    """Exec the builder source in memory (optionally with exact text replacements). Never writes to disk."""
    src = path.read_text(encoding="utf-8")
    for old, new in mutate:
        n = src.count(old)
        if n != 1:
            raise RuntimeError(f"mutation target found {n} times in {path.name}: {old!r}")
        src = src.replace(old, new)
    mod = types.ModuleType(name)
    mod.__file__ = str(path)
    sys.modules[name] = mod
    exec(compile(src, str(path), "exec"), mod.__dict__)
    return mod


def same(a, b) -> bool:
    if isinstance(a, np.integer):
        a = int(a)
    if isinstance(b, np.integer):
        b = int(b)
    if isinstance(a, (float, np.floating)) or isinstance(b, (float, np.floating)):
        try:
            a, b = float(a), float(b)
        except (TypeError, ValueError):
            return False
        if math.isnan(a) or math.isnan(b):
            return math.isnan(a) and math.isnan(b)
        return a == b
    return a == b


def diff_keys(f1: dict, f2: dict, keys) -> list[str]:
    return [k for k in keys if not same(f1[k], f2[k])]


def jsonable(x):
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating,)):
        return None if math.isnan(float(x)) else float(x)
    if isinstance(x, float) and math.isnan(x):
        return None
    if isinstance(x, np.bool_):
        return bool(x)
    return x


# ---------------------------------------------------------------- own implementations (SPEC formulas)
def atr_research(h, l, c) -> np.ndarray:
    """SPEC 44 ATR5: TR[0]=h-l; i<14 mean(TR[0..i]); i>=14 (ATR[i-1]*13+TR[i])/14."""
    H, L, C = h.tolist(), l.tolist(), c.tolist()
    out = np.empty(len(H))
    s = prev = 0.0
    for i in range(len(H)):
        tr = H[i] - L[i]
        if i:
            pc = C[i - 1]
            tr = max(tr, abs(H[i] - pc), abs(L[i] - pc))
        if i < 14:
            s += tr
            prev = s / (i + 1)
        else:
            prev = (prev * 13 + tr) / 14
        out[i] = prev
    return out


def atr_spec(h, l, c) -> np.ndarray:
    """SPEC 43.2: i<14 mean(TR[0..i]); ATR[14]=ATR[13]; i>14 (ATR[i-1]*13+TR[i])/14."""
    H, L, C = h.tolist(), l.tolist(), c.tolist()
    out = np.empty(len(H))
    s = prev = 0.0
    for i in range(len(H)):
        tr = H[i] - L[i]
        if i:
            pc = C[i - 1]
            tr = max(tr, abs(H[i] - pc), abs(L[i] - pc))
        if i < 14:
            s += tr
            prev = s / (i + 1)
        elif i > 14:
            prev = (prev * 13 + tr) / 14
        out[i] = prev
    return out


def my_m5(t, o, h, l, c):
    """M5 from M1: bucket = floor(t, 300); o first, h max, l min, c last."""
    b = t - t % 300
    st = np.flatnonzero(np.r_[True, b[1:] != b[:-1]])
    en = np.r_[st[1:], len(t)]
    return b[st], o[st], np.maximum.reduceat(h, st), np.minimum.reduceat(l, st), c[en - 1]


def read_candles(tf: str):
    with open(COMMON / "R411" / f"candles_XAUUSDm_{tf}.csv", "r", encoding="utf-8-sig") as f:
        head = f.readline().strip().split(";")
        rows = [ln.rstrip("\r\n").split(";") for ln in f if ln.strip()]
    ix = {k: i for i, k in enumerate(head)}
    t = np.array([ptime(r[ix["time"]]) for r in rows], dtype=np.int64)
    o, h, l, c = (np.array([float(r[ix[k]]) for r in rows]) for k in ("open", "high", "low", "close"))
    return t, o, h, l, c


def read_setups_raw():
    with open(EXPORT / "setups.csv", "r", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f, delimiter=";")
        head = next(rd)
        rows = [[x.strip() for x in r] for r in rd if r]
    return {k: i for i, k in enumerate(head)}, rows


def read_csv_cols(path: Path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f, delimiter=";")
        head = next(rd)
        rows = [r for r in rd if r]
    return head, rows


# ---------------------------------------------------------------- own setups parse + known times
def build_my_setups(ix, rows) -> dict:
    """Per TF (M15, H1, H4): arrays in file order; known times by the rule (m1 + 60, bar + period, fresh_at,
    max(ready_at, ambiguous_at)). Event columns -1 when empty; known time INF when empty."""
    out = {}
    for tf in ("M15", "H1", "H4"):
        P = PER[tf]
        sel = [r for r in rows if r[ix["tf"]] == tf]

        def tv(r, k):
            return ptime(r[ix[k]]) if r[ix[k]] else -1

        def kn(r, bar, m1):
            if r[ix[m1]]:
                return ptime(r[ix[m1]]) + 60
            if r[ix[bar]]:
                return ptime(r[ix[bar]]) + P
            return INF

        d = {"sid": [r[ix["setup_id"]] for r in sel]}
        d["ready"] = np.array([ptime(r[ix["ready_at"]]) for r in sel], dtype=np.int64)
        d["side"] = np.array([1 if r[ix["side"]] == "BUY" else -1 for r in sel], dtype=np.int64)
        for k in ("A", "p1", "B", "p2"):
            d[k] = np.array([float(r[ix[k]]) for r in sel])
        toks = [s.split("|") for s in d["sid"]]
        for n_, k in enumerate(("a_t", "p1_t", "b_t", "p2_t")):
            d[k] = np.array([ptime(t[2 + n_]) for t in toks], dtype=np.int64)
        for k, col in (("b1_bar", "break1_bar"), ("b1_m1", "break1_m1"), ("b2_bar", "break2_bar"),
                       ("b2_m1", "break2_m1"), ("pre_bar", "pre_break2_touch_bar"), ("p2x_bar", "p2_exceeded_bar"),
                       ("fresh_at", "fresh_at")):
            d[k] = np.array([tv(r, col) for r in sel], dtype=np.int64)
        d["k_b1"] = np.array([kn(r, "break1_bar", "break1_m1") for r in sel], dtype=np.int64)
        d["k_b2"] = np.array([kn(r, "break2_bar", "break2_m1") for r in sel], dtype=np.int64)
        d["k_tch"] = np.array([kn(r, "touch_bar", "touch_m1") for r in sel], dtype=np.int64)
        d["k_pre"] = np.where(d["pre_bar"] >= 0, d["pre_bar"] + P, INF)
        d["k_p2x"] = np.where(d["p2x_bar"] >= 0, d["p2x_bar"] + P, INF)
        d["k_fresh"] = np.where(d["fresh_at"] >= 0, d["fresh_at"], INF)
        amb = np.array([tv(r, "ambiguous_at") for r in sel], dtype=np.int64)
        d["k_amb"] = np.where(amb >= 0, np.maximum(amb, d["ready"]), INF)
        d["flag"] = np.array([int(r[ix["order_flag"]]) for r in sel], dtype=np.int64)
        out[tf] = d
    return out


def path_S_full(ms: dict) -> dict:
    """B1 setups layout from the own parse: M15 sorted by (ready_at, setup_id)."""
    d = ms["M15"]
    order = sorted(range(len(d["sid"])), key=lambda i: (int(d["ready"][i]), d["sid"][i]))
    o = np.array(order, dtype=np.int64)
    S = {"sid": [d["sid"][i] for i in order], "ready_at": d["ready"][o], "side": d["side"][o]}
    for k in ("A", "p1", "B", "p2", "a_t", "p1_t", "b_t", "p2_t", "b1_bar", "b1_m1", "b2_bar", "b2_m1", "pre_bar",
              "p2x_bar", "fresh_at", "k_b1", "k_b2", "k_pre", "k_p2x", "k_fresh"):
        S[k] = d[k][o]
    S["index"] = {s: i for i, s in enumerate(S["sid"])}
    S["n"] = len(order)
    return S


PATH_EVENTS = {"b1": ("b1_bar", "b1_m1"), "b2": ("b2_bar", "b2_m1"), "pre": ("pre_bar",), "p2x": ("p2x_bar",),
               "fresh": ("fresh_at",)}


def path_S_cut(S: dict, T: int) -> dict:
    m = S["ready_at"] <= T
    n = int(m.sum())
    assert m[:n].all()
    C = {"index": S["index"], "n": n, "sid": S["sid"][:n]}
    for k in ("ready_at", "side", "A", "p1", "B", "p2", "a_t", "p1_t", "b_t", "p2_t"):
        C[k] = S[k][:n]
    for g, cols in PATH_EVENTS.items():
        ok = S["k_" + g][:n] <= T
        C["k_" + g] = np.where(ok, S["k_" + g][:n], INF)
        for col in cols:
            C[col] = np.where(ok, S[col][:n], -1)
    return C


def htf_st_full(ms: dict) -> dict:
    """B2 setups layout from the own parse: H1/H4 sorted by ready_at (stable on file order)."""
    out = {}
    for tf in ("H1", "H4"):
        d = ms[tf]
        o = np.argsort(d["ready"], kind="stable")
        r = d["ready"][o]
        fix = lambda a: np.where(a == INF, INF, np.maximum(a, r))       # nothing is known before ready_at
        out[tf] = {"ready": r, "b1k": fix(d["k_b1"][o]), "frk": fix(d["k_fresh"][o]), "tok": fix(d["k_tch"][o]),
                   "amk": d["k_amb"][o], "side": d["side"][o].astype(np.int8), "A": d["A"][o], "B": d["B"][o],
                   "flag": d["flag"][o].astype(np.int8), "sid": np.array(d["sid"], dtype=object)[o]}
    return out


def htf_st_cut(st: dict, T: int) -> dict:
    out = {}
    for tf, s in st.items():
        m = s["ready"] <= T
        k = int(m.sum())
        assert m[:k].all()
        cut = {kk: v[:k] for kk, v in s.items()}
        for kk in ("b1k", "frk", "tok", "amk"):
            cut[kk] = np.where(cut[kk] > T, INF, cut[kk])
        out[tf] = cut
    return out


# ---------------------------------------------------------------- independent truncation
class Indep:
    """Own truncation at T from the rule, independent of the builders' truncate(): own masks on open time + period,
    own setups parse / known times; strong=True rebuilds M5 from the cut M1 and every ATR from the cut bars."""

    def __init__(self, FP, FH, dh, ms):
        self.FP, self.FH, self.dh = FP, FH, dh
        self.S = path_S_full(ms)
        self.st = htf_st_full(ms)

    @staticmethod
    def _cut(t, P, T):
        m = t + P <= T
        n = int(m.sum())
        assert m[:n].all()
        return n

    def bars(self, T: int, strong: bool):
        dh = self.dh
        M1 = dh.bars["M1"]
        n1 = self._cut(M1["t"], 60, T)
        m1 = {k: M1[k][:n1] for k in ("t", "o", "h", "l", "c", "sp")}
        if strong:
            t5, o5, h5, l5, c5 = my_m5(m1["t"], m1["o"], m1["h"], m1["l"], m1["c"])
            n5 = self._cut(t5, 300, T)
            t5, o5, h5, l5, c5 = t5[:n5], o5[:n5], h5[:n5], l5[:n5], c5[:n5]
            a5 = atr_research(h5, l5, c5)
        else:
            b = dh.bars["M5"]
            n5 = self._cut(b["t"], 300, T)
            t5, o5, h5, l5, c5, a5 = (b[k][:n5] for k in ("t", "o", "h", "l", "c", "atr"))
        pb = {"M1": dict(m1, ct=m1["t"] + 60), "M5": {"t": t5, "ct": t5 + 300, "o": o5, "h": h5, "l": l5, "c": c5, "atr": a5}}
        hb = {"M1": m1, "M5": {"t": t5, "o": o5, "h": h5, "l": l5, "c": c5, "atr": a5}}
        for tf in HTF:
            b = dh.bars[tf]
            n = self._cut(b["t"], PER[tf], T)
            t, o, h, l, c = (b[k][:n] for k in ("t", "o", "h", "l", "c"))
            hb[tf] = {"t": t, "o": o, "h": h, "l": l, "c": c, "atr": atr_spec(h, l, c) if strong else b["atr"][:n]}
            if tf in ("M15", "H1", "D1"):
                ra = atr_research(h, l, c) if strong else self.FP_atr[tf][:n]
                pb[tf] = {"t": t, "ct": t + PER[tf], "o": o, "h": h, "l": l, "c": c, "atr": ra}
        return pb, hb

    def path(self, T: int, strong: bool = False, pb=None):
        if pb is None:
            pb, _ = self.bars(T, strong)
        return self.FP.Data(pb, path_S_cut(self.S, T))

    def htf(self, T: int, strong: bool = False, hb=None):
        FH, dh = self.FH, self.dh
        if hb is None:
            _, hb = self.bars(T, strong)
        n = FH.Data()
        n.T_cut = T
        n.bars = hb
        z = dh.z
        mz = z.known <= T
        nz = int(mz.sum())
        assert mz[:nz].all()
        zt = FH.NS()
        for name in FH.Z_ARRAYS:
            setattr(zt, name, getattr(z, name)[:nz])
        zt.sup = np.where(z.sup[:nz] > T, INF, z.sup[:nz])
        zt.tfmask = {k: v[:nz] for k, v in z.tfmask.items()}
        zt.index = None
        n.z = zt
        ev = dh.ev
        keep = ev.t <= T
        self.ev_zone_unknown = int(np.count_nonzero(keep & (ev.z >= nz)))
        keep &= ev.z < nz
        e2 = FH.NS()
        for name in ("z", "t", "k", "ep", "r"):
            setattr(e2, name, getattr(ev, name)[keep])
        e2.off = np.searchsorted(e2.z, np.arange(nz + 1), side="left").astype(np.int64)
        n.ev = e2
        n.fla = {tf: {k: v[f["t"] <= T] for k, v in f.items()} for tf, f in dh.fla.items()}
        n.flng = {tf: {k: v[f["t"] <= T] for k, v in f.items()} for tf, f in dh.flng.items()}
        n.piv = {tf: {sd: {k: v[a["known"] <= T] for k, v in a.items()} for sd, a in sides.items()}
                 for tf, sides in dh.piv.items()}
        n.st = htf_st_cut(self.st, T)
        n.st_final = None
        n.cands = dh.cands
        return n


# ---------------------------------------------------------------- mirrors (own code)
def mirror_path(FP, dp):
    M1 = dp.bars["M1"]
    t = M1["t"]
    o, h, l, c = -M1["o"], -M1["l"], -M1["h"], -M1["c"]
    bars = {"M1": {"t": t, "ct": t + 60, "o": o, "h": h, "l": l, "c": c, "sp": M1["sp"]}}
    t5, o5, h5, l5, c5 = my_m5(t, o, h, l, c)
    bars["M5"] = {"t": t5, "ct": t5 + 300, "o": o5, "h": h5, "l": l5, "c": c5, "atr": atr_research(h5, l5, c5)}
    for tf in ("M15", "H1", "D1"):
        b = dp.bars[tf]
        o, h, l, c = -b["o"], -b["l"], -b["h"], -b["c"]
        bars[tf] = {"t": b["t"], "ct": b["t"] + PER[tf], "o": o, "h": h, "l": l, "c": c, "atr": atr_research(h, l, c)}
    S = dict(dp.setups)
    S["side"] = -dp.setups["side"]
    for k in ("A", "p1", "B", "p2"):
        S[k] = -dp.setups[k]
    return FP.Data(bars, S)


def htf_zero_spread(FH, dh):
    d0 = FH.Data()
    for k, v in vars(dh).items():
        setattr(d0, k, v)
    d0.bars = dict(dh.bars)
    d0.bars["M1"] = dict(dh.bars["M1"], sp=np.zeros_like(dh.bars["M1"]["sp"]))
    return d0


def mirror_htf(FH, d):
    m = FH.Data()
    m.T_cut = None
    M1 = d.bars["M1"]
    o, h, l, c = -M1["o"], -M1["l"], -M1["h"], -M1["c"]
    m.bars = {"M1": {"t": M1["t"], "o": o, "h": h, "l": l, "c": c, "sp": M1["sp"]}}
    t5, o5, h5, l5, c5 = my_m5(M1["t"], o, h, l, c)
    m.bars["M5"] = {"t": t5, "o": o5, "h": h5, "l": l5, "c": c5, "atr": atr_research(h5, l5, c5)}
    for tf in HTF:
        b = d.bars[tf]
        o, h, l, c = -b["o"], -b["l"], -b["h"], -b["c"]
        m.bars[tf] = {"t": b["t"], "o": o, "h": h, "l": l, "c": c, "atr": atr_spec(h, l, c)}
    z, zm = d.z, FH.NS()
    for k, v in vars(z).items():
        setattr(zm, k, v)
    zm.bottom, zm.top, zm.level = -z.top, -z.bottom, -z.level
    zm.ul, zm.ll = -z.ll, -z.ul
    zm.lo, zm.hi = -z.hi, -z.lo
    zm.role0 = -z.role0
    m.z = zm
    em = FH.NS()
    for k, v in vars(d.ev).items():
        setattr(em, k, v)
    em.r = -d.ev.r
    m.ev = em
    m.fla = {tf: dict(f, r=-f["r"]) for tf, f in d.fla.items()}
    m.flng = {tf: dict(f, r=-f["r"]) for tf, f in d.flng.items()}
    m.piv = {tf: {"H": {"t": s["L"]["t"], "p": -s["L"]["p"], "known": s["L"]["known"]},
                  "L": {"t": s["H"]["t"], "p": -s["H"]["p"], "known": s["H"]["known"]}} for tf, s in d.piv.items()}
    m.st = {tf: dict(s, side=-s["side"], A=-s["A"], B=-s["B"]) for tf, s in d.st.items()}
    m.st_final = None
    m.cands = d.cands
    return m


# ---------------------------------------------------------------- A: raw data semantics
def check_A_bars(log, FP, FH, dp, dh, rng) -> dict:
    R = {}
    m1p, m1h = dp.bars["M1"], dh.bars["M1"]
    t = m1h["t"]
    R["m1_rows"] = len(t)
    R["m1_same_in_both_builders"] = bool(all(np.array_equal(m1p[k], m1h[k]) for k in ("t", "o", "h", "l", "c", "sp")))
    R["m1_aligned_increasing"] = bool(np.all(t % 60 == 0) and np.all(np.diff(t) > 0))
    R["m1_path_ct_is_open_plus_60"] = bool(np.array_equal(m1p["ct"], t + 60))
    t5, o5, h5, l5, c5 = my_m5(t, m1h["o"], m1h["h"], m1h["l"], m1h["c"])
    a5 = atr_research(h5, l5, c5)
    for name, b in (("path", dp.bars["M5"]), ("htf", dh.bars["M5"])):
        R[f"m5_{name}_equals_own_build_and_atr"] = bool(all(np.array_equal(x, y) for x, y in (
            (b["t"], t5), (b["o"], o5), (b["h"], h5), (b["l"], l5), (b["c"], c5), (b["atr"], a5))))
    R["m5_path_ct_is_open_plus_300"] = bool(np.array_equal(dp.bars["M5"]["ct"], t5 + 300))
    FP_atr = {}
    for tf in HTF:
        rt, ro, rh, rl, rc = read_candles(tf)
        k = len(rt) - 1
        bh = dh.bars[tf]
        d = {"rows_in_file": len(rt),
             "htf_bars_equal_file_minus_last_row": bool(np.array_equal(bh["t"], rt[:k]) and all(
                 np.array_equal(bh[x], y[:k]) for x, y in (("o", ro), ("h", rh), ("l", rl), ("c", rc)))),
             "htf_atr_equals_own_spec_atr": bool(np.array_equal(bh["atr"], atr_spec(rh[:k], rl[:k], rc[:k]))),
             "dropped_last_row_open": ftime(rt[-1]), "last_kept_close": ftime(rt[k - 1] + PER[tf]),
             "m1_last_open": ftime(t[-1]),
             "dropped_row_was_running_at_m1_end": bool(rt[-1] <= t[-1] < rt[-1] + PER[tf])}
        if tf in dp.bars:
            bp = dp.bars[tf]
            ra = atr_research(rh[:k], rl[:k], rc[:k])
            FP_atr[tf] = bp["atr"]
            d["path_bars_equal_file_minus_last_row"] = bool(np.array_equal(bp["t"], rt[:k]) and all(
                np.array_equal(bp[x], y[:k]) for x, y in (("o", ro), ("h", rh), ("l", rl), ("c", rc))))
            d["path_ct_is_open_plus_period"] = bool(np.array_equal(bp["ct"], rt[:k] + PER[tf]))
            d["path_atr_equals_own_research_atr"] = bool(np.array_equal(bp["atr"], ra))
        R[tf] = d
    # prefix causality of the builders' own functions (cut at random points; prefix result == full result)
    bad = []
    for cut in rng.integers(1000, len(t) - 1000, size=8):
        cut = int(cut)
        pre = FP.RT.Bars("M1", t[:cut], m1h["o"][:cut], m1h["h"][:cut], m1h["l"][:cut], m1h["c"][:cut], sp=m1h["sp"][:cut])
        m5p = FP.RT.build_m5(pre)
        nfull = m5p.n - 1                                   # last bucket may be partial at the cut
        b = dh.bars["M5"]
        if not (np.array_equal(m5p.t[:nfull], b["t"][:nfull]) and np.array_equal(m5p.atr[:nfull], b["atr"][:nfull])
                and np.array_equal(m5p.c[:nfull], b["c"][:nfull])):
            bad.append(("build_m5/research_atr", cut))
    for tf in HTF:
        b = dh.bars[tf]
        for cut in rng.integers(20, len(b["t"]), size=5):
            cut = int(cut)
            if not np.array_equal(FH.atr_spec(b["h"][:cut], b["l"][:cut], b["c"][:cut]), b["atr"][:cut]):
                bad.append(("atr_spec", tf, cut))
            if tf in FP_atr and not np.array_equal(FP.RT.research_atr(b["h"][:cut], b["l"][:cut], b["c"][:cut]),
                                                   FP_atr[tf][:cut]):
                bad.append(("research_atr", tf, cut))
    R["prefix_causality_failures"] = bad
    R["_FP_atr"] = FP_atr
    log(f"A1 bars: M1 {len(t)} rows; M5/ATR own-build equal path={R['m5_path_equals_own_build_and_atr']} "
        f"htf={R['m5_htf_equals_own_build_and_atr']}; prefix failures {len(bad)}")
    return R


def check_A_setups(log, dh, ix, rows, cand_rows, cand_ix) -> dict:
    R = {}
    for tf in ("M15", "M30", "H1", "H4", "D1"):
        P = PER[tf]
        pos = {int(x): i for i, x in enumerate(dh.bars[tf]["t"])}
        bad = Counter()
        sel = [r for r in rows if r[ix["tf"]] == tf]
        for r in sel:
            g = lambda k: r[ix[k]]
            ready = ptime(g("ready_at"))
            p2t = ptime(g("setup_id").split("|")[5])
            j = pos.get(ready - P)
            if j is None:
                bad["ready_at_not_a_bar_close"] += 1
            elif pos.get(p2t) is None or j != pos[p2t] + 3:
                bad["ready_at_not_close_of_p2_plus_3"] += 1
            for col in ("break1_bar", "break2_bar", "touch_bar", "pre_break2_touch_bar", "p2_exceeded_bar"):
                if g(col) and ptime(g(col)) not in pos:
                    bad[col + "_not_a_bar_open"] += 1
            for bc, mc in (("break1_bar", "break1_m1"), ("break2_bar", "break2_m1"), ("touch_bar", "touch_m1")):
                if g(mc):
                    m = ptime(g(mc))
                    b = ptime(g(bc)) if g(bc) else None
                    if m % 60 or b is None or not (b <= m < b + P):
                        bad[mc + "_outside_its_bar"] += 1
            if g("fresh_at"):
                k2 = (ptime(g("break2_m1")) + 60) if g("break2_m1") else (ptime(g("break2_bar")) + P if g("break2_bar") else None)
                if k2 is None or ptime(g("fresh_at")) != max(ready, k2):
                    bad["fresh_at_not_max(ready,breakA_known)"] += 1
            elif g("break2_bar"):
                bad["breakA_but_no_fresh_at"] += 1
            if g("ambiguous_at") and (ptime(g("ambiguous_at")) - P) not in pos:
                bad["ambiguous_at_not_a_bar_close"] += 1
            if g("pre_break2_touch_bar") and g("break2_bar") and ptime(g("pre_break2_touch_bar")) > ptime(g("break2_bar")):
                bad["pre_touch_after_breakA"] += 1
            if g("order_flag") != "0":
                bad["order_flag_nonzero"] += 1
        R[tf] = {"rows": len(sel), **dict(bad)}
    # candidates (M15): decision time vs setup times
    bad = Counter()
    for r in cand_rows:
        g = lambda k: r[cand_ix[k]]
        T = ptime(g("T"))
        if T % 60:
            bad["T_not_minute"] += 1
        if ptime(g("ready_at")) > T:
            bad["ready_after_T"] += 1
        if g("touch_m1") and ptime(g("touch_m1")) != T:
            bad["touch_m1_not_T"] += 1
        tb = ptime(g("touch_bar"))
        if not (tb <= T < tb + 900):
            bad["T_outside_touch_bar"] += 1
        if ptime(g("m5_i_time")) != T - T % 300:
            bad["m5_i_time_not_bucket_of_T"] += 1
        if ptime(g("through_known")) != T - T % 300 + 300:
            bad["through_known_not_m5_close"] += 1
        if ptime(g("t_exit")) < T:
            bad["exit_before_T"] += 1
        if int(g("fresh_after_T")) != int(bool(g("fresh_at")) and ptime(g("fresh_at")) > T):
            bad["fresh_after_T_inconsistent"] += 1
    R["candidates_M15"] = {"rows": len(cand_rows), **dict(bad)}
    log("A2 setups: " + "; ".join(f"{k}: {v}" for k, v in R.items()))
    return R


def check_A_pivots_zones(log, dh) -> dict:
    R = {"pivots": {}, "zones": {}}
    pos = {tf: {int(x): i for i, x in enumerate(dh.bars[tf]["t"])} for tf in HTF}
    with open(EXPORT / "pivots.csv", "r", encoding="utf-8-sig") as f:
        head = f.readline().strip().split(";")
        ix = {k: i for i, k in enumerate(head)}
        cnt, bad = Counter(), Counter()
        for ln in f:
            p = ln.rstrip("\r\n").split(";")
            if len(p) < len(head):
                continue
            tf = p[ix["tf"]]
            cnt[tf] += 1
            P = PER[tf]
            j, k = pos[tf].get(ptime(p[ix["bar_time"]])), pos[tf].get(ptime(p[ix["known_at"]]) - P)
            if j is None or k is None or k != j + 3:
                bad[tf] += 1
    R["pivots"] = {tf: {"rows": cnt[tf], "known_at_not_close_of_bar_plus_3": bad[tf]} for tf in cnt}
    with open(EXPORT / "zones.csv", "r", encoding="utf-8-sig") as f:
        head = f.readline().strip().split(";")
        ix = {k: i for i, k in enumerate(head)}
        cnt, bad = Counter(), Counter()
        raw = {}
        for ln in f:
            p = ln.rstrip("\r\n").split(";")
            tf, fam = p[ix["tf"]], p[ix["family"]]
            if tf not in ZTFS:
                continue
            P = PER[tf]
            cnt[tf] += 1
            j = pos[tf].get(ptime(p[ix["origin_time"]]))
            k = pos[tf].get(ptime(p[ix["known_at"]]) - P)
            if k is None:
                bad["known_at_not_a_bar_close"] += 1
            elif j is None:
                bad["origin_not_a_bar_open"] += 1
            elif fam.startswith("SWING") and k != j + 12:
                bad["swing_known_not_close_of_origin_plus_12"] += 1
            elif fam.split("_")[0] in ("CLASSIC", "GAP", "DOJI") and k != j + 1:
                bad["rare_known_not_close_of_origin_plus_1"] += 1
            elif fam.startswith("CLUSTER") and k < j + 3:
                bad["cluster_known_before_close_of_origin_plus_3"] += 1
            raw[p[ix["zone_id"]]] = p
    z = dh.z
    mism = 0
    for i, zid in enumerate(z.zid):
        p = raw[zid]
        g = lambda k: p[ix[k]]
        if not (ptime(g("known_at")) == z.known[i] and float(g("bottom")) == z.bottom[i] and float(g("top")) == z.top[i]
                and float(g("level")) == z.level[i] and (1 if g("role0") == "SUP" else -1) == z.role0[i]
                and ptime(g("origin_time")) == z.origin[i]):
            mism += 1
    R["zones"] = {"rows_M30_to_D1": dict(cnt), **dict(bad), "route_set_zones": len(z.zid),
                  "route_set_fields_differ_from_raw": mism}
    log(f"A3 pivots {R['pivots']}; A4 zones {R['zones']}")
    return R


def check_A_events(log, dh) -> dict:
    """Stream zone_events.csv once (route-set zones); compare with B2's parsed arrays; check event times."""
    from array import array
    z = dh.z
    index = z.index
    zz, tt, kk, ee, rr = array("q"), array("q"), array("b"), array("q"), array("b")
    code = {"TOUCH_FIRST": 0, "INVALID": 1, "FLIP": 2}
    n_all = 0
    with open(EXPORT / "zone_events.csv", "r", encoding="utf-8-sig", newline="", buffering=1 << 24) as f:
        head = f.readline().strip().split(";")
        for line in f:
            n_all += 1
            k = line.find(";")
            zi = index.get(line[:k])
            if zi is None:
                continue
            p = line.rstrip("\r\n").split(";")
            zz.append(zi)
            tt.append(ptime(p[1]))
            kk.append(code[p[2]])
            ee.append(int(p[3]))
            rr.append(1 if p[4] == "SUP" else -1)
    zi = np.frombuffer(zz, dtype=np.int64).copy()
    t = np.frombuffer(tt, dtype=np.int64).copy()
    kind = np.frombuffer(kk, dtype=np.int8).copy()
    ep = np.frombuffer(ee, dtype=np.int64).copy()
    r = np.frombuffer(rr, dtype=np.int8).copy()
    del zz, tt, kk, ee, rr
    is_clus = np.array([str(f).startswith("CLUSTER") for f in z.fam])
    R = {"lines_read": n_all, "route_set_events": int(len(zi)), "header": head}
    # (1) same TOUCH_FIRST/FLIP rows as B2's arrays
    m = kind != 1
    o = np.lexsort((np.arange(int(m.sum())), t[m], zi[m]))
    a = (zi[m][o], t[m][o], np.where(kind[m][o] == 0, 0, 2), ep[m][o], r[m][o])
    ev = dh.ev
    R["b2_event_arrays_equal_raw_stream"] = bool(len(a[0]) == len(ev.z) and all(
        np.array_equal(x, y) for x, y in zip(a, (ev.z, ev.t, ev.k, ev.ep, ev.r))))
    # (2) timing and geometry of every event against the zone-TF bar that ENDS at `time`
    tfz = z.tf[zi]
    out = {}
    for tf in ZTFS:
        P = PER[tf]
        b = dh.bars[tf]
        mt = tfz == tf
        q = np.flatnonzero(mt)
        j = np.searchsorted(b["t"], t[q] - P)
        jj = np.minimum(j, len(b["t"]) - 1)
        aligned = (j < len(b["t"])) & (b["t"][jj] == t[q] - P)
        after_known = (t[q] - P) >= z.known[zi[q]]
        zq = zi[q]
        tol = np.where(is_clus[zq], 1e-3, 0.0)
        h, l, c = b["h"][jj], b["l"][jj], b["c"][jj]
        touch = kind[q] == 0
        hit = (h >= z.bottom[zq] - tol) & (l <= z.top[zq] + tol)
        hit_exact = (h >= z.bottom[zq]) & (l <= z.top[zq])
        # contrast: the bar that STARTS at `time` (if time were an open time)
        j2 = np.searchsorted(b["t"], t[q])
        j2c = np.minimum(j2, len(b["t"]) - 1)
        ok2 = (j2 < len(b["t"])) & (b["t"][j2c] == t[q])
        hit_next = ok2 & (b["h"][j2c] >= z.bottom[zq]) & (b["l"][j2c] <= z.top[zq])
        fg = z.fg[zq]
        dn = np.where(fg == 2, z.ll[zq], np.where(fg == 3, z.bottom[zq], z.level[zq]))
        up = np.where(fg == 2, z.ul[zq], np.where(fg == 3, z.top[zq], z.level[zq]))
        flip = kind[q] == 2
        broke = np.where(r[q] == 1, c > up - tol, c < dn + tol)
        broke_exact = np.where(r[q] == 1, c > up, c < dn)
        out[tf] = {"events": int(len(q)), "not_aligned_to_bar_close": int(np.count_nonzero(~aligned)),
                   "bar_opens_before_known_at": int(np.count_nonzero(~after_known)),
                   "touch_first": int(touch.sum()),
                   "touch_bar_ending_at_time_no_touch(tol)": int(np.count_nonzero(touch & ~hit)),
                   "touch_bar_ending_at_time_no_touch(exact)": int(np.count_nonzero(touch & ~hit_exact)),
                   "touch_share_bar_ending_at_time": float(hit_exact[touch].mean()) if touch.any() else None,
                   "touch_share_bar_starting_at_time(contrast)": float(hit_next[touch].mean()) if touch.any() else None,
                   "flip": int(flip.sum()),
                   "flip_close_not_beyond(tol)": int(np.count_nonzero(flip & ~broke)),
                   "flip_close_not_beyond(exact)": int(np.count_nonzero(flip & ~broke_exact))}
    R["by_tf"] = out
    # (3) INVALID paired with FLIP at the same time, epoch + 1; FLIP epochs 1, 2, 3, ... per zone
    fl = set(zip(zi[kind == 2].tolist(), t[kind == 2].tolist(), ep[kind == 2].tolist()))
    inv = np.flatnonzero(kind == 1)
    R["invalid_without_flip"] = int(sum(1 for i in inv if (int(zi[i]), int(t[i]), int(ep[i]) + 1) not in fl))
    R["invalid_events"] = int(len(inv))
    f = np.flatnonzero(kind == 2)
    of = f[np.lexsort((t[f], zi[f]))]
    zf, ef = zi[of], ep[of]
    first = np.r_[True, zf[1:] != zf[:-1]]
    R["flip_epoch_sequence_bad"] = int(np.count_nonzero(np.where(first, ef != 1, ef != np.r_[0, ef[:-1]] + 1)))
    tf_ = np.flatnonzero(kind == 0)
    keys = zi[tf_] * 100000 + ep[tf_]
    R["touch_first_duplicate_epoch"] = int(len(keys) - len(np.unique(keys)))
    log(f"A5 zone_events: {n_all} lines, {len(zi)} route-set rows; equal to B2 arrays={R['b2_event_arrays_equal_raw_stream']}; "
        + "; ".join(f"{k}: {v}" for k, v in out.items()))
    return R


# ---------------------------------------------------------------- B: truncation and CSV reproduction
def csv_index(path: Path):
    head, rows = read_csv_cols(path)
    return head, {r[0]: r for r in rows}, rows


def path_row_strings(FP, c, f, L):
    ids = [c["setup_id"], c["tf"], c["side_s"], c["T_s"], c["year"], c["core_cb"], c["grade_cb"]]
    return [FP._fmt(v) for v in ids] + [FP._fmt(f[k]) for k in FP.FEATURES] + [FP._fmt(L[k]) for k in FP.LABELS]


def htf_row_strings(FH, c, f, L):
    row = {"setup_id": c["setup_id"], "tf": c["tf"], "side": c["side_s"], "T": FH.route.ft(c["T"]),
           "year": c["year"], "core_cb": c["core_cb"], "grade_cb": c["grade_cb"]}
    row.update(f)
    row.update(L)
    return [FH.fmt(row.get(k)) for k in FH.COLS]


def run_B(log, FP, FH, dp, dh, ind, cp, ch, sample, edge, quick) -> tuple[dict, dict, dict]:
    R = {}
    # full features + labels for every row; compare with the CSV text
    hp, pidx, prow = csv_index(F_PATH)
    hh, hidx, hrow = csv_index(F_HTF)
    R["path_header_ok"] = hp == FP.ID_COLS + FP.FEATURES + FP.LABELS
    R["htf_header_ok"] = hh == FH.COLS
    fpf, fhf = {}, {}
    bad_p, bad_h, bad_pc, bad_hc = 0, 0, Counter(), Counter()
    rows = cp if not quick else [c for c in cp if c["setup_id"] in set(sample + edge)]
    for c in rows:
        f, L = FP.features_for(c, dp), FP.labels_for(c, dp)
        fpf[c["setup_id"]] = f
        exp = path_row_strings(FP, c, f, L)
        got = pidx[c["setup_id"]]
        if exp != got:
            bad_p += 1
            for k, a, b in zip(hp, exp, got):
                if a != b:
                    bad_pc[k] += 1
    hc = {c["setup_id"]: c for c in ch}
    for c in rows:
        c2 = hc[c["setup_id"]]
        f, L = FH.features_for(c2, dh), FH.labels_for(c2, dh)
        fhf[c["setup_id"]] = f
        exp = htf_row_strings(FH, c2, f, L)
        got = hidx[c["setup_id"]]
        if exp != got:
            bad_h += 1
            for k, a, b in zip(hh, exp, got):
                if a != b:
                    bad_hc[k] += 1
    R["csv_rows_checked"] = len(rows)
    R["path_csv_rows_not_reproduced"] = bad_p
    R["path_csv_cols_not_reproduced"] = dict(bad_pc)
    R["htf_csv_rows_not_reproduced"] = bad_h
    R["htf_csv_cols_not_reproduced"] = dict(bad_hc)
    R["csv_row_order_equals_candidates"] = [r[0] for r in prow] == [c["setup_id"] for c in cp] == [r[0] for r in hrow]
    log(f"B0 CSV reproduction on {len(rows)} rows: path {bad_p} rows differ {dict(bad_pc)}; htf {bad_h} rows differ {dict(bad_hc)}")
    # builder truncate on every row
    pb, hb, pbc, hbc = 0, 0, Counter(), Counter()
    for c in rows:
        T = c["T"]
        d1 = diff_keys(fpf[c["setup_id"]], FP.features_for(c, FP.truncate(dp, T)), FP.FEATURES)
        if d1:
            pb += 1
            pbc.update(d1)
        c2 = hc[c["setup_id"]]
        d2 = diff_keys(fhf[c["setup_id"]], FH.features_for(c2, FH.truncate(dh, T)), FH.FEAT_COLS)
        if d2:
            hb += 1
            hbc.update(d2)
    R["builder_truncate_rows"] = len(rows)
    R["builder_truncate_path_rows_diff"] = pb
    R["builder_truncate_path_cols"] = dict(pbc)
    R["builder_truncate_htf_rows_diff"] = hb
    R["builder_truncate_htf_cols"] = dict(hbc)
    log(f"B1 builder truncate on {len(rows)} rows: path {pb} differ {dict(pbc)}; htf {hb} differ {dict(hbc)}")
    # independent strong truncate on sample + edge rows; compare with full features AND the CSV text
    cpi = {c["setup_id"]: c for c in cp}
    sp_, sh_, spc, shc, unk = 0, 0, Counter(), Counter(), 0
    vs_csv_p = vs_csv_h = 0
    t0 = _time.time()
    for n, sid in enumerate(sample + edge):
        c = cpi[sid]
        T = c["T"]
        pbars, hbars = ind.bars(T, strong=True)
        fP = FP.features_for(c, ind.path(T, pb=pbars))
        d1 = diff_keys(fpf[sid], fP, FP.FEATURES)
        if d1:
            sp_ += 1
            spc.update(d1)
        L = FP.labels_for(c, dp)
        if path_row_strings(FP, c, fP, L) != pidx[sid]:
            vs_csv_p += 1
        c2 = hc[sid]
        fH = FH.features_for(c2, ind.htf(T, hb=hbars))
        unk += ind.ev_zone_unknown
        d2 = diff_keys(fhf[sid], fH, FH.FEAT_COLS)
        if d2:
            sh_ += 1
            shc.update(d2)
        if htf_row_strings(FH, c2, fH, FH.labels_for(c2, dh)) != hidx[sid]:
            vs_csv_h += 1
        if (n + 1) % 100 == 0:
            log(f"   independent strong truncate: {n + 1}/{len(sample) + len(edge)} ({_time.time() - t0:.0f}s)")
    R["indep_strong_rows"] = len(sample) + len(edge)
    R["indep_strong_path_rows_diff"] = sp_
    R["indep_strong_path_cols"] = dict(spc)
    R["indep_strong_htf_rows_diff"] = sh_
    R["indep_strong_htf_cols"] = dict(shc)
    R["indep_strong_path_rows_differ_from_csv"] = vs_csv_p
    R["indep_strong_htf_rows_differ_from_csv"] = vs_csv_h
    R["indep_events_time_le_T_of_unknown_zone"] = unk
    log(f"B2 independent strong truncate on {len(sample) + len(edge)} rows: path {sp_} differ {dict(spc)}; "
        f"htf {sh_} differ {dict(shc)}; vs CSV path {vs_csv_p} htf {vs_csv_h}; events of unknown zones {unk}")
    return R, fpf, fhf


def _cmp_tree(a, b, path: str, out: list):
    """Structural equality of nested dict / attribute objects / numpy arrays / lists / scalars."""
    if hasattr(a, "__dict__") and not isinstance(a, (np.ndarray, type)):
        a = vars(a)
    if hasattr(b, "__dict__") and not isinstance(b, (np.ndarray, type)):
        b = vars(b)
    if isinstance(a, dict) or isinstance(b, dict):
        if not (isinstance(a, dict) and isinstance(b, dict)) or set(a) != set(b):
            out.append(f"{path}: keys differ {sorted(map(str, set(a) ^ set(b))) if isinstance(a, dict) and isinstance(b, dict) else type(b)}")
            return
        for k in a:
            _cmp_tree(a[k], b[k], f"{path}.{k}", out)
    elif isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        nan_ok = isinstance(a, np.ndarray) and a.dtype.kind == "f"
        if not (isinstance(a, np.ndarray) and isinstance(b, np.ndarray) and a.shape == b.shape
                and np.array_equal(a, b, equal_nan=nan_ok)):
            out.append(f"{path}: array differs ({getattr(a, 'shape', None)} vs {getattr(b, 'shape', None)})")
    elif isinstance(a, list) or isinstance(b, list):
        if list(a) != list(b):
            out.append(f"{path}: list differs")
    elif a != b:
        out.append(f"{path}: {a!r} != {b!r}")


def run_B3(log, FP, FH, dp, dh, ind, cp, rows_ids) -> dict:
    """Builder truncate() == independent cut, array by array (every array of the Data objects, incl. setups / zones /
    events / flips / pivots). Proves the builders' truncate cuts EVERYTHING by the rule, so B1 is not vacuous."""
    cpi = {c["setup_id"]: c for c in cp}
    bad_p, bad_h, where = 0, 0, Counter()
    sizes = Counter()

    def norm(S, big):
        """'not known' sentinel: B1 uses int64 max // 4, the own parse int64 max -> compare with one sentinel."""
        return {k: (np.where(v >= big, -9, v) if k.startswith("k_") else v) for k, v in S.items()}
    for sid in rows_ids:
        T = cpi[sid]["T"]
        pb, hb = ind.bars(T, strong=False)
        bp = FP.truncate(dp, T)
        mine_p = ind.path(T, pb=pb)
        out: list = []
        _cmp_tree(bp.bars, mine_p.bars, "path.bars", out)
        _cmp_tree(norm(bp.setups, FP.BIG), norm(mine_p.setups, FP.BIG), "path.setups", out)
        bad_p += bool(out)
        where.update(x.split(":")[0] for x in out)
        bh = FH.truncate(dh, T)
        mine_h = ind.htf(T, hb=hb)
        out = []
        for name in ("bars", "z", "ev", "fla", "flng", "piv", "st", "T_cut", "st_final"):
            _cmp_tree(getattr(bh, name), getattr(mine_h, name), f"htf.{name}", out)
        extra = set(vars(bh)) ^ set(vars(mine_h))
        if extra:
            out.append(f"htf: attributes differ {sorted(extra)}")
        bad_h += bool(out)
        where.update(x.split(":")[0] for x in out)
        # non-vacuous: the cut really removed rows of the future
        sizes["m1_rows_cut"] += len(dp.bars["M1"]["t"]) - len(bp.bars["M1"]["t"]) > 0
        sizes["setups_cut"] += dp.setups["n"] - bp.setups["n"] > 0
        sizes["zones_cut"] += len(dh.z.zid) - len(bh.z.zid) > 0
        sizes["events_cut"] += len(dh.ev.t) - len(bh.ev.t) > 0
    R = {"rows": len(rows_ids), "path_rows_struct_differ": bad_p, "htf_rows_struct_differ": bad_h,
         "where": dict(where.most_common(20)), "rows_where_future_was_cut": dict(sizes)}
    log(f"B3 truncate structure vs independent cut on {len(rows_ids)} rows: path {bad_p} differ, htf {bad_h} differ "
        f"{dict(where.most_common(8))}; future cut {dict(sizes)}")
    # self-test: an incomplete truncate must be flagged by this comparison
    st = {}
    for name, path, rep in (
            ("B1_truncate_keeps_setup_events_after_T", P_PATH,
             [('ok = S["k_" + g][:n] <= T', 'ok = S["k_" + g][:n] <= BIG')]),
            ("B2_truncate_keeps_pivots_after_T", P_HTF,
             [('k = int(np.searchsorted(a["known"], T, side="right"))', 'k = len(a["known"])')])):
        mod = load_module(path, "mut_" + name, rep)
        flagged = 0
        for sid in rows_ids[:40]:
            T = cpi[sid]["T"]
            pb, hb = ind.bars(T, strong=False)
            out = []
            if path == P_PATH:
                bp, mp = mod.truncate(dp, T), ind.path(T, pb=pb)
                _cmp_tree(norm(bp.setups, FP.BIG), norm(mp.setups, FP.BIG), "path.setups", out)
            else:
                _cmp_tree(mod.truncate(dh, T).piv, ind.htf(T, hb=hb).piv, "htf.piv", out)
            flagged += bool(out)
        st[name] = {"rows": min(40, len(rows_ids)), "flagged": flagged}
    R["self_test_incomplete_truncate"] = st
    log(f"B3 self-test (incomplete truncate must be flagged): {st}")
    return R


# ---------------------------------------------------------------- C: mutation tests
MUT_PATH = [
    ("P1_m5_bar_containing_T", "B1 counts M5 bars by open <= T (takes the M5 bar that contains T)",
     [('i5 = _ix(M5["ct"], T, "right")', 'i5 = _ix(M5["t"], T, "right")')], False),
    ("P2_spread_of_minute_T", "B1 spread_prev_R reads the M1 minute that opens at T",
     [('f["spread_prev_R"] = float(M1["sp"][k1 - 1]) / atr',
       'f["spread_prev_R"] = float(M1["sp"][min(k1, len(M1["sp"]) - 1)]) / atr')], False),
    ("P3_m1_event_known_at_open_SHARED", "B1 setup events resolved on M1 known at the M1 OPEN (no +60); shared by its truncate",
     [('np.where(m1 >= 0, m1 + 60,', 'np.where(m1 >= 0, m1,')], True),
    ("P4_day_so_far_includes_minute_T", "B1 d1_range_sofar_rel includes the minute that opens at T",
     [('(float(M1["h"][kd:k1].max()) - float(M1["l"][kd:k1].min()))',
       '(float(M1["h"][kd:k1 + 1].max()) - float(M1["l"][kd:k1 + 1].min()))')], False),
]
MUT_HTF = [
    ("H1_zone_events_until_T_plus_30min", "B2 zone state reads zone_events up to T + 30 min",
     [('k = s + int(np.searchsorted(ev.t[s:e], T, side="right"))',
       'k = s + int(np.searchsorted(ev.t[s:e], T + 1800, side="right"))')], False),
    ("H2_running_H4_bar", "B2 ncl() for H4 counts bars by open <= T (uses the running H4 bar)",
     [('return int(np.searchsorted(d.bars[tf]["t"], T - P[tf], side="right"))',
       'return int(np.searchsorted(d.bars[tf]["t"], T - (0 if tf == "H4" else P[tf]), side="right"))')], False),
    ("H3_pivot_at_bar_time", "B2 storyline uses pivots by bar_time instead of known_at",
     [('kh = int(np.searchsorted(hs["known"], T, side="right"))\n        kl = int(np.searchsorted(ls["known"], T, side="right"))',
       'kh = int(np.searchsorted(hs["t"], T, side="right"))\n        kl = int(np.searchsorted(ls["t"], T, side="right"))')], False),
    ("H4_htf_setup_ready_at_bar_open_SHARED", "B2 H1/H4 setups known at the OPEN of the ready bar; shared by its truncate",
     [('ready = np.array([route.pt(g(r, "ready_at")) for r in sel], dtype=np.int64)',
       'ready = np.array([route.pt(g(r, "ready_at")) - P[tf] for r in sel], dtype=np.int64)')], True),
]


def _safe(fn, *args):
    try:
        return fn(*args), None
    except Exception as e:                                   # a leak can also surface as a failed assertion
        return None, f"{type(e).__name__}: {str(e)[:120]}"


def _caught(full, err_full, other, err_other, keys) -> tuple[bool, bool]:
    """(differs, via_exception). Either side raising counts as a difference unless both raise the same error."""
    if err_full or err_other:
        return err_full != err_other, True
    return bool(diff_keys(full, other, keys)), False


def run_C(log, FP, FH, dp, dh, ind, cp, ch, rows_ids) -> dict:
    R = {}
    cpi = {c["setup_id"]: c for c in cp}
    chi = {c["setup_id"]: c for c in ch}
    plan = [(n, d_, r_, s_, "path") for n, d_, r_, s_ in MUT_PATH] + [(n, d_, r_, s_, "htf") for n, d_, r_, s_ in MUT_HTF]
    for name, desc, rep, shared, kind in plan:
        if kind == "path":
            mod = load_module(P_PATH, "mut_" + name, rep)
            d = mod.Data(dp.bars, mod._load_setups(mod.EXPORT)) if shared else dp
            keys, cands, mine = mod.FEATURES, cpi, ind.path
        else:
            mod = load_module(P_HTF, "mut_" + name, rep)
            if shared:
                d = mod.Data()
                for k, v in vars(dh).items():
                    setattr(d, k, v)
                d.st = mod.load_setups(mod.EXPORT)[0]
            else:
                d = dh
            keys, cands, mine = mod.FEAT_COLS, chi, ind.htf
        cb = cm = eb = em = 0
        errs = Counter()
        for sid in rows_ids:
            c = cands[sid]
            T = c["T"]
            full, e0 = _safe(mod.features_for, c, d)
            o1, e1 = _safe(mod.features_for, c, mod.truncate(d, T))
            o2, e2 = _safe(mod.features_for, c, mine(T))
            x, via = _caught(full, e0, o1, e1, keys)
            cb += x
            eb += x and via
            x, via = _caught(full, e0, o2, e2, keys)
            cm += x
            em += x and via
            for e in (e0, e1, e2):
                if e:
                    errs[e.split(":")[0]] += 1
        R[name] = {"what": desc, "shared_with_builder_truncate": shared, "rows": len(rows_ids),
                   "caught_by_builder_truncate": cb, "caught_by_independent_truncate": cm,
                   "of_which_via_exception_builder": eb, "of_which_via_exception_independent": em,
                   "exceptions": dict(errs)}
        log(f"C {name}: builder truncate caught {cb}/{len(rows_ids)} (exc {eb}), independent caught {cm}/{len(rows_ids)} "
            f"(exc {em}) {dict(errs)}")
    return R


# ---------------------------------------------------------------- D: mirror tests
def run_D(log, FP, FH, dp, dh, cp, ch, rows_ids, fpf) -> dict:
    R = {}
    dm = mirror_path(FP, dp)
    cpi = {c["setup_id"]: c for c in cp}
    bad, cols = 0, Counter()
    for sid in rows_ids:
        c = cpi[sid]
        mc = dict(c, side=-c["side"], A=-c["A"], B=-c["B"])
        fm, lm = FP.features_for(mc, dm), FP.labels_for(mc, dm)
        f, L = fpf[sid], FP.labels_for(c, dp)
        d = [k for k in FP.FEATURES if not same(-fm[k] if k == "ext_since_Abreak" else fm[k], f[k])]
        d += [k for k in FP.LABELS if not same(lm[k], L[k])]
        if d:
            bad += 1
            cols.update(d)
    R["path_rows"] = len(rows_ids)
    R["path_rows_diff"] = bad
    R["path_cols"] = dict(cols)
    del dm
    d0 = htf_zero_spread(FH, dh)
    dm = mirror_htf(FH, d0)
    chi = {c["setup_id"]: c for c in ch}
    flipstr = {"UP": "DOWN", "DOWN": "UP", "MIXED": "MIXED", "": ""}
    bad, cols = 0, Counter()
    for sid in rows_ids:
        c = chi[sid]
        mc = dict(c, side=-c["side"], A=-c["A"], B=-c["B"])
        f0, fm = FH.features_for(c, d0), FH.features_for(mc, dm)
        d = []
        for k in FH.FEAT_COLS:
            a, b = f0[k], fm[k]
            if k.endswith("_trend"):
                b = flipstr[b]
            elif k.endswith("_flipnet10") or k == "fill_proxy":
                b = -b
            if not same(a, b):
                d.append(k)
        if d:
            bad += 1
            cols.update(d)
    R["htf_rows"] = len(rows_ids)
    R["htf_rows_diff"] = bad
    R["htf_cols"] = dict(cols)
    log(f"D mirror: path {R['path_rows_diff']}/{len(rows_ids)} differ {R['path_cols']}; htf (spread 0) {bad}/{len(rows_ids)} differ {dict(cols)}")
    return R


# ---------------------------------------------------------------- G: candidate-field access
# Truncating the DATA cannot reveal a value copied from the candidate dict (candidates.csv also holds post-T fields:
# spread of minute T, through, result_R, ...). So: (1) record every key features_for reads from the candidate;
# (2) recompute with a dict holding only the allowed decision keys; (3) recompute with every other field perturbed.
B1_ALLOWED = ("setup_id", "T", "side", "A", "B")
B2_ALLOWED = ("T", "B", "side", "tf", "route_struct", "route_struct_fresh", "route_rare_fresh", "route_higher",
              "route_n_zones")            # route_* = route flags at T; E checks they equal B2's own causal recompute
MUT_CAND = [
    ("P5_spread_prev_copied_from_cand", "B1 spread_prev_R copies the candidate's minute-T spread_R", "path",
     [('f["spread_prev_R"] = float(M1["sp"][k1 - 1]) / atr', 'f["spread_prev_R"] = float(c["spread_R"])')]),
    ("H5_fill_proxy_reads_cand_through", "B2 fill_proxy shifted by the candidate's post-T through flag", "htf",
     [('fill = B + sp_prev if side > 0 else B', 'fill = (B + sp_prev if side > 0 else B) - side * 0.01 * c["through"]')]),
]


class TrackDict(dict):
    """dict that records every key read; bulk access (items/values/keys/iteration/copy) is recorded as '<bulk>'."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.read: set = set()

    def __getitem__(self, k):
        self.read.add(k)
        return super().__getitem__(k)

    def get(self, k, default=None):
        self.read.add(k)
        return super().get(k, default)

    def items(self):
        self.read.add("<bulk>")
        return super().items()

    def values(self):
        self.read.add("<bulk>")
        return super().values()

    def keys(self):
        self.read.add("<bulk>")
        return super().keys()

    def __iter__(self):
        self.read.add("<bulk>")
        return super().__iter__()

    def copy(self):
        self.read.add("<bulk>")
        return super().copy()


def perturb(c: dict, allowed) -> dict:
    """Every field outside `allowed` replaced by a different value of the same kind."""
    p = {}
    for k, v in c.items():
        if k in allowed:
            p[k] = v
        elif isinstance(v, (bool, np.bool_)):
            p[k] = not v
        elif isinstance(v, (int, np.integer)):
            p[k] = int(v) * 3 + 7
        elif isinstance(v, (float, np.floating)):
            p[k] = 5.0 if math.isnan(v) else float(v) * -3.7 + 11.0
        elif isinstance(v, str):
            p[k] = "X" + v[::-1]
        elif v is None:
            p[k] = 1
        else:
            p[k] = v
    return p


def _cand_probe(mod, data, c, allowed, keys, ref):
    """(extra keys read, minimal differs, perturbed differs) for one candidate, against reference features `ref`."""
    tc = TrackDict(c)
    f1, e1 = _safe(mod.features_for, tc, data)
    extra = sorted(str(k) for k in tc.read if k not in allowed)
    if e1 or diff_keys(ref, f1, keys):
        extra.append("<tracked-run-differs>")
    f2, e2 = _safe(mod.features_for, {k: c[k] for k in allowed if k in c}, data)
    f3, e3 = _safe(mod.features_for, perturb(c, allowed), data)
    return extra, bool(e2 or diff_keys(ref, f2, keys)), bool(e3 or diff_keys(ref, f3, keys)), (e2, e3)


def run_G(log, FP, FH, dp, dh, ind, cp, ch, fpf, fhf, rows_ids) -> dict:
    R = {}
    for tag, mod, data, cands, allowed, keys, ref in (("path", FP, dp, cp, B1_ALLOWED, FP.FEATURES, fpf),
                                                      ("htf", FH, dh, ch, B2_ALLOWED, FH.FEAT_COLS, fhf)):
        read_all, extra_rows, min_bad, pert_bad, errs = Counter(), 0, 0, 0, Counter()
        n = 0
        for c in cands:
            if c["setup_id"] not in ref:
                continue
            n += 1
            tc = TrackDict(c)
            mod.features_for(tc, data)
            read_all.update(tc.read)
            extra, mb, pb, (e2, e3) = _cand_probe(mod, data, c, allowed, keys, ref[c["setup_id"]])
            extra_rows += bool(extra)
            min_bad += mb
            pert_bad += pb
            for e in (e2, e3):
                if e:
                    errs[e.split(":")[0]] += 1
        R[tag] = {"rows": n, "allowed_keys": list(allowed), "keys_read": dict(read_all),
                  "keys_read_outside_allowed": sorted(str(k) for k in read_all if k not in allowed),
                  "rows_with_read_outside_allowed": extra_rows, "minimal_dict_rows_differ": min_bad,
                  "perturbed_post_fields_rows_differ": pert_bad, "exceptions": dict(errs)}
        log(f"G {tag}: keys read {dict(read_all)}; outside allowed {R[tag]['keys_read_outside_allowed']}; "
            f"minimal differ {min_bad}/{n}; perturbed differ {pert_bad}/{n}")
    # mutations that copy a post-T candidate field: truncation is blind, the access test is not
    cpi = {c["setup_id"]: c for c in cp}
    chi = {c["setup_id"]: c for c in ch}
    for name, desc, kind, rep in MUT_CAND:
        if kind == "path":
            mod = load_module(P_PATH, "mut_" + name, rep)
            data, cands, allowed, keys, mine = dp, cpi, B1_ALLOWED, mod.FEATURES, ind.path
        else:
            mod = load_module(P_HTF, "mut_" + name, rep)
            data, cands, allowed, keys, mine = dh, chi, B2_ALLOWED, mod.FEAT_COLS, ind.htf
        cb = cm = ga = gm = gp = 0
        for sid in rows_ids:
            c = cands[sid]
            T = c["T"]
            full, e0 = _safe(mod.features_for, c, data)
            o1, e1 = _safe(mod.features_for, c, mod.truncate(data, T))
            o2, e2 = _safe(mod.features_for, c, mine(T))
            cb += _caught(full, e0, o1, e1, keys)[0]
            cm += _caught(full, e0, o2, e2, keys)[0]
            extra, mb, pb, _ = _cand_probe(mod, data, c, allowed, keys, full)
            ga += bool(extra)
            gm += mb
            gp += pb
        R[name] = {"what": desc, "rows": len(rows_ids), "caught_by_builder_truncate": cb,
                   "caught_by_independent_truncate": cm, "caught_by_access_tracking": ga,
                   "caught_by_minimal_dict": gm, "caught_by_perturbation": gp}
        log(f"G {name}: builder truncate {cb}, independent truncate {cm}, access tracking {ga}, minimal dict {gm}, "
            f"perturbation {gp} (of {len(rows_ids)})")
    return R


# ---------------------------------------------------------------- V: verdict
def verdict(res: dict) -> list[dict]:
    """Every pass condition, evaluated in code. ok=False on any one => the tables are not accepted."""
    out = []

    def chk(name, ok, detail=""):
        out.append({"name": name, "ok": bool(ok), "detail": str(detail)[:600]})

    a = res["A_bars"]
    tf_ok = all(all(v for k, v in a[tf].items() if isinstance(v, bool) and k != "dropped_row_was_running_at_m1_end")
                for tf in HTF)
    chk("A1 bars, M5, ATR equal own build; prefix causal",
        a["m1_same_in_both_builders"] and a["m1_aligned_increasing"] and a["m1_path_ct_is_open_plus_60"]
        and a["m5_path_equals_own_build_and_atr"] and a["m5_htf_equals_own_build_and_atr"]
        and a["m5_path_ct_is_open_plus_300"] and tf_ok and not a["prefix_causality_failures"],
        f"prefix failures {a['prefix_causality_failures']}")
    s = res["A_setups"]
    bad = {tf: {k: v for k, v in d.items() if k != "rows" and not (k == "order_flag_nonzero" and tf in ("M15", "M30"))}
           for tf, d in s.items()}
    chk("A2 setups/candidates time semantics", not any(bad.values()), bad)
    pz = res["A_pivots_zones"]
    zb = {k: v for k, v in pz["zones"].items() if k not in ("rows_M30_to_D1", "route_set_zones", "route_set_fields_differ_from_raw")}
    chk("A3/A4 pivots known_at, zones known_at",
        all(v["known_at_not_close_of_bar_plus_3"] == 0 for v in pz["pivots"].values()) and not zb
        and pz["zones"]["route_set_fields_differ_from_raw"] == 0, {"zones_bad": zb})
    e = res["A_events"]
    chk("A5 zone_events time = bar close, B2 arrays = raw stream",
        e["b2_event_arrays_equal_raw_stream"] and e["invalid_without_flip"] == 0 and e["flip_epoch_sequence_bad"] == 0
        and e["touch_first_duplicate_epoch"] == 0 and all(
            v["not_aligned_to_bar_close"] == 0 and v["bar_opens_before_known_at"] == 0
            and v["touch_bar_ending_at_time_no_touch(tol)"] == 0 and v["flip_close_not_beyond(tol)"] == 0
            for v in e["by_tf"].values()), "")
    b = res["B_truncation"]
    chk("B0 CSV reproduced cell for cell", b["path_header_ok"] and b["htf_header_ok"] and b["path_csv_rows_not_reproduced"] == 0
        and b["htf_csv_rows_not_reproduced"] == 0 and b["csv_row_order_equals_candidates"],
        f"path {b['path_csv_cols_not_reproduced']} htf {b['htf_csv_cols_not_reproduced']}")
    chk("B1 builder truncate: 0 rows differ", b["builder_truncate_path_rows_diff"] == 0 and b["builder_truncate_htf_rows_diff"] == 0,
        f"rows {b['builder_truncate_rows']}; path {b['builder_truncate_path_cols']} htf {b['builder_truncate_htf_cols']}")
    chk("B2 independent strong truncate: 0 rows differ (and = CSV)",
        b["indep_strong_path_rows_diff"] == 0 and b["indep_strong_htf_rows_diff"] == 0
        and b["indep_strong_path_rows_differ_from_csv"] == 0 and b["indep_strong_htf_rows_differ_from_csv"] == 0
        and b["indep_events_time_le_T_of_unknown_zone"] == 0,
        f"rows {b['indep_strong_rows']}; path {b['indep_strong_path_cols']} htf {b['indep_strong_htf_cols']}")
    b3 = res["B3_truncate_structure"]
    chk("B3 builder truncate() = independent cut, every array", b3["path_rows_struct_differ"] == 0
        and b3["htf_rows_struct_differ"] == 0 and all(v == b3["rows"] for v in b3["rows_where_future_was_cut"].values())
        and all(v["flagged"] > 0 for v in b3["self_test_incomplete_truncate"].values()), b3)
    cm = res["C_mutation"]
    chk("C mutations caught (independent always; builder unless shared)",
        all(v["caught_by_independent_truncate"] > 0 and (v["shared_with_builder_truncate"] or v["caught_by_builder_truncate"] > 0)
            for v in cm.values()),
        {k: (v["caught_by_builder_truncate"], v["caught_by_independent_truncate"]) for k, v in cm.items()})
    d = res["D_mirror"]
    chk("D mirror: 0 rows differ", d["path_rows_diff"] == 0 and d["htf_rows_diff"] == 0, d)
    E = res["E_sanity"]
    f_ok = all(v["rows"] == 4897 and v["unique_ids"] == 4897 and v["ids_equal_candidates_M15"] and not v["duplicate_col_names"]
               and v["short_rows"] == 0 and not v["cols_all_empty"] for v in E["files"].values())
    chk("E files complete (4,897 rows, ids, no empty column)", f_ok,
        {k: (v["rows"], v["cols"], v["cols_all_empty"]) for k, v in E["files"].items()})
    rf = E["htf_route_flags_match_of_4897"]
    chk("E B2 route flags 4,897/4,897", all(rf[k] == 4897 for k in ("struct", "struct_fresh", "rare_fresh", "higher", "n_zones",
                                                                     "grade_cb", "core_cb", "route_copies_equal", "grade_recomputed"))
        and rf["atr_prev_max_abs_diff_vs_candidates"] <= 1e-6, rf)
    chk("E B1 post_path recomputed, sums 4,897 / 1,067", E["post_path_recomputed_mismatch"] == 0
        and E["post_path_sums"] == {"all": 4897, "core": 1067}, E["post_path_counts"])
    chk("E labels equal candidates 4,897/4,897", all(v == 4897 for v in E["labels_equal_candidates_of_4897"].values()),
        E["labels_equal_candidates_of_4897"])
    nm = E["column_naming"]
    chk("E naming: decision columns never post-T, labels all post_",
        all(v["header_is_id_feat_lab"] and not v["decision_cols_named_post"] and not v["label_cols_not_post"]
            and not v["decision_cols_with_candidates_post_name"] for v in nm.values())
        and not E["post_spread_R_vs_spread_prev_R"]["spread_R_in_feat_path_header"]
        and not E["post_spread_R_vs_spread_prev_R"]["result_R_in_feat_path_header"], nm)
    chk("E leak screen 2023-2024: no |rho| > 0.25", not E["leak_screen_2023_2024"]["flag_abs_rho_gt_0.25"],
        E["leak_screen_2023_2024"]["top15"][:3])
    g = res["G_cand_access"]
    chk("G features read only allowed candidate keys; minimal and perturbed dicts give equal features",
        all(not g[t]["keys_read_outside_allowed"] and g[t]["rows_with_read_outside_allowed"] == 0
            and g[t]["minimal_dict_rows_differ"] == 0 and g[t]["perturbed_post_fields_rows_differ"] == 0 and g[t]["rows"] == 4897
            for t in ("path", "htf")),
        {t: (g[t]["keys_read"], g[t]["minimal_dict_rows_differ"], g[t]["perturbed_post_fields_rows_differ"]) for t in ("path", "htf")})
    chk("G candidate-copy mutations caught by the access test",
        all(g[n]["caught_by_access_tracking"] == g[n]["rows"] and g[n]["caught_by_minimal_dict"] == g[n]["rows"]
            for n, *_ in MUT_CAND),
        {n: {k: v for k, v in g[n].items() if k.startswith("caught")} for n, *_ in MUT_CAND})
    return out


# ---------------------------------------------------------------- E/F: sanity on the CSV files
SIGNED = ["b1_body_atr15", "b2_body_atr15", "b1_engulf", "b2_engulf", "b1_body_break", "b2_body_break", "b1_momo",
          "b2_momo", "pull_atr", "ext_beyondA_atr", "m1_last5_move_atr", "n_m5_toward6", "last_m5_momo",
          "zone_bodyfar_atr", "h1_last_dir_al", "h4_last_dir_al", "d1_last_dir_al", "h1_mom_al", "h4_mom_al", "d1_mom_al",
          "h1_trend_al", "h4_trend_al", "d1_trend_al", "h1_flipnet10_al", "h4_flipnet10_al", "d1_flipnet10_al",
          "h1_lastflip_al", "h4_lastflip_al", "d1_lastflip_al", "h1_411_last_al", "h4_411_last_al", "ss_n", "op_n"]


def fnum(s: str) -> float:
    try:
        return float(s)
    except ValueError:
        return NAN


def rankavg(x: np.ndarray) -> np.ndarray:
    """Average ranks (ties share the mean rank)."""
    u, inv, cnt = np.unique(x, return_inverse=True, return_counts=True)
    cum = np.cumsum(cnt)
    return ((cum - cnt + cum - 1) / 2.0)[inv]


def check_spread_source(log, dp, cp) -> dict:
    """Which M1 minute does candidates.csv 'spread' come from? (minute T = not closed at T)."""
    M1 = dp.bars["M1"]
    eq_T = eq_prev = 0
    for c in cp:
        m = int(np.searchsorted(M1["t"], c["T"]))
        assert int(M1["t"][m]) == c["T"]
        eq_T += abs(float(M1["sp"][m]) - c["spread"]) <= 5e-4
        eq_prev += abs(float(M1["sp"][m - 1]) - c["spread"]) <= 5e-4
    R = {"rows": len(cp), "spread_equals_minute_T": eq_T, "spread_equals_minute_T_minus_1": eq_prev}
    log(f"F spread source: {R}")
    return R


def run_E(log, FP, FH) -> dict:
    R = {}
    FP_COLS = {"id": list(FP.ID_COLS), "feat": list(FP.FEATURES), "lab": list(FP.LABELS)}
    FH_COLS = {"id": list(FH.KEY_COLS), "feat": list(FH.FEAT_COLS), "lab": list(FH.LABEL_COLS)}
    ch_, cr = read_csv_cols(CANDS)
    cix = {k: i for i, k in enumerate(ch_)}
    cr = [r for r in cr if r[cix["tf"]] == "M15"]
    cand = {r[0]: r for r in cr}
    out = {}
    tabs = {}
    for name, path in (("feat_path", F_PATH), ("feat_htf", F_HTF)):
        head, rows = read_csv_cols(path)
        ix = {k: i for i, k in enumerate(head)}
        ids = [r[0] for r in rows]
        yr = np.array([int(r[ix["year"]]) for r in rows])
        info = {"rows": len(rows), "cols": len(head), "unique_ids": len(set(ids)),
                "ids_equal_candidates_M15": ids == [r[0] for r in cr],
                "duplicate_col_names": [k for k, v in Counter(head).items() if v > 1],
                "short_rows": sum(1 for r in rows if len(r) != len(head))}
        nan_cols, const_cols, all_empty = {}, [], []
        for k in head:
            col = [r[ix[k]] for r in rows]
            emp = np.array([v == "" for v in col])
            if emp.all():
                all_empty.append(k)
            elif emp.any():
                nan_cols[k] = {"all": round(float(emp.mean()), 4),
                               **{str(y): round(float(emp[yr == y].mean()), 4) for y in YEARS}}
            if len(set(col)) == 1:
                const_cols.append(k)
        info["cols_with_empty_cells"] = nan_cols
        info["cols_all_empty"] = all_empty
        info["constant_cols"] = const_cols
        out[name] = info
        tabs[name] = (head, ix, rows)
    R["files"] = out
    # route flags (B2) and copies
    head, ix, rows = tabs["feat_htf"]
    rf = {}
    for k in ("struct", "struct_fresh", "rare_fresh", "higher", "n_zones", "grade_cb", "core_cb"):
        rf[k] = sum(1 for r in rows if int(r[ix[k]]) == int(cand[r[0]][cix[k]]))
    rf["route_copies_equal"] = sum(1 for r in rows if all(int(r[ix["route_" + k]]) == int(cand[r[0]][cix[k]])
                                                         for k in ("struct", "struct_fresh", "rare_fresh", "higher", "n_zones")))
    rf["grade_recomputed"] = sum(1 for r in rows if int(int(r[ix["struct_fresh"]]) and int(r[ix["rare_fresh"]]) and
                                                       int(r[ix["higher"]])) == int(cand[r[0]][cix["grade_cb"]]))
    rf["atr_prev_max_abs_diff_vs_candidates"] = max(abs(fnum(r[ix["atr_prev"]]) - fnum(cand[r[0]][cix["atr_prev"]])) for r in rows)
    rf["chk_replay_ok_zero_rows"] = sum(1 for r in rows if r[ix["chk_replay_ok"]] == "0")
    R["htf_route_flags_match_of_4897"] = rf
    # B1 post_path recomputed from candidates.csv
    head, ix, rows = tabs["feat_path"]
    bad = 0
    cnt = {"all": Counter(), "core": Counter()}
    for r in rows:
        cr_ = cand[r[0]]
        kind, mfe = cr_[cix["exit_kind"]], float(cr_[cix["mfe_R"]])
        mins = (ptime(cr_[cix["t_exit"]]) - ptime(cr_[cix["T"]])) // 60
        p = ("WIN" if kind == "TP" else "TIMEOUT" if kind == "TIMEOUT" else "STOP_REACT" if mfe >= 0.5
             else "STOP_FAST" if mins < 5 else "STOP_SLOW")
        bad += p != r[ix["post_path"]]
        cnt["all"][r[ix["post_path"]]] += 1
        if r[ix["core_cb"]] == "1":
            cnt["core"][r[ix["post_path"]]] += 1
    R["post_path_recomputed_mismatch"] = bad
    R["post_path_counts"] = {k: dict(v) for k, v in cnt.items()}
    R["post_path_sums"] = {k: sum(v.values()) for k, v in cnt.items()}
    # labels copied from candidates
    lab = {}
    for name in ("feat_path", "feat_htf"):
        head, ix, rows = tabs[name]
        pairs = [("post_result_R", "result_R"), ("post_mfe_R", "mfe_R"), ("post_mae_R", "mae_R"),
                 ("post_exit_kind", "exit_kind"), ("post_through", "through")]
        if name == "feat_path":
            pairs.append(("post_spread_R", "spread_R"))
        for k, ck in pairs:
            ok = sum(1 for r in rows if (r[ix[k]] == cand[r[0]][cix[ck]]) or
                     (abs(fnum(r[ix[k]]) - fnum(cand[r[0]][cix[ck]])) <= 1e-6 * max(1.0, abs(fnum(cand[r[0]][cix[ck]])))))
            lab[f"{name}.{k}"] = ok
    R["labels_equal_candidates_of_4897"] = lab
    # column naming: key columns + decision features + post_ labels, nothing else; no decision column named post_
    # and none of the candidates.csv post-T names (result_R, spread_R, ...) left as a decision column
    nm = {}
    for name, keys, feats, labs in (("feat_path", FP_COLS["id"], FP_COLS["feat"], FP_COLS["lab"]),
                                    ("feat_htf", FH_COLS["id"], FH_COLS["feat"], FH_COLS["lab"])):
        head = tabs[name][0]
        nm[name] = {"header_is_id_feat_lab": head == keys + feats + labs,
                    "decision_cols_named_post": [k for k in keys + feats if k.startswith("post_")],
                    "label_cols_not_post": [k for k in labs if not k.startswith("post_")],
                    "decision_cols_with_candidates_post_name": [k for k in keys + feats if k in CAND_POST]}
    R["column_naming"] = nm
    # BUY/SELL comparison of aligned / signed features (descriptive, no outcome)
    sym = {}
    for name in ("feat_path", "feat_htf"):
        head, ix, rows = tabs[name]
        side = np.array([r[ix["side"]] for r in rows])
        yr = np.array([int(r[ix["year"]]) for r in rows])
        for k in SIGNED:
            if k not in ix:
                continue
            v = np.array([fnum(r[ix[k]]) for r in rows])
            ok = ~np.isnan(v)
            sd = float(np.nanstd(v)) or 1.0
            row = {}
            for y in YEARS + ("all",):
                m = ok if y == "all" else ok & (yr == y)
                b, s = v[m & (side == "BUY")], v[m & (side == "SELL")]
                row[str(y)] = [round(float(b.mean()), 3) if len(b) else None, round(float(s.mean()), 3) if len(s) else None]
            b, s = v[ok & (side == "BUY")], v[ok & (side == "SELL")]
            row["std_diff"] = round((float(b.mean()) - float(s.mean())) / sd, 3)
            row["opposite_sign"] = bool(b.mean() * s.mean() < 0 and abs(b.mean() - s.mean()) > 0.5 * sd)
            sym[k] = row
    R["buy_sell_means"] = sym
    # F: post_spread_R (minute T, label) vs spread_prev_R (last closed minute, decision); fresh_after_T rows
    head, ix, rows = tabs["feat_path"]
    a = np.array([fnum(r[ix["post_spread_R"]]) for r in rows])
    b = np.array([fnum(r[ix["spread_prev_R"]]) for r in rows])
    dd = a - b
    sp = {"rows_differ": int(np.count_nonzero(np.abs(dd) > 1e-9)), "share_differ": round(float(np.mean(np.abs(dd) > 1e-9)), 4),
          "mean_abs_diff_R": round(float(np.abs(dd).mean()), 5), "max_abs_diff_R": round(float(np.abs(dd).max()), 4),
          "spread_R_in_feat_path_header": "spread_R" in ix, "result_R_in_feat_path_header": "result_R" in ix}
    R["post_spread_R_vs_spread_prev_R"] = sp
    fa = np.array([r[ix["fresh_after_T"]] == "1" for r in rows])
    core = np.array([r[ix["core_cb"]] == "1" for r in rows])
    R["fresh_after_T_rows"] = {"all": int(fa.sum()), "core": int((fa & core).sum())}
    # leakage screen (DISCOVERY 2023+2024 only): Spearman |rho| of every numeric decision column with post-T outcomes
    scr, n_tests = [], 0
    for name in ("feat_path", "feat_htf"):
        head, ix_, rows_ = tabs[name]
        yr_ = np.array([int(r[ix_["year"]]) for r in rows_])
        disc = (yr_ == 2023) | (yr_ == 2024)
        tgt = {k: np.array([fnum(r[ix_[k]]) for r in rows_]) for k in ("post_result_R", "post_through")}
        for k in head:
            if k.startswith("post_") or k in ("setup_id", "tf", "side", "T", "year", "result_R"):
                continue
            v = np.array([fnum(r[ix_[k]]) for r in rows_])
            ok = disc & ~np.isnan(v)
            if ok.sum() < 200 or np.nanstd(v[ok]) == 0:
                continue
            for tk, tv in tgt.items():
                m = ok & ~np.isnan(tv)
                n_tests += 1
                rho = float(np.corrcoef(rankavg(v[m]), rankavg(tv[m]))[0, 1])
                scr.append((abs(rho), rho, f"{name}.{k}", tk, int(m.sum())))
    scr.sort(reverse=True)
    R["leak_screen_2023_2024"] = {"tests": n_tests, "flag_abs_rho_gt_0.25": [s[1:] for s in scr if s[0] > 0.25],
                                  "top15": [[round(s[1], 4), s[2], s[3], s[4]] for s in scr[:15]]}
    log(f"E files {[(k, v['rows'], v['cols']) for k, v in out.items()]}; route flags {rf}; post_path mismatch {bad} "
        f"{R['post_path_sums']}; labels {lab}; naming {nm}; post_spread_R vs spread_prev_R {sp}")
    return R


def group_stats(T: np.ndarray, R: np.ndarray, rng_seed: int = SEED, reps: int = 2000) -> dict:
    """n, mean R, win rate, max drawdown (R, trades in time order), 95% CI of the mean (bootstrap over days)."""
    if len(R) == 0:
        return {"n": 0}
    o = np.argsort(T, kind="stable")
    r = R[o]
    eq = np.cumsum(r)
    dd = float(np.max(np.maximum.accumulate(np.r_[0.0, eq]) - np.r_[0.0, eq]))
    day = T // 86400
    u, inv = np.unique(day, return_inverse=True)
    s = np.bincount(inv, weights=R)
    n = np.bincount(inv).astype(float)
    rng = np.random.default_rng(rng_seed)
    idx = rng.integers(0, len(u), size=(reps, len(u)))
    m = s[idx].sum(1) / n[idx].sum(1)
    return {"n": int(len(R)), "mean_R": round(float(R.mean()), 4), "win": round(float(np.mean(R > 0)), 4),
            "max_dd_R": round(dd, 2), "ci95": [round(float(np.percentile(m, 2.5)), 4), round(float(np.percentile(m, 97.5)), 4)],
            "days": int(len(u))}


def spread_evidence(log) -> dict:
    """Round-1 leak diagnostic (minute-T spread, now the label post_spread_R): groups by spread of minute T vs last
    closed minute (all M15 rows, core)."""
    head, rows = read_csv_cols(F_PATH)
    ix = {k: i for i, k in enumerate(head)}
    T = np.array([ptime(r[ix["T"]]) for r in rows], dtype=np.int64)
    yr = np.array([int(r[ix["year"]]) for r in rows])
    R = np.array([float(r[ix["post_result_R"]]) for r in rows])
    d = np.array([float(r[ix["post_spread_R"]]) - float(r[ix["spread_prev_R"]]) for r in rows])
    core = np.array([r[ix["core_cb"]] == "1" for r in rows])
    out = {}
    for sel_name, sel in (("all_M15", np.ones(len(rows), bool)), ("core", core)):
        for g, m in (("minute_T_wider", d > 1e-9), ("minute_T_narrower", d < -1e-9), ("equal", np.abs(d) <= 1e-9)):
            for y in YEARS + ("all",):
                mm = sel & m & ((yr == y) if y != "all" else True)
                out[f"{sel_name}|{g}|{y}"] = group_stats(T[mm], R[mm])
    log("spread evidence: " + "; ".join(f"{k}: n={v['n']} mean={v.get('mean_R')}" for k, v in out.items() if k.endswith("|all")))
    return out


# ---------------------------------------------------------------- join
CAND_POST =("fresh_at", "spread", "spread_R", "through", "through_known", "fill", "sl", "tp", "result_R", "mfe_R",
             "mae_R", "t_2r", "t_exit", "exit_kind")


def join(log) -> dict:
    ch_, cr = read_csv_cols(CANDS)
    cix = {k: i for i, k in enumerate(ch_)}
    cr = [r for r in cr if r[cix["tf"]] == "M15"]
    names = [("post_" + k if k in CAND_POST else k) for k in ch_]
    cols = [[r[i] for r in cr] for i in range(len(ch_))]
    orig = {k: i for i, k in enumerate(ch_)}
    order = [r[0] for r in cr]
    dropped, renamed = [], []

    def equal_cols(a, b):
        for x, y in zip(a, b):
            if x == y:
                continue
            fx, fy = fnum(x), fnum(y)
            if math.isnan(fx) or math.isnan(fy) or abs(fx - fy) > 1e-6 * max(1.0, abs(fx), abs(fy)):
                return False
        return True

    for tag, path in (("f1", F_PATH), ("f2", F_HTF)):
        head, rows = read_csv_cols(path)
        idx = {r[0]: r for r in rows}
        rr = [idx[s] for s in order]
        for i, k in enumerate(head):
            col = [r[i] for r in rr]
            if k == "setup_id":
                continue
            if k.startswith("route_") and k[6:] in orig and equal_cols(col, cols[orig[k[6:]]]):
                dropped.append(f"{tag}:{k} (= candidates {k[6:]})")
                continue
            if k in orig:                                        # same name as a candidates.csv column
                if equal_cols(col, cols[orig[k]]):
                    dropped.append(f"{tag}:{k} (= candidates {k}, joined as {names[orig[k]]})")
                    continue
                names.append(f"{tag}_{k}")
                renamed.append(f"{tag}:{k} -> {tag}_{k} (differs from candidates {k})")
                cols.append(col)
                continue
            if k in names:                                       # same name as an earlier joined column
                j = names.index(k)
                if equal_cols(col, cols[j]):
                    dropped.append(f"{tag}:{k} (= joined {k})")
                    continue
                names.append(f"{tag}_{k}")
                renamed.append(f"{tag}:{k} -> {tag}_{k}")
                cols.append(col)
                continue
            names.append(k)
            cols.append(col)
    assert len(names) == len(set(names))
    with open(OUT / "joined.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";", lineterminator="\n")
        w.writerow(names)
        for i in range(len(order)):
            w.writerow([c[i] for c in cols])
    log(f"joined.csv: {len(order)} rows x {len(names)} cols; dropped {len(dropped)}; renamed {len(renamed)}")
    info = {"rows": len(order), "cols": len(names), "names": names, "dropped": dropped, "renamed": renamed,
            "n_cand": len(ch_), "n_f1": len(read_csv_cols(F_PATH)[0]), "n_f2": len(read_csv_cols(F_HTF)[0])}
    (OUT / "joined_README.md").write_text(joined_readme(info), encoding="utf-8")
    log("joined_README.md written")
    return info


def joined_readme(info: dict) -> str:
    names = info["names"]
    post = [k for k in names if k.startswith("post_")]
    L = ["# joined.csv — bảng gộp ứng viên M15 + đặc trưng r38", "",
         f"- {info['rows']} dòng, mỗi dòng là một ứng viên M15 (cùng thứ tự với `local/r411-causal-v2-route/run2/candidates.csv`). "
         f"{info['cols']} cột. Dấu `;`. Ô trống = không có giá trị.",
         "- Nguồn: mọi cột của candidates.csv (dòng M15), rồi cột của `feat_path.csv` (B1), rồi cột của `feat_htf.csv` (B2). "
         "Khóa nối: `setup_id`.",
         "- Script: `scripts/research-r411-causal-v2-r38-verify.py --join` (chỉ chạy sau khi kiểm tra V đạt; xem `verify_report.md`).",
         "", "## Luật dùng cột", "",
         "- T = giờ mở phút M1 của điểm vào (giờ quyết định).",
         "- Cột KHÔNG có tiền tố `post_` là dữ liệu biết tại T. Chỉ những cột này được làm đầu vào quyết định.",
         "- Cột có tiền tố `post_` là kết quả sau T. Chỉ dùng làm nhãn. Không bao giờ dùng để lọc điểm vào.",
         "- Chia dữ liệu: KHÁM PHÁ = 2023 + 2024; KIỂM CHỨNG = 2025; GIỮ LẠI = 2026 (tháng 1–9) và tick 2026.",
         "", "## Cột của candidates.csv đã đổi tên (sau T)", "",
         "| Tên gốc | Tên trong joined | Vì sao |", "|---|---|---|",
         "| fresh_at | post_fresh_at | Giờ biết phá A. Sau T ở 268 dòng `fresh_after_T` = 1. Đầu vào đúng: `fresh_after_T`, `min_breakA_to_T` |",
         "| spread, spread_R | post_spread, post_spread_R | Spread MT5 lưu cho chính phút T (phút chưa đóng tại T). Là chi phí của benchmark. Đầu vào đúng: `spread_prev_R` (B1) hoặc `sp_prev` (B2) |",
         "| fill, sl, tp | post_fill, post_sl, post_tp | Giá khớp/dừng lỗ/chốt lời của benchmark; BUY dùng spread của phút T |",
         "| through, through_known | post_through, post_through_known | Nến M5 chứa T đóng xuyên B; chỉ biết khi nến đó đóng |",
         "| result_R, mfe_R, mae_R, exit_kind, t_2r, t_exit | post_… | Kết quả benchmark (khớp B, dừng lỗ 1 ATR5, chốt lời 2R, 240 phút) |",
         "", "## Cột bị bỏ vì trùng", ""]
    L += [f"- {x}" for x in info["dropped"]] or ["- (không có)"]
    if info["renamed"]:
        L += ["", "## Cột đổi tên vì trùng tên nhưng khác giá trị", ""] + [f"- {x}" for x in info["renamed"]]
    L += ["", "## Lưu ý khi phân tích", "",
          "- 268 dòng `fresh_after_T` = 1 (2 dòng trong lõi): phá A và chạm B trong cùng phút T. Việc dòng này là ứng viên "
          "dựa vào giá đóng của phút T (sau T). Bot thật tại T chưa thấy setup FRESH. Nên tách riêng hoặc bỏ khi so nhóm.",
          "- `entry_how` = `touch_m1` nghĩa là phá A nằm trong cùng nến M15 với lần chạm; ở 268 dòng trên nó cũng mang thông tin sau T.",
          "- `open5_i` là giá mở nến M5 chứa T. Ở 1.160 dòng T là phút đầu nến M5, nên đây là giá mở của chính phút T "
          "(tick đầu tiên lúc T, biết đúng tại T, không phải nến đã đóng). Cổng `approach` của route dùng giá này. "
          "Chỉ 14 dòng (đều ngoài lõi) có `approach` = 0 vì giá mở phút T đã ở phía sai của B trong khi `close5_prev` ở phía đúng.",
          "- Spread quyết định: `spread_prev_R` (B1, theo atr_prev) hoặc `sp_prev` (B2, đơn vị giá) — phút M1 đã đóng cuối. "
          "`post_spread_R` là spread của phút T (nhãn, chi phí benchmark).",
          "- `zone_far_atr` luôn bằng `b_range_atr` (B là râu gần của nến B). Dùng `zone_bodyfar_atr` nếu cần mép thân.",
          "- `chk_replay_ok` = 0 ở 25 dòng: lệch làm tròn 3 số lẻ của vùng CLUSTER; vai/Fresh vẫn lấy từ zone_events.",
          "- `warmup_short` = 1: đầu năm 2023, cửa sổ ATR D1 / H1 60 ngày chưa đủ.",
          "- Cột route (`core_cb`, `grade_cb`, `approach`, `burst`, `road_*`, `fail_pre_*`, `dedup_*`, `risk_scale`, `rg_*`) "
          "là cổng của route causal-v2 tại T (SPEC mục 44).",
          "- Định nghĩa từng cột: `feat_path_definitions.md`, `feat_htf_definitions.md`, SPEC R411 mục 44.",
          "", f"## Danh sách cột sau T ({len(post)})", "", ", ".join(f"`{k}`" for k in post), ""]
    return "\n".join(L)


# ---------------------------------------------------------------- main
def pick_rows(cp, fpath_rows, quick):
    rng = np.random.default_rng(SEED)
    by_year = {y: [c["setup_id"] for c in cp if c["year"] == y] for y in YEARS}
    per = 5 if quick else 75
    sample = []
    for y in YEARS:
        sample += [by_year[y][i] for i in sorted(rng.choice(len(by_year[y]), per, replace=False))]
    head, rows = fpath_rows
    ix = {k: i for i, k in enumerate(head)}
    sset = set(sample)
    groups = {
        "fresh_after_T": lambda r: r[ix["fresh_after_T"]] == "1",
        "breakA_bar_open_at_T": lambda r: r[ix["fresh_after_T"]] == "0" and r[ix["b2_closed"]] == "0",
        "T_first_minute_of_H4": lambda r: ptime(r[ix["T"]]) % 14400 == 0,
        "T_first_minute_of_H1": lambda r: ptime(r[ix["T"]]) % 3600 == 0 and ptime(r[ix["T"]]) % 14400 != 0,
        "no_closed_minute_today": lambda r: r[ix["d1_range_sofar_rel"]] == "",
    }
    edge, edge_info = [], {}
    for g, cond in groups.items():
        pool = [r[0] for r in rows if cond(r) and r[0] not in sset and r[0] not in edge]
        k = min(len(pool), 3 if quick else 25)
        take = [pool[i] for i in sorted(rng.choice(len(pool), k, replace=False))] if k else []
        edge += take
        edge_info[g] = {"pool": len(pool), "taken": len(take)}
    return sample, edge, edge_info


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="debug: tiny sample, CSV/truncate on sample rows only")
    ap.add_argument("--join", action="store_true", help="write joined.csv + joined_README.md only (after a pass)")
    ap.add_argument("--spread-evidence", action="store_true", help="per-year stats of the spread_R leak diagnostic")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    log = Log()
    if a.spread_evidence:
        out = spread_evidence(log)
        (OUT / "verify_spread_evidence.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
        return 0
    if a.join:
        vr = OUT / "verify_results.json"
        if not vr.exists() or json.loads(vr.read_text(encoding="utf-8")).get("pass") is not True:
            print("refuse: verify_results.json has no pass = true (run the checks first)", file=sys.stderr)
            return 2
        info = join(log)
        (OUT / "joined_columns.json").write_text(json.dumps(info, indent=1, ensure_ascii=False), encoding="utf-8")
        return 0
    FP = load_module(P_PATH, "r38_fp")
    FH = load_module(P_HTF, "r38_fh")
    dp = FP.load_data()
    log("path data loaded")
    dh = FH.load_data(log=log)
    cp = FP.load_candidates()
    ch = dh.cands
    assert [c["setup_id"] for c in cp] == [c["setup_id"] for c in ch] and len({c["setup_id"] for c in cp}) == len(cp)
    log(f"candidates M15: {len(cp)} (unique ids)")
    rng = np.random.default_rng(SEED)
    res: dict = {"quick": a.quick}
    res["A_bars"] = check_A_bars(log, FP, FH, dp, dh, rng)
    FP_atr = res["A_bars"].pop("_FP_atr")
    ix, srows = read_setups_raw()
    ch_, cr = read_csv_cols(CANDS)
    cix = {k: i for i, k in enumerate(ch_)}
    res["A_setups"] = check_A_setups(log, dh, ix, srows, [r for r in cr if r[cix["tf"]] == "M15"], cix)
    res["A_pivots_zones"] = check_A_pivots_zones(log, dh)
    res["A_events"] = check_A_events(log, dh)
    ms = build_my_setups(ix, srows)
    ind = Indep(FP, FH, dh, ms)
    ind.FP_atr = FP_atr
    sample, edge, edge_info = pick_rows(cp, read_csv_cols(F_PATH), a.quick)
    res["sample"] = {"stratified_by_year": len(sample), "edge": len(edge), "edge_groups": edge_info, "seed": SEED,
                     "sample_ids": sample, "edge_ids": edge}
    log(f"sample {len(sample)} + edge {len(edge)} {edge_info}")
    rb, fpf, fhf = run_B(log, FP, FH, dp, dh, ind, cp, ch, sample, edge, a.quick)
    res["B_truncation"] = rb
    res["B3_truncate_structure"] = run_B3(log, FP, FH, dp, dh, ind, cp, sample + edge)
    res["C_mutation"] = run_C(log, FP, FH, dp, dh, ind, cp, ch, sample + edge)
    res["D_mirror"] = run_D(log, FP, FH, dp, dh, cp, ch, sample + edge, fpf)
    res["E_sanity"] = run_E(log, FP, FH)
    res["F_spread_source"] = check_spread_source(log, dp, cp)
    res["G_cand_access"] = run_G(log, FP, FH, dp, dh, ind, cp, ch, fpf, fhf, sample + edge)
    if not a.quick:
        res["verdict"] = verdict(res)
        res["pass"] = all(v["ok"] for v in res["verdict"])
        for v in res["verdict"]:
            log(f"V {'OK  ' if v['ok'] else 'FAIL'} {v['name']} | {v['detail'][:300]}")
        log(f"V pass = {res['pass']}")
    res["runtime_s"] = round(_time.time() - log.t0, 1)
    try:
        import ctypes
        from ctypes import wintypes

        class PMC(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
        k32, psapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
        pmc = PMC()
        pmc.cb = ctypes.sizeof(PMC)
        psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
        res["peak_working_set_mb"] = round(pmc.PeakWorkingSetSize / 2 ** 20)
    except Exception:
        res["peak_working_set_mb"] = None
    log(f"done in {res['runtime_s']}s, peak {res['peak_working_set_mb']} MB")
    suffix = "_quick" if a.quick else ""
    (OUT / f"verify_results{suffix}.json").write_text(json.dumps(jsonable(res), indent=1, ensure_ascii=False), encoding="utf-8")
    (OUT / f"verify_log{suffix}.txt").write_text("\n".join(log.lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
