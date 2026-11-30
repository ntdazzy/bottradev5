#!/usr/bin/env python3
"""R411 causal-v2, task A2: zone analysis of the M15 candidates (research only, read-only on inputs).

Inputs (read only):
  local/r411-causal-v2-route/run1/candidates.csv            (causal-v2 route output, outcome = result_R)
  Common/Files/R411/m1_parity_v2/{zones,zone_events}.csv    (MQL detector export)
  Common/Files/R411/candles_XAUUSDm_{M30,H1,H4,D1}.csv      (last row = forming bar, dropped)
  local/r411-confluence-full-m5/events.csv                  (OLD leaky flags, tf=M15, tp=2.0)
Output: local/r411-causal-v2-route/run1/A2-zones.tables.md (+ stdout)

What it does
  1. Recomputes the closed-bar (CB) zone list of every M15 candidate from the export (zones known_at <= T,
     latest cluster version, FLIP / TOUCH_FIRST with time <= T) and asserts it equals `zones_cb`.
  2. Outcome tables (per year n / avg result_R) by flag combination (CB and PT), zone family, zone TF,
     fresh epoch 0 vs flipped-fresh, flips before T, zone age, cluster version.
  3. Old leaky flags joined on (touch M15 bar open, side, round(B,3)); 2x2 old grade x CB grade.
  4. Leak emulation on the SAME export zones: the old oracle evaluated zones with every zone-TF bar whose OPEN
     was < touch bar open, i.e. including the running zone-TF bar with its FINAL high/low/close. Here that is
     "state at L_tf" = close time of the running zone-TF bar. The three leak channels are switched separately
     (VIS: zones confirmed by the running bar; TOUCH: running-bar touch kills freshness; FLIP: running-bar
     close flips the role and makes the zone fresh again) -> 2^3 factorial.
     THIS IS A LOOKAHEAD EMULATION FOR DIAGNOSIS ONLY. It must never be used as a trading rule.
Usage: python -B scripts/research-r411-causal-v2-a2-zones.py
"""
from __future__ import annotations

import csv
import functools
import importlib.util
import math
import sys
from bisect import bisect_right
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("r411_route_v2", ROOT / "scripts" / "research-r411-causal-v2-route.py")
R = importlib.util.module_from_spec(spec)
sys.modules["r411_route_v2"] = R
spec.loader.exec_module(R)

RUN = ROOT / "local" / "r411-causal-v2-route" / "run1"
CAND = RUN / "candidates.csv"
OLD = ROOT / "local" / "r411-confluence-full-m5" / "events.csv"
OUT_MD = RUN / "A2-zones.tables.md"
EXPORT = R.DEFAULT_EXPORT
YEARS = R.YEARS
ZTF = ("M30", "H1", "H4", "D1")
LOW_N = 100

out_lines: list[str] = []


def emit(s: str = "") -> None:
    print(s)
    out_lines.append(s)


# ---------------------------------------------------------------- stats helpers
def cell(vals) -> str:
    n = len(vals)
    if n == 0:
        return "0"
    s = f"{n} / {sum(vals) / n:+.3f}"
    return s + ("*" if n < LOW_N else "")


def ci(vals) -> str:
    n = len(vals)
    if n < 2:
        return ""
    m = sum(vals) / n
    sd = math.sqrt(sum((v - m) ** 2 for v in vals) / (n - 1))
    h = 1.96 * sd / math.sqrt(n)
    return f"[{m - h:+.2f}, {m + h:+.2f}]"


def table(title: str, groups: list[tuple[str, list]], note: str = "") -> None:
    """groups: (label, [(year, R), ...]). Cells: n / avgR, * = n < 100."""
    emit(f"#### {title}")
    if note:
        emit(note)
    emit("")
    emit("| group | 2023 | 2024 | 2025 | 2026 | ALL | ALL 95% CI | win% |")
    emit("|---|---|---|---|---|---|---|---|")
    for label, rows in groups:
        by = defaultdict(list)
        for y, r in rows:
            by[y].append(r)
        allv = [r for _, r in rows]
        win = f"{100 * sum(r > 0 for r in allv) / len(allv):.1f}" if allv else ""
        emit(f"| {label} | " + " | ".join(cell(by[y]) for y in YEARS) + f" | {cell(allv)} | {ci(allv)} | {win} |")
    emit("")


# ---------------------------------------------------------------- load inputs
def load_candidates():
    with open(CAND, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    out = []
    for r in rows:
        if r["tf"] != "M15":
            continue
        c = {
            "setup_id": r["setup_id"], "tf": "M15", "side": 1 if r["side"] == "BUY" else -1, "side_s": r["side"],
            "B": float(r["B"]), "B_s": r["B"], "T": R.pt(r["T"]), "touch_bar": R.pt(r["touch_bar"]),
            "touch_bar_s": r["touch_bar"], "year": int(r["year"]), "zones_cb": r["zones_cb"],
            "cb": tuple(int(r[k]) for k in ("struct", "struct_fresh", "rare_fresh", "higher")),
            "pt": (int(r["struct"]),) + tuple(int(r[k]) for k in ("pt_struct_fresh", "pt_rare_fresh", "pt_higher")),
            "grade_cb": int(r["grade_cb"]), "grade_pt": int(r["grade_pt"]),
            "approach": int(r["approach"]), "burst": float(r["burst"]) if r["burst"] else None,
            "road_r": float(r["road_r"]), "through": int(r["through"]) if r["through"] else 0,
            "through_known": R.pt(r["through_known"]) if r["through_known"] else None,
            "core_cb": int(r["core_cb"]), "core_pt": int(r["core_pt"]), "result_R": float(r["result_R"]),
            "fail_pre_cb": r["fail_pre_cb"], "atr_prev": float(r["atr_prev"]),
        }
        # burst is printed at 6 dp; one candidate has burst == 0.9 in exact arithmetic but 0.8999... in the route's
        # float, so the route's own BURST_LOW verdict (CB or PT) wins at the boundary.
        burst_ok = (c["burst"] is not None and c["burst"] >= R.BURST_MIN
                    and "BURST_LOW" not in (r["fail_pre_cb"], r["fail_pre_pt"]))
        c["gates_ok"] = bool(c["approach"] and burst_ok and not (1.0 <= c["road_r"] < 2.0))
        out.append(c)
    out.sort(key=lambda c: (c["T"], c["setup_id"]))
    return out


def load_old():
    """OLD leaky flags, tf=M15 tp=2.0, keyed by (touch 'YYYY.MM.DD HH:MM:SS', side, round(B,3))."""
    old = {}
    with open(OLD, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r["tf"] != "M15" or r["tp"] != "2.0":
                continue
            key = (r["touch"].replace("-", "."), r["side"], round(float(r["B"]), 3))
            fl = tuple(int(r[k]) for k in ("struct", "struct_fresh", "rare_fresh", "higher"))
            if key in old:
                assert old[key][0] == fl
                continue
            old[key] = (fl, r["result"], r["matches"])
    return old


# ---------------------------------------------------------------- zone state machinery
class ZoneState:
    def __init__(self):
        self.z = R.Zones(EXPORT)
        self.ev = R.load_events(EXPORT, set(self.z.zid), self.z)
        self.htf = {tf: R.load_htf(R.COMMON, tf) for tf in ZTF}
        self.fam_group = np.array([f.split("_")[0] for f in self.z.fam])
        self.period = np.array([R.PERIOD[tf] for tf in self.z.tf], dtype=np.int64)

    def running_close(self, tf: str, touch_bar: int, T: int):
        """Old oracle: all zone-TF bars with OPEN < touch bar open were used with final OHLC.
        Returns (L, close_of_running_bar or None). L = close time of the last such bar (>= T if running)."""
        s = self.htf[tf]
        j = int(np.searchsorted(s.t, touch_bar, side="left")) - 1
        if j < 0:
            return T, None
        ct = int(s.t[j]) + s.period
        if ct > T:                      # bar j is the running bar at T (open < touch_bar <= T < close)
            return ct, float(s.c[j])
        return T, None                  # touch bar opens exactly on a zone-TF open: no running bar in old oracle

    @functools.lru_cache(maxsize=64)
    def match(self, tf: str, V: int, B: float) -> np.ndarray:
        z = self.z
        m = (z.tf_arr == tf) & (z.known <= V) & (V < z.sup) & \
            (((z.lo <= B) & (B <= z.hi)) | (np.abs(B - z.level) <= z.pad))
        return np.flatnonzero(m)

    def state(self, zi: int, t_flip: int, t_touch: int):
        """role/epoch from FLIP events with time <= t_flip; fresh unless TOUCH_FIRST of that epoch <= t_touch."""
        z = self.z
        rec = self.ev.get(zi)
        role, epoch, last_flip, fresh = int(z.role0[zi]), 0, None, True
        if rec is not None:
            k = bisect_right(rec[0], t_flip)
            if k:
                role, epoch, last_flip = rec[2][k - 1], rec[1][k - 1], rec[0][k - 1]
            tt = rec[3].get(epoch)
            if tt is not None and tt <= t_touch:
                fresh = False
        return role, epoch, fresh, last_flip

    def zone_list(self, c: dict, vis: str, touch: str, flip: str, L: dict):
        """Zones with role == side. vis/touch/flip in {'T','L'}: evaluate that channel at T (causal) or at the
        running zone-TF bar close L (old leaky oracle)."""
        T, B, side = c["T"], c["B"], c["side"]
        out = []
        for tf in ZTF:
            Lt = L[tf]
            tv = Lt if vis == "L" else T
            for zi in self.match(tf, tv, B):
                zi = int(zi)
                role, epoch, fresh, last_flip = self.state(zi, Lt if flip == "L" else T, Lt if touch == "L" else T)
                if role != side:
                    continue
                out.append((zi, epoch, fresh, last_flip))
        return out

    def flags(self, zl):
        z = self.z
        st = sf = rf = hi = 0
        for zi, _epoch, fresh, _lf in zl:
            s = bool(z.is_struct[zi])
            if s:
                st = 1
                sf |= int(fresh)
            else:
                rf |= int(fresh)
            if z.tf[zi] in R.HIGHER_TFS and (s or fresh):
                hi = 1
        return st, sf, rf, hi


def grade15(fl) -> int:
    return int(bool(fl[1] and fl[2] and fl[3]))


def core_of(cands, passes):
    kept, _ = R.sequence(cands, passes, "spec", use_rg=False)
    return [c for c in cands if c["setup_id"] in kept]


def yr(rows):
    return [(c["year"], c["result_R"]) for c in rows]


# ---------------------------------------------------------------- buckets
def epoch_bucket(e: int) -> str:
    return "0" if e == 0 else "1" if e == 1 else "2" if e == 2 else "3-5" if e <= 5 else "6-10" if e <= 10 else "11+"


EPOCH_ORDER = ["0", "1", "2", "3-5", "6-10", "11+"]


def age_bucket(bars: float) -> str:
    return "<5" if bars < 5 else "5-20" if bars < 20 else "20-100" if bars < 100 else "100-500" if bars < 500 else "500+"


AGE_ORDER = ["<5", "5-20", "20-100", "100-500", "500+"]


def ver_bucket(v: int) -> str:
    return "v1" if v == 1 else "v2" if v == 2 else "v3-4" if v <= 4 else "v5-9" if v <= 9 else "v10+"


VER_ORDER = ["v1", "v2", "v3-4", "v5-9", "v10+"]


def main() -> int:
    cands = load_candidates()
    old = load_old()
    zs = ZoneState()
    z = zs.z
    emit(f"M15 candidates: {len(cands)}; zones kept: {z.n}; zones with FLIP/TOUCH_FIRST events: {len(zs.ev)}; "
         f"old M15 tp=2.0 keys: {len(old)}")

    # ------------------------------------------------ per-candidate computation
    variants = [(v, t, f) for v in "TL" for t in "TL" for f in "TL"]
    mism = 0
    for c in cands:
        L = {}
        c["run_close"] = {}
        for tf in ZTF:
            L[tf], rc = zs.running_close(tf, c["touch_bar"], c["T"])
            c["run_close"][tf] = rc
        c["L"] = L
        cb = zs.zone_list(c, "T", "T", "T", L)
        names = "+".join(f"{z.zid[zi]}:{'F' if fr else 'U'}{ep}" for zi, ep, fr, _ in cb)
        if names != c["zones_cb"] or zs.flags(cb) != c["cb"]:
            mism += 1
        c["cbz"] = cb
        c["var"] = {}
        for v in variants:
            zl = cb if v == ("T", "T", "T") else zs.zone_list(c, *v, L)
            c["var"][v] = (zs.flags(zl), zl)
        # freshness source of fresh zones in the FULL leak
        src = []
        for zi, ep, fr, lf in c["var"][("L", "L", "L")][1]:
            if not fr:
                continue
            tf = z.tf[zi]
            if z.known[zi] > c["T"]:
                src.append((zi, "created_by_running_bar"))
            elif lf is not None and lf > c["T"]:
                src.append((zi, "flipped_by_running_bar_close"))
            elif L[tf] == c["T"]:
                src.append((zi, "no_running_bar_in_old_oracle"))
            else:
                src.append((zi, "running_bar_did_not_touch"))
        c["leak_src"] = src
        key = (c["touch_bar_s"], c["side_s"], round(c["B"], 3))
        c["old"] = old.get(key)
    emit(f"CB zone list recomputed from export == candidates.csv zones_cb (and CB flags): "
         f"{len(cands) - mism}/{len(cands)} (mismatch {mism})")
    assert mism == 0

    # sanity: CB core reproduces the route
    gate = lambda c: c["gates_ok"]
    core_cb = core_of(cands, lambda c: c["grade_cb"] and gate(c))
    assert {c["setup_id"] for c in core_cb} == {c["setup_id"] for c in cands if c["core_cb"]}
    allR = [c["result_R"] for c in core_cb]
    emit(f"CB core reproduced: n={len(core_cb)} avgR={sum(allR) / len(allR):+.3f} (route: 1067 / -0.209)")
    gated = [c for c in cands if gate(c)]
    emit(f"'gated pool' = candidates passing approach & burst>=0.90 & roadblock (all non-grade gates, before dedup): "
         f"{len(gated)}")
    emit("")

    # ================================================= 1. flag combinations
    emit("## 1. Flag combinations (struct_fresh, rare_fresh, higher)")
    emit("")
    emit("Cells: n / avg R (causal benchmark result_R, 1R stop = ATR5[i-1], 2R target, 240 min). `*` = n < 100 "
         "(low sample). Not deduplicated (each candidate once).")
    emit("")
    combos = [(sf, rf, hi) for sf in (1, 0) for rf in (1, 0) for hi in (1, 0)]
    for label, key, pool in (("CB, all M15 candidates", "cb", cands), ("PT, all M15 candidates", "pt", cands),
                             ("CB, gated pool", "cb", gated), ("PT, gated pool", "pt", gated)):
        groups = []
        for cmb in combos:
            rows = [c for c in pool if c[key][1:] == cmb]
            groups.append((f"sf={cmb[0]} rf={cmb[1]} hi={cmb[2]}" + (" (GRADE)" if cmb == (1, 1, 1) else ""), yr(rows)))
        groups.append(("all", yr(pool)))
        table(label, groups)
    # CB vs PT
    groups = []
    for gc in (1, 0):
        for gp in (1, 0):
            groups.append((f"grade_cb={gc} grade_pt={gp}", yr([c for c in cands if c["grade_cb"] == gc and c["grade_pt"] == gp])))
    table("CB vs PT grade, all M15 candidates", groups)
    groups = []
    for gc in (1, 0):
        for gp in (1, 0):
            groups.append((f"grade_cb={gc} grade_pt={gp}", yr([c for c in gated if c["grade_cb"] == gc and c["grade_pt"] == gp])))
    table("CB vs PT grade, gated pool", groups)

    # ================================================= 2. candidate-level zone partitions (CB)
    emit("## 2. Candidate-level zone partitions (CB, all M15 candidates)")
    emit("")

    def part_struct(c):
        s = [(zi, ep, fr) for zi, ep, fr, _ in c["cbz"] if z.is_struct[zi]]
        if not s:
            return "no structural zone"
        f = [ep for _, ep, fr in s if fr]
        if not f:
            return "structural, none fresh"
        a, b = any(e == 0 for e in f), any(e >= 1 for e in f)
        return "fresh epoch0 only" if a and not b else "flipped-fresh only (epoch>=1)" if b and not a else "both"

    def part_rare(c):
        f = [ep for zi, ep, fr, _ in c["cbz"] if not z.is_struct[zi] and fr]
        if not f:
            u = [1 for zi, ep, fr, _ in c["cbz"] if not z.is_struct[zi]]
            return "rare matched, none fresh" if u else "no strong rare zone"
        a, b = any(e == 0 for e in f), any(e >= 1 for e in f)
        return "fresh epoch0 only" if a and not b else "flipped-fresh only (epoch>=1)" if b and not a else "both"

    for title, fn, order in (
            ("Structural (SWING/CLUSTER) freshness source", part_struct,
             ["no structural zone", "structural, none fresh", "fresh epoch0 only", "flipped-fresh only (epoch>=1)", "both"]),
            ("Strong rare (CLASSIC/GAP/DOJI, strength>=0.70) freshness source", part_rare,
             ["no strong rare zone", "rare matched, none fresh", "fresh epoch0 only", "flipped-fresh only (epoch>=1)", "both"])):
        for plabel, pool in (("all", cands), ("graded (grade_cb=1)", [c for c in cands if c["grade_cb"]])):
            table(f"{title} - {plabel}", [(o, yr([c for c in pool if fn(c) == o])) for o in order])

    def fresh_struct_fam(c):
        f = {zs.fam_group[zi] for zi, ep, fr, _ in c["cbz"] if z.is_struct[zi] and fr}
        return "+".join(sorted(f)) or "none"

    table("Family of the FRESH structural zone(s)",
          [(o, yr([c for c in cands if fresh_struct_fam(c) == o])) for o in ("SWING", "CLUSTER", "CLUSTER+SWING", "none")])

    def top_tf(c, pred):
        tfs = [z.tf[zi] for zi, ep, fr, _ in c["cbz"] if pred(zi, fr)]
        return max(tfs, key=ZTF.index) if tfs else "none"

    table("Highest TF of any flag-contributing zone (struct any, or fresh rare)",
          [(o, yr([c for c in cands if top_tf(c, lambda zi, fr: z.is_struct[zi] or fr) == o]))
           for o in ("M30", "H1", "H4", "D1", "none")])
    table("Number of flag-contributing zones (struct any, or fresh rare)",
          [(o, yr([c for c in cands if (lambda k: str(k) if k < 5 else "5+")(
              sum(1 for zi, ep, fr, _ in c["cbz"] if z.is_struct[zi] or fr)) == o]))
           for o in ("0", "1", "2", "3", "4", "5+")])

    def hi_src(c):
        k = set()
        for zi, ep, fr, _ in c["cbz"]:
            if z.tf[zi] in R.HIGHER_TFS:
                if z.is_struct[zi]:
                    k.add("struct_fresh" if fr else "struct_used")
                elif fr:
                    k.add("rare_fresh")
        return "+".join(sorted(k)) or "none (hi=0)"

    sfrf = [c for c in cands if c["cb"][1] and c["cb"][2]]
    order = [k for k, _ in Counter(hi_src(c) for c in sfrf).most_common()]
    table("Candidates with struct_fresh & rare_fresh: which H4/D1 zone kinds give `higher`",
          [(k, yr([c for c in sfrf if hi_src(c) == k])) for k in order])

    # ================================================= 3. pair-level (candidate x matched zone), CB
    emit("## 3. Pair-level: candidate x matched zone (role == side), CB")
    emit("")
    emit("Each (candidate, zone) pair counts once, so a candidate with several zones appears in several rows: rows are "
         "NOT independent and do not sum to the candidate count. `*` = fewer than 100 pairs.")
    emit("")
    pairs = []
    for c in cands:
        for zi, ep, fr, lf in c["cbz"]:
            per = R.PERIOD[z.tf[zi]]
            pairs.append({"c": c, "zi": zi, "fam": zs.fam_group[zi], "tf": z.tf[zi], "struct": bool(z.is_struct[zi]),
                          "fresh": fr, "epoch": ep, "age": (c["T"] - int(z.known[zi])) / per,
                          "ver": int(z.version[zi]), "strength": float(z.strength[zi])})

    def pyr(ps):
        return [(p["c"]["year"], p["c"]["result_R"]) for p in ps]

    kinds = [("SWING fresh", lambda p: p["fam"] == "SWING" and p["fresh"]),
             ("SWING used", lambda p: p["fam"] == "SWING" and not p["fresh"]),
             ("CLUSTER fresh", lambda p: p["fam"] == "CLUSTER" and p["fresh"]),
             ("CLUSTER used", lambda p: p["fam"] == "CLUSTER" and not p["fresh"]),
             ("CLASSIC fresh", lambda p: p["fam"] == "CLASSIC" and p["fresh"]),
             ("CLASSIC used", lambda p: p["fam"] == "CLASSIC" and not p["fresh"]),
             ("GAP fresh", lambda p: p["fam"] == "GAP" and p["fresh"]),
             ("GAP used", lambda p: p["fam"] == "GAP" and not p["fresh"]),
             ("DOJI fresh", lambda p: p["fam"] == "DOJI" and p["fresh"]),
             ("DOJI used", lambda p: p["fam"] == "DOJI" and not p["fresh"])]
    table("By family and freshness (all pairs)", [(k, pyr([p for p in pairs if f(p)])) for k, f in kinds])
    for kl, kf in (("structural fresh", lambda p: p["struct"] and p["fresh"]),
                   ("structural used", lambda p: p["struct"] and not p["fresh"]),
                   ("rare fresh", lambda p: not p["struct"] and p["fresh"])):
        table(f"By zone TF - {kl}", [(tf, pyr([p for p in pairs if kf(p) and p["tf"] == tf])) for tf in ZTF])
    for kl, kf in (("structural fresh", lambda p: p["struct"] and p["fresh"]),
                   ("structural used", lambda p: p["struct"] and not p["fresh"]),
                   ("rare fresh", lambda p: not p["struct"] and p["fresh"])):
        table(f"By flips before T (= epoch) - {kl}",
              [(b, pyr([p for p in pairs if kf(p) and epoch_bucket(p["epoch"]) == b])) for b in EPOCH_ORDER])
    for kl, kf in (("structural fresh", lambda p: p["struct"] and p["fresh"]),
                   ("rare fresh", lambda p: not p["struct"] and p["fresh"])):
        table(f"By zone age at T in zone-TF bars since known_at - {kl}",
              [(b, pyr([p for p in pairs if kf(p) and age_bucket(p["age"]) == b])) for b in AGE_ORDER])
    table("CLUSTER version at T (number of lineage versions known by T)",
          [(f"{b} {fl}", pyr([p for p in pairs if p["fam"] == "CLUSTER" and ver_bucket(p["ver"]) == b and p["fresh"] == (fl == "fresh")]))
           for b in VER_ORDER for fl in ("fresh", "used")])
    table("Rare fresh by strength",
          [(b, pyr([p for p in pairs if not p["struct"] and p["fresh"] and lo <= p["strength"] < hi]))
           for b, lo, hi in (("0.70-0.80", .70, .80), ("0.80-0.90", .80, .90), ("0.90-1.01", .90, 1.01))])
    emit("Flip history of matched structural zones (all role==side pairs, CB):")
    emit("")
    emit("| zone TF | pairs | median flips before T | share with >= 11 flips | share fresh |")
    emit("|---|---|---|---|---|")
    for tf in ZTF:
        e = [p for p in pairs if p["struct"] and p["tf"] == tf]
        if e:
            emit(f"| {tf} | {len(e)} | {float(np.median([p['epoch'] for p in e])):.0f} | "
                 f"{100 * sum(p['epoch'] >= 11 for p in e) / len(e):.1f}% | {100 * sum(p['fresh'] for p in e) / len(e):.1f}% |")
    emit("")

    def room(p):
        c, zi = p["c"], p["zi"]
        d = (c["B"] - z.bottom[zi]) if c["side"] > 0 else (z.top[zi] - c["B"])
        return d / c["atr_prev"]

    for kl, tfs in (("M30/H1", ("M30", "H1")), ("H4/D1", ("H4", "D1"))):
        rows = []
        for lab_, lo, hi in (("<0 (B outside zone, inside pad)", -1e9, 0), ("0-1 (stop beyond zone)", 0, 1),
                             ("1-3", 1, 3), ("3-10", 3, 10), ("10+", 10, 1e18)):
            ids = {id(p["c"]): p["c"] for p in pairs if p["struct"] and p["tf"] in tfs and lo <= room(p) < hi}
            rows.append((lab_, yr(sorted(ids.values(), key=lambda c: (c["T"], c["setup_id"])))))
        table(f"Zone depth beyond B toward the stop, in ATR5[i-1] (structural {kl} zones; candidates, deduplicated per row)", rows,
              "Tests whether a 1-ATR5 stop placed inside a thick HTF zone behaves differently.")

    # ================================================= 4. old leaky flags vs CB
    emit("## 4. Causal fix: OLD leaky flags vs CB (join on touch M15 bar open, side, round(B,3))")
    emit("")
    joined = [c for c in cands if c["old"] is not None]
    emit(f"Joined: {len(joined)}/{len(cands)} M15 candidates "
         f"({Counter(c['year'] for c in joined)}); the old candidate set came from the old Python 411 detector, "
         f"so some setups exist in only one of the two sets.")
    emit("")
    for c in joined:
        c["old_grade"] = grade15(c["old"][0])
    groups = []
    for go in (1, 0):
        for gc in (1, 0):
            groups.append((f"old={go} CB={gc}", yr([c for c in joined if c["old_grade"] == go and c["grade_cb"] == gc])))
    groups.append(("all joined", yr(joined)))
    table("Old grade x CB grade, all joined candidates (outcome = causal result_R)", groups)
    groups = []
    for go in (1, 0):
        for gc in (1, 0):
            groups.append((f"old={go} CB={gc}", yr([c for c in joined if c["old_grade"] == go and c["grade_cb"] == gc and gate(c)])))
    table("Old grade x CB grade, joined gated pool", groups)
    # old outcome measure (W=+2, L/AMB=-1, T=0 approximation as in the old script expR)
    omap = {"W": 2.0, "L": -1.0, "AMB": -1.0, "T": 0.0}
    groups = []
    for go in (1, 0):
        for gc in (1, 0):
            groups.append((f"old={go} CB={gc}", [(c["year"], omap[c["old"][1]]) for c in joined
                                                  if c["old_grade"] == go and c["grade_cb"] == gc]))
    table("Same split with the OLD outcome measure (old events.csv result: W=+2, L/AMB=-1, timeout=0; M5, ATR of the touch bar, 12 M5 bars)",
          groups)
    # per-flag transitions
    emit("Per-flag transitions old -> CB on joined candidates (count):")
    emit("")
    emit("| flag | 1->1 | 1->0 | 0->1 | 0->0 |")
    emit("|---|---|---|---|---|")
    for k, name in enumerate(("struct", "struct_fresh", "rare_fresh", "higher")):
        cnt = Counter((c["old"][0][k], c["cb"][k]) for c in joined)
        emit(f"| {name} | {cnt[(1, 1)]} | {cnt[(1, 0)]} | {cnt[(0, 1)]} | {cnt[(0, 0)]} |")
    emit("")
    # cores through the causal gates
    cores = {
        "CB grade (causal, MAIN)": core_of(cands, lambda c: c["grade_cb"] and gate(c)),
        "OLD leaky grade (joined only)": core_of(cands, lambda c: c["old"] is not None and c["old_grade"] and gate(c)),
        "CB grade, joined only": core_of(cands, lambda c: c["old"] is not None and c["grade_cb"] and gate(c)),
    }
    table("M15 core with causal gates + SPEC dedup (no risk governor), grade source varied",
          [(k, yr(v)) for k, v in cores.items()])

    # ================================================= 5. leak emulation on the export zones
    emit("## 5. Leak emulation on the SAME export zones (diagnosis only, uses future data)")
    emit("")
    emit("Old oracle = zone-TF bars with OPEN < touch M15 bar open, with their FINAL OHLC. Emulated as state at "
         "L_tf = close of the running zone-TF bar. Channels: VIS = zones confirmed by the running bar are visible; "
         "TOUCH = running bar's full-range touch removes freshness; FLIP = running bar's close flips the role and "
         "re-freshens the zone. T = causal (at entry time).")
    emit("")
    for c in cands:
        c["g"] = {v: grade15(c["var"][v][0]) for v in variants}
    lab = lambda v: f"VIS={v[0]} TOUCH={v[1]} FLIP={v[2]}" + (" (=CB)" if v == ("T", "T", "T") else " (=OLD-style leak)" if v == ("L", "L", "L") else "")
    table("Graded candidates per leak variant (all M15 candidates, not deduplicated)",
          [(lab(v), yr([c for c in cands if c["g"][v]])) for v in variants])
    table("Core per leak variant (grade -> causal approach/burst/roadblock -> SPEC dedup, no risk governor)",
          [(lab(v), yr(core_of(cands, lambda c, v=v: c["g"][v] and gate(c)))) for v in variants])
    full = ("L", "L", "L")
    # agreement with old
    agree = Counter((c["old_grade"], c["g"][full]) for c in joined)
    emit(f"Agreement of emulated full-leak grade with the real OLD grade on joined candidates: "
         f"old1&emu1={agree[(1, 1)]}, old1&emu0={agree[(1, 0)]}, old0&emu1={agree[(0, 1)]}, old0&emu0={agree[(0, 0)]} "
         f"(match {100 * (agree[(1, 1)] + agree[(0, 0)]) / len(joined):.1f}%). Differences come from the old Python zone "
         f"detector (unversioned clusters C03, GAP flip rule C09, detector details), not from the leak.")
    emit("")
    groups = []
    for ge in (1, 0):
        for gc in (1, 0):
            groups.append((f"leak={ge} CB={gc}", yr([c for c in cands if c["g"][full] == ge and c["grade_cb"] == gc])))
    table("Emulated full-leak grade x CB grade, all M15 candidates", groups)

    ff = ("T", "T", "L")
    cbg = [c for c in cands if c["grade_cb"]]
    table("CB-graded candidates: does the grade survive the FLIP channel alone (running bar close applied)?",
          [("survives (no zone flipped against by the running bar close)", yr([c for c in cbg if c["g"][ff]])),
           ("lost (a contributing zone flips against the trade at the running bar close)", yr([c for c in cbg if not c["g"][ff]]))])
    # freshness sources
    emit("Why a zone is FRESH under the full leak (fresh zones with role == side, all M15 candidates; pairs):")
    emit("")
    emit("| source | all candidates: pairs | leak-graded: pairs | leak-graded & CB=0: pairs |")
    emit("|---|---|---|---|")
    srcs = ["created_by_running_bar", "flipped_by_running_bar_close", "no_running_bar_in_old_oracle", "running_bar_did_not_touch"]
    lg = [c for c in cands if c["g"][full]]
    lg0 = [c for c in lg if not c["grade_cb"]]
    for s in srcs:
        emit(f"| {s} | {sum(1 for c in cands for _, x in c['leak_src'] if x == s)} | "
             f"{sum(1 for c in lg for _, x in c['leak_src'] if x == s)} | {sum(1 for c in lg0 for _, x in c['leak_src'] if x == s)} |")
    emit("")
    # candidate-level: does the leak grade depend on a future-close zone?
    def dep(c):
        fut = {"created_by_running_bar", "flipped_by_running_bar_close"}
        zl = c["var"][full][1]
        srcmap = dict(c["leak_src"])
        clean = [(zi, ep, fr, lf) for zi, ep, fr, lf in zl if not (fr and srcmap.get(zi) in fut)]
        return grade15(zs.flags(clean)) == 0     # grade disappears without the future-close zones
    table("Leak-graded candidates split by whether the grade needs a zone created/flipped by the running bar close",
          [("needs future-close zone", yr([c for c in lg if dep(c)])),
           ("does not need it", yr([c for c in lg if not dep(c)]))])

    # ================================================= 6. running zone-TF bar close side (the leaked datum itself)
    emit("## 6. The leaked datum: where the running zone-TF bar CLOSES relative to B")
    emit("")
    emit("close_side = +1 if the running bar (open < touch bar open <= its close) closes beyond B on the trade side "
         "(BUY: close > B, SELL: close < B). This is future information at T; shown only to explain the old numbers.")
    emit("")
    for tf in ZTF:
        rows_yes = [c for c in cands if c["run_close"][tf] is not None and c["side"] * (c["run_close"][tf] - c["B"]) > 0]
        rows_no = [c for c in cands if c["run_close"][tf] is not None and c["side"] * (c["run_close"][tf] - c["B"]) <= 0]
        rows_na = [c for c in cands if c["run_close"][tf] is None]
        table(f"All M15 candidates by running {tf} close side",
              [("closes on trade side", yr(rows_yes)), ("closes against", yr(rows_no)), ("no running bar (touch at TF open)", yr(rows_na))])
    emit("Share of candidates whose running bar closes on the trade side (where a running bar exists):")
    emit("")
    emit("| set | n | M30 | H1 | H4 | D1 |")
    emit("|---|---|---|---|---|---|")

    def share(rows, tf):
        r = [c for c in rows if c["run_close"][tf] is not None]
        return f"{100 * sum(c['side'] * (c['run_close'][tf] - c['B']) > 0 for c in r) / len(r):.1f}% ({len(r)})" if r else "-"

    sets = [("all M15 candidates", cands), ("CB graded", [c for c in cands if c["grade_cb"]]),
            ("PT graded", [c for c in cands if c["grade_pt"]]),
            ("OLD graded (joined)", [c for c in joined if c["old_grade"]]),
            ("OLD graded & CB=0 (joined)", [c for c in joined if c["old_grade"] and not c["grade_cb"]]),
            ("emulated leak graded", lg), ("emulated leak graded & CB=0", lg0),
            ("CB core (1067)", cores["CB grade (causal, MAIN)"]),
            ("OLD-grade core (joined)", cores["OLD leaky grade (joined only)"])]
    for name, rows in sets:
        emit(f"| {name} | {len(rows)} | " + " | ".join(share(rows, tf) for tf in ZTF) + " |")
    emit("")

    OUT_MD.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT_MD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
