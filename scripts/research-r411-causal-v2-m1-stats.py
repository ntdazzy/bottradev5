#!/usr/bin/env python3
"""Thống kê một thư mục xuất M1 causal-v2 (SPEC R411 mục 43.9) cho chủ bot.

Usage:
  python -B scripts/research-r411-causal-v2-m1-stats.py DIR [--candles DIR | --no-candles] [--report FILE]
  python -B scripts/research-r411-causal-v2-m1-stats.py --selftest [DIR]

Chỉ đọc CSV, không gửi lệnh. --candles (mặc định Common\\Files\\R411) dùng để đếm đúng số nến
từ nến ready tới nến chạm; không có nến thì chỉ in ước lượng theo lịch (tính cả cuối tuần).
"""
from __future__ import annotations

import argparse
import os
import shutil
import statistics
import sys
from datetime import datetime, timedelta
from pathlib import Path

FMT = "%Y.%m.%d %H:%M:%S"
PERIOD = {"M15": 900, "M30": 1800, "H1": 3600, "H4": 14400, "D1": 86400, "W1": 604800}
TF_ORDER = ("M15", "M30", "H1", "H4", "D1", "W1")
FAMILIES = ("SWING_HIGH", "SWING_LOW", "CLUSTER_HIGH", "CLUSTER_LOW", "CLASSIC_V", "CLASSIC_A",
            "GAP_BULL", "GAP_BEAR", "DOJI_BULL", "DOJI_BEAR")
ZONE_STATES = ("FRESH", "USED", "FLIPPED_FRESH")
SETUP_STATES = ("SHAPE", "BREAK1", "FRESH", "USED", "USED_BEFORE_KNOWN", "EXPIRED", "AMBIGUOUS")
EVENTS = ("TOUCH_FIRST", "INVALID", "FLIP")
FLIP_BUCKETS = ((0, 0, "0"), (1, 1, "1"), (2, 2, "2"), (3, 5, "3-5"), (6, 10, "6-10"),
                (11, 20, "11-20"), (21, 50, "21-50"), (51, 10**12, "51+"))
DEFAULT_CANDLES = Path(os.environ.get("APPDATA", "")) / "MetaQuotes" / "Terminal" / "Common" / "Files" / "R411"


def open_csv(path: Path):
    with open(path, "rb") as f:
        head = f.read(4)
    enc = "utf-16" if head[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    return open(path, "r", encoding=enc, errors="replace", newline="")


def iter_cols(path: Path, wanted, info: dict):
    """Trả tuple giá trị các cột cần; cột thiếu -> ''. Bỏ dòng sai số cột."""
    info[path.name] = {"rows": 0, "malformed": 0, "missing_cols": []}
    if not path.is_file():
        info[path.name]["rows"] = None
        return
    with open_csv(path) as f:
        idx, ncols = None, 0
        for raw in f:
            line = raw.rstrip("\r\n")
            if not line or line.isspace():
                continue
            fields = [x.strip() for x in line.split(";")]
            if idx is None:
                cols = fields
                ncols = len(cols)
                info[path.name]["missing_cols"] = [c for c in wanted if c not in cols]
                idx = [cols.index(c) if c in cols else None for c in wanted]
                continue
            if len(fields) == ncols + 1 and fields[-1] == "":
                fields.pop()
            if len(fields) != ncols:
                info[path.name]["malformed"] += 1
                continue
            info[path.name]["rows"] += 1
            yield tuple(fields[i] if i is not None else "" for i in idx)


def inc(d: dict, k, n=1):
    d[k] = d.get(k, 0) + n


def tf_of(zone_or_setup_id: str) -> str:
    return zone_or_setup_id.split("|", 1)[0]


def fam_of(zone_id: str) -> str:
    p = zone_id.split("|")
    return p[1] if len(p) > 1 else "?"


def load_candle_index(cdir: Path, tf: str):
    path = cdir / f"candles_XAUUSDm_{tf}.csv"
    if not path.is_file():
        return None
    times = []
    with open_csv(path) as f:
        next(f, None)
        for raw in f:
            line = raw.strip()
            if line:
                times.append(line.split(";", 1)[0].strip())
    if times:
        times.pop()  # dòng cuối là nến đang chạy
    return {t: i for i, t in enumerate(times)}


def pctile(xs, q):
    """Nearest-rank percentile trên danh sách đã sắp xếp."""
    if not xs:
        return None
    k = max(0, min(len(xs) - 1, int(round(q * (len(xs) - 1)))))
    return xs[k]


def compute(d: Path, candles: Path | None) -> dict:
    S = {"dir": str(d), "info": {}, "warn": []}
    info = S["info"]
    pivots = {}
    for tf, order in iter_cols(d / "pivots.csv", ("tf", "order"), info):
        inc(pivots, (tf, order))
    S["pivots"] = pivots
    # zones
    zones, zcount, zdistinct = {}, {}, {}
    for zid, tf, fam in iter_cols(d / "zones.csv", ("zone_id", "tf", "family"), info):
        tf, fam = tf or tf_of(zid), fam or fam_of(zid)
        zones[zid] = (tf, fam)
        inc(zcount, (tf, fam))
        zdistinct.setdefault((tf, fam), set()).add(zid.rsplit("|", 1)[0])
    S["zones"] = zcount
    S["zones_distinct"] = {k: len(v) for k, v in zdistinct.items()}
    # snapshots: mọi checkpoint, theo TF và họ
    snap = {}
    for cp, zid, epoch, state in iter_cols(d / "zone_snapshots.csv", ("checkpoint", "zone_id", "epoch", "state"), info):
        c = snap.setdefault(cp, {"tf": {}, "fam": {}, "tf_flip": {}, "fam_flip": {}})
        tf, fam = tf_of(zid), fam_of(zid)
        inc(c["tf"], (tf, state))
        inc(c["fam"], (fam, state))
        flipped = 1 if epoch not in ("", "0") else 0
        inc(c["tf_flip"], tf, flipped)
        inc(c["fam_flip"], fam, flipped)
    S["snap"] = snap
    # events
    flips, evcount, unknown = {}, {}, set()
    for zid, ev in iter_cols(d / "zone_events.csv", ("zone_id", "event"), info):
        inc(evcount, (tf_of(zid), ev))
        if ev == "FLIP":
            inc(flips, zid)
        if zones and zid not in zones:
            unknown.add(zid)
    if unknown:
        S["warn"].append(f"{len(unknown)} zone_id in zone_events.csv not found in zones.csv")
    S["events"] = evcount
    per_tf_flips = {}
    for zid, (tf, _) in zones.items():
        per_tf_flips.setdefault(tf, []).append(flips.get(zid, 0))
    S["flips"] = {tf: sorted(v) for tf, v in per_tf_flips.items()}
    # setups
    by_tfy, used_y, amb, amb_state, oflag, touch = {}, {}, {}, {}, {}, []
    for sid, tf, state, ready, tbar, reason, flag in iter_cols(
            d / "setups.csv", ("setup_id", "tf", "state", "ready_at", "touch_bar", "ambiguous_reason", "order_flag"), info):
        tf = tf or tf_of(sid)
        year = ready[:4] if ready else "?"
        inc(by_tfy, (tf, year, state))
        if state == "USED":
            inc(used_y, (year, tf))
            if tbar and ready:
                touch.append((tf, ready, tbar))
        if reason:
            inc(amb, (reason, tf))
        if state == "AMBIGUOUS":
            inc(amb_state, tf)
        if flag not in ("", "0"):
            inc(oflag, (flag, tf))
    S.update(setups=by_tfy, used=used_y, amb=amb, amb_state=amb_state, oflag=oflag)
    # số nến từ nến ready tới nến chạm (chỉ USED)
    idx_cache, bars, cal, nomap = {}, {}, {}, {}
    for tf, ready, tbar in touch:
        p = PERIOD.get(tf)
        if p is None:
            continue
        try:
            r_open = datetime.strptime(ready, FMT) - timedelta(seconds=p)
            t_open = datetime.strptime(tbar, FMT)
        except ValueError:
            inc(nomap, tf)
            continue
        cal.setdefault(tf, []).append((t_open - r_open).total_seconds() / p)
        if candles is None:
            continue
        if tf not in idx_cache:
            idx_cache[tf] = load_candle_index(candles, tf)
        idx = idx_cache[tf]
        i0, i1 = (idx.get(r_open.strftime(FMT)), idx.get(tbar)) if idx else (None, None)
        if i0 is None or i1 is None:
            inc(nomap, tf)
        else:
            bars.setdefault(tf, []).append(i1 - i0)
    S["bars"] = {k: sorted(v) for k, v in bars.items()}
    S["cal"] = {k: sorted(v) for k, v in cal.items()}
    S["nomap"] = nomap
    S["candles"] = str(candles) if candles else None
    S["candles_missing"] = sorted(tf for tf, v in idx_cache.items() if v is None)
    return S


def tf_sort(tf):
    return (TF_ORDER.index(tf) if tf in TF_ORDER else len(TF_ORDER), tf)


def ordered(found, preferred):
    return [x for x in preferred if x in found] + sorted(x for x in found if x not in preferred)


def table(headers, rows, indent="  "):
    w = [len(str(h)) for h in headers]
    for row in rows:
        w = [max(a, len(str(b))) for a, b in zip(w, row)]
    fmt = lambda row: indent + "  ".join(str(v).rjust(w[i]) if i else str(v).ljust(w[i]) for i, v in enumerate(row))
    return [fmt(headers)] + [fmt(r) for r in rows]


def share(n, tot):
    return f"{100.0 * n / tot:.1f}" if tot else "-"


def num(x):
    if x is None:
        return "-"
    return f"{x:g}" if isinstance(x, float) else str(x)


def render(S) -> str:
    out = ["R411 causal-v2 M1 export stats (SPEC 43.9)", f"dir: {S['dir']}"]
    for name, i in S["info"].items():
        if i["rows"] is None:
            out.append(f"  {name}: MISSING")
        else:
            out.append(f"  {name}: rows={i['rows']}" + (f" malformed={i['malformed']}" if i["malformed"] else "")
                       + (f" missing_cols={i['missing_cols']}" if i["missing_cols"] else ""))
    out += [f"WARNING: {w}" for w in S["warn"]]

    out += ["", "[0] Pivot(3) per TF / intrabar order"]
    ptf = sorted({k[0] for k in S["pivots"]}, key=tf_sort)
    porder = ordered({k[1] for k in S["pivots"]}, ("SINGLE", "HIGH_FIRST", "LOW_FIRST", "UNRESOLVED", "NO_DATA"))
    if ptf:
        out += table(["TF"] + porder + ["total"], [[tf] + [S["pivots"].get((tf, o), 0) for o in porder]
                                                   + [sum(S["pivots"].get((tf, o), 0) for o in porder)] for tf in ptf])
    else:
        out.append("  (no pivots)")

    out += ["", "[1] Zones per TF / family (rows = zone versions; W1 = context only)"]
    tfs = sorted({k[0] for k in S["zones"]}, key=tf_sort)
    fams = ordered({k[1] for k in S["zones"]}, FAMILIES)
    if tfs:
        rows = [[tf] + [S["zones"].get((tf, f), 0) for f in fams] + [sum(S["zones"].get((tf, f), 0) for f in fams)]
                for tf in tfs]
        rows.append(["total"] + [sum(S["zones"].get((tf, f), 0) for tf in tfs) for f in fams] + [sum(S["zones"].values())])
        out += table(["TF"] + fams + ["total"], rows)
        cf = [f for f in fams if f.startswith("CLUSTER")]
        if cf:
            out.append("  distinct clusters (all versions of one cluster count once):")
            out += table(["TF"] + cf, [[tf] + [S["zones_distinct"].get((tf, f), 0) for f in cf] for tf in tfs], "    ")

    out += ["", "[2] Zone state at checkpoints (zone_snapshots.csv)"]
    if S["snap"]:
        cps = sorted(S["snap"])
        last = cps[-1]
        c = S["snap"][last]
        out.append(f"  last checkpoint {last}: share % of zones known at the checkpoint")
        for label, key, fkey, pref in (("TF", "tf", "tf_flip", TF_ORDER), ("family", "fam", "fam_flip", FAMILIES)):
            groups = ordered({k[0] for k in c[key]}, pref)
            states = ordered({k[1] for k in c[key]}, ZONE_STATES)
            rows = []
            for g in groups:
                tot = sum(c[key].get((g, s), 0) for s in states)
                rows.append([g, tot] + [share(c[key].get((g, s), 0), tot) for s in states]
                            + [share(c[fkey].get(g, 0), tot)])
            tot = sum(c[key].values())
            rows.append(["all", tot] + [share(sum(c[key].get((g, s), 0) for g in groups), tot) for s in states]
                        + [share(sum(c[fkey].values()), tot)])
            out += table([label, "zones"] + [f"{s}%" for s in states] + ["flipped_ever%"], rows)
        out.append("  all checkpoints (all TFs):")
        rows = []
        for cp in cps:
            c = S["snap"][cp]
            tot = sum(c["tf"].values())
            rows.append([cp, tot] + [share(sum(n for (g, s), n in c["tf"].items() if s == st), tot) for st in ZONE_STATES]
                        + [share(sum(c["tf_flip"].values()), tot)])
        out += table(["checkpoint", "zones"] + [f"{s}%" for s in ZONE_STATES] + ["flipped_ever%"], rows, "    ")
    else:
        out.append("  (no snapshot rows)")

    out += ["", "[3] Flips per zone over the whole export (FLIP events per zone_id; % of zones per bucket)"]
    rows = []
    for tf in sorted(S["flips"], key=tf_sort):
        xs = S["flips"][tf]
        b = [share(sum(1 for x in xs if lo <= x <= hi), len(xs)) for lo, hi, _ in FLIP_BUCKETS]
        rows.append([tf, len(xs), f"{statistics.fmean(xs):.2f}", num(statistics.median(xs)), pctile(xs, 0.9), xs[-1]] + b)
    if rows:
        out += table(["TF", "zones", "mean", "median", "p90", "max"] + [f"{lbl}%" for _, _, lbl in FLIP_BUCKETS], rows)
    evtf = sorted({k[0] for k in S["events"]}, key=tf_sort)
    evs = ordered({k[1] for k in S["events"]}, EVENTS)
    if evtf:
        out.append("  events per TF / type:")
        out += table(["TF"] + evs, [[tf] + [S["events"].get((tf, e), 0) for e in evs] for tf in evtf], "    ")

    out += ["", "[4] 411 setups per TF / year (of ready_at) / final state"]
    st = ordered({k[2] for k in S["setups"]}, SETUP_STATES)
    rows = []
    for tf in sorted({k[0] for k in S["setups"]}, key=tf_sort):
        for y in sorted({k[1] for k in S["setups"] if k[0] == tf}):
            vals = [S["setups"].get((tf, y, s), 0) for s in st]
            rows.append([tf, y] + vals + [sum(vals)])
    if rows:
        vals = [sum(n for k, n in S["setups"].items() if k[2] == s) for s in st]
        rows.append(["all", ""] + vals + [sum(vals)])
        out += table(["TF", "year"] + st + ["total"], rows)
    else:
        out.append("  (no setups)")

    out += ["", "[5] USED setups per year per TF"]
    utf = sorted({k[1] for k in S["used"]}, key=tf_sort)
    years = sorted({k[0] for k in S["used"]})
    if years:
        rows = [[y] + [S["used"].get((y, tf), 0) for tf in utf] + [sum(S["used"].get((y, tf), 0) for tf in utf)]
                for y in years]
        rows.append(["total"] + [sum(S["used"].get((y, tf), 0) for y in years) for tf in utf] + [sum(S["used"].values())])
        out += table(["year"] + utf + ["total"], rows)
    else:
        out.append("  (no USED setups)")

    out += ["", "[6] Ambiguous setups"]
    atf = sorted({k[1] for k in S["amb"]} | set(S["amb_state"]) | {k[1] for k in S["oflag"]}, key=tf_sort)
    reasons = sorted({k[0] for k in S["amb"]})
    if reasons:
        out.append("  by ambiguous_reason:")
        rows = [[r] + [S["amb"].get((r, tf), 0) for tf in atf] + [sum(S["amb"].get((r, tf), 0) for tf in atf)]
                for r in reasons]
        out += table(["reason"] + atf + ["total"], rows, "    ")
    if atf:
        out.append("  state AMBIGUOUS per TF: " + ", ".join(f"{tf}={S['amb_state'].get(tf, 0)}" for tf in atf))
    if S["oflag"]:
        out.append("  order_flag != 0 (AMBIGUOUS_ORDER) per TF: "
                   + ", ".join(f"{tf}[{fl}]={n}" for (fl, tf), n in sorted(S["oflag"].items(), key=lambda x: tf_sort(x[0][1]))))
    if not (reasons or atf):
        out.append("  (none)")

    out += ["", "[7] Bars from ready bar to touch bar (USED setups)"]
    if S["candles"]:
        out.append(f"  exact bar counts from candles in {S['candles']}"
                   + (f" (no candle file for {S['candles_missing']})" if S["candles_missing"] else ""))
    else:
        out.append("  no candles: only the calendar approximation (elapsed time / period, weekends included)")
    rows = []
    for tf in sorted(set(S["cal"]) | set(S["bars"]), key=tf_sort):
        xs, cs = S["bars"].get(tf, []), S["cal"].get(tf, [])
        rows.append([tf, len(cs), len(xs), num(statistics.median(xs)) if xs else "-", num(pctile(xs, 0.25)),
                     num(pctile(xs, 0.75)), num(xs[-1] if xs else None),
                     num(statistics.median(cs)) if cs else "-", S["nomap"].get(tf, 0)])
    if rows:
        out += table(["TF", "used", "n_exact", "median", "p25", "p75", "max", "calendar_median", "not_mapped"], rows)
    else:
        out.append("  (no USED setups with touch_bar)")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- self-test
def _write(path: Path, header: str, rows):
    path.write_text("\n".join([header] + [";".join(r) for r in rows]) + "\n", encoding="utf-8")


def selftest(base: Path) -> int:
    base = base.resolve()
    if base.exists():
        shutil.rmtree(base)
    d, cd = base / "export", base / "candles"
    d.mkdir(parents=True)
    cd.mkdir(parents=True)
    t0 = "2023.01.02 00:00:00"
    z1, z2 = f"M30|CLASSIC_V|{t0}|v1", f"M30|GAP_BULL|{t0}|v1"
    c1, c2 = f"H1|CLUSTER_HIGH|{t0}|v1", f"H1|CLUSTER_HIGH|{t0}|v2"
    w1 = f"W1|SWING_HIGH|{t0}|v1"
    _write(d / "pivots.csv", "tf;side;bar_time;price;known_at;order",
           [["M15", "H", t0, "1.000", t0, "SINGLE"], ["M15", "L", t0, "0.500", t0, "UNRESOLVED"],
            ["H1", "H", t0, "1.000", t0, "HIGH_FIRST"]])
    zh = ("zone_id;tf;family;role0;bottom;top;level;ul;ll;origin_time;known_at;atr;strength;"
          "version;members;aux;true_gap")
    _write(d / "zones.csv", zh, [[z, z.split("|")[0], z.split("|")[1], "SUP", "1", "2", "1", "", "", t0, t0,
                                  "1.000000", "1.000000", z[-1], "", "", ""] for z in (z1, z2, c1, c2, w1)])
    _write(d / "zone_events.csv", "zone_id;time;event;epoch;role;state",
           [[z1, "2023.01.02 01:00:00", "TOUCH_FIRST", "0", "SUP", "USED"],
            [z1, "2023.01.02 02:00:00", "INVALID", "0", "SUP", "USED"],
            [z1, "2023.01.02 02:00:00", "FLIP", "1", "RES", "FLIPPED_FRESH"],
            [z1, "2023.01.02 03:00:00", "INVALID", "1", "RES", "FLIPPED_FRESH"],
            [z1, "2023.01.02 03:00:00", "FLIP", "2", "SUP", "FLIPPED_FRESH"],
            [z2, "2023.01.02 01:00:00", "TOUCH_FIRST", "0", "SUP", "USED"],
            [c1, "2023.01.03 00:00:00", "INVALID", "0", "RES", "FRESH"],
            [c1, "2023.01.03 00:00:00", "FLIP", "1", "SUP", "FLIPPED_FRESH"]])
    _write(d / "zone_snapshots.csv", "checkpoint;zone_id;epoch;role;state;touch_count",
           [["2023.04.01 00:00:00", z1, "2", "SUP", "FLIPPED_FRESH", "0"],
            ["2023.04.01 00:00:00", z2, "0", "SUP", "USED", "1"],
            ["2026.09.25 00:00:00", z1, "2", "SUP", "USED", "4"],
            ["2026.09.25 00:00:00", z2, "0", "SUP", "USED", "1"],
            ["2026.09.25 00:00:00", c1, "1", "SUP", "FLIPPED_FRESH", "0"],
            ["2026.09.25 00:00:00", c2, "0", "RES", "FRESH", "0"]])
    sh = ("setup_id;tf;side;A;p1;B;p2;ready_at;state;break1_bar;break2_bar;touch_bar;"
          "break1_m1;break2_m1;touch_m1;ambiguous_reason;order_flag")

    def s(n, tf, ready, state, touch="", reason="", flag="0"):
        return [f"{tf}|SELL|{n}", tf, "SELL", "1.000", "2.000", "1.500", "2.500", ready, state,
                "", "", touch, "", "", "", reason, flag]
    _write(d / "setups.csv", sh, [
        s("a", "M15", "2023.01.02 01:00:00", "USED", "2023.01.02 01:30:00"),        # 3 nến
        s("b", "M15", "2024.01.06 00:00:00", "USED", "2024.01.08 00:00:00"),        # 1 nến qua cuối tuần
        s("c", "M15", "2023.01.02 02:00:00", "EXPIRED"),
        s("d", "M15", "2024.01.08 01:00:00", "AMBIGUOUS", reason="TOUCH_SAME_M1"),
        s("e", "M15", "2024.01.08 01:15:00", "AMBIGUOUS", reason="P2_BAR", flag="1"),
        s("f", "H1", "2024.03.01 02:00:00", "USED", "2024.03.01 03:00:00")])        # 2 nến
    ch = "time;open;high;low;close;tick_volume;spread;real_volume"
    m15 = [datetime(2023, 1, 2) + timedelta(minutes=15 * i) for i in range(12)]
    m15 += [datetime(2024, 1, 5, 23, 30), datetime(2024, 1, 5, 23, 45)]
    m15 += [datetime(2024, 1, 8) + timedelta(minutes=15 * i) for i in range(8)]
    h1 = [datetime(2024, 3, 1) + timedelta(hours=i) for i in range(6)]
    for tf, ts in (("M15", m15), ("H1", h1)):
        _write(cd / f"candles_XAUUSDm_{tf}.csv", ch, [[t.strftime(FMT), "1", "2", "0.5", "1.5", "1", "0", "0"] for t in ts])

    S = compute(d, cd)
    S2 = compute(d, None)
    checks = []

    def check(name, cond):
        checks.append((name, bool(cond)))

    check("pivots per TF/order", S["pivots"] == {("M15", "SINGLE"): 1, ("M15", "UNRESOLVED"): 1, ("H1", "HIGH_FIRST"): 1})
    check("zones per TF/family", S["zones"] == {("M30", "CLASSIC_V"): 1, ("M30", "GAP_BULL"): 1,
                                                ("H1", "CLUSTER_HIGH"): 2, ("W1", "SWING_HIGH"): 1})
    check("cluster versions counted once as distinct", S["zones_distinct"][("H1", "CLUSTER_HIGH")] == 1)
    last = S["snap"]["2026.09.25 00:00:00"]
    check("last checkpoint state by TF", last["tf"] == {("M30", "USED"): 2, ("H1", "FLIPPED_FRESH"): 1, ("H1", "FRESH"): 1})
    check("flipped_ever by TF", last["tf_flip"] == {"M30": 1, "H1": 1})
    check("flips per zone", S["flips"] == {"M30": [0, 2], "H1": [0, 1], "W1": [0]})
    check("events per TF/type", S["events"][("M30", "FLIP")] == 2 and S["events"][("H1", "INVALID")] == 1)
    check("setups per TF/year/state", S["setups"] == {("M15", "2023", "USED"): 1, ("M15", "2024", "USED"): 1,
                                                      ("M15", "2023", "EXPIRED"): 1, ("M15", "2024", "AMBIGUOUS"): 2,
                                                      ("H1", "2024", "USED"): 1})
    check("USED per year per TF", S["used"] == {("2023", "M15"): 1, ("2024", "M15"): 1, ("2024", "H1"): 1})
    check("ambiguous by reason", S["amb"] == {("TOUCH_SAME_M1", "M15"): 1, ("P2_BAR", "M15"): 1})
    check("order_flag counted", S["oflag"] == {("1", "M15"): 1})
    check("exact bars ready->touch (weekend = 1 bar)", S["bars"] == {"M15": [1, 3], "H1": [2]} and not S["nomap"])
    check("median exact bars M15 = 2", statistics.median(S["bars"]["M15"]) == 2)
    check("calendar approximation counts weekend", S["cal"]["M15"] == [3.0, 193.0])
    check("no-candles mode has no exact bars", S2["bars"] == {} and S2["cal"] == S["cal"])
    text = render(S)
    check("report renders all sections", all(f"[{i}]" in text for i in range(0, 8)))
    print(text)
    for name, ok in checks:
        print(("PASS " if ok else "FAIL ") + name)
    nfail = sum(1 for _, ok in checks if not ok)
    print(f"SELFTEST {'PASS' if nfail == 0 else 'FAIL'} ({len(checks) - nfail}/{len(checks)} checks) dir={base}")
    return 0 if nfail == 0 else 1


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(errors="replace")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description="R411 causal-v2 M1 export stats (SPEC 43.9)")
    ap.add_argument("dir", nargs="?", help="export dir with the 5 CSVs of SPEC 43.9")
    ap.add_argument("--candles", default=str(DEFAULT_CANDLES), help="dir with candles_XAUUSDm_<TF>.csv")
    ap.add_argument("--no-candles", action="store_true", help="skip exact bar counts")
    ap.add_argument("--report", help="also write the report to this file")
    ap.add_argument("--selftest", nargs="?", metavar="DIR",
                    const=str(Path(__file__).resolve().parents[1] / "local" / "r411-causal-v2-m1" / "selftest-stats"))
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest(Path(args.selftest))
    if not args.dir:
        ap.print_usage()
        return 2
    text = render(compute(Path(args.dir), None if args.no_candles else Path(args.candles)))
    print(text, end="")
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(text, encoding="utf-8")
        print(f"report written: {args.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
