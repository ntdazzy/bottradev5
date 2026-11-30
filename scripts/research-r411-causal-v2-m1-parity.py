#!/usr/bin/env python3
"""So parity 5 file xuất M1 causal-v2 (SPEC R411 mục 43.9) giữa hai thư mục (vd MQL và Python).

Usage:
  python -B scripts/research-r411-causal-v2-m1-parity.py --a DIR_A --b DIR_B
         [--label-a MQL --label-b PY] [--report FILE]
  python -B scripts/research-r411-causal-v2-m1-parity.py --selftest [DIR]

Chỉ đọc CSV, không gửi lệnh. Chế độ báo cáo luôn thoát mã 0.
Giá: so chuỗi sau khi chuẩn hóa 3 số lẻ; atr/strength: sai lệch tương đối <= 1e-6; cột khác: so chuỗi.
W1 chỉ là bối cảnh: bị loại khỏi so sánh pivots/zones/events nhưng được đếm riêng.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

TF411 = ("M15", "M30", "H1", "H4", "D1")
ZONE_TFS = ("M30", "H1", "H4", "D1")
TF_ORDER = ("M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1")
SPEC_COLS = {
    "pivots": "tf;side;bar_time;price;known_at;order",
    "zones": "zone_id;tf;family;role0;bottom;top;level;ul;ll;origin_time;known_at;atr;strength;"
             "version;members;aux;true_gap",
    "events": "zone_id;time;event;epoch;role;state",
    "snapshots": "checkpoint;zone_id;epoch;role;state;touch_count",
    "setups": "setup_id;tf;side;A;p1;B;p2;ready_at;state;break1_bar;break2_bar;touch_bar;"
              "break1_m1;break2_m1;touch_m1;ambiguous_reason;order_flag",
}
# name, file, key columns, sort column, exclude W1, TFs allowed by SPEC 43
FILES = (
    ("pivots", "pivots.csv", ("tf", "side", "bar_time"), "bar_time", True, TF411),
    ("zones", "zones.csv", ("zone_id",), "known_at", True, ZONE_TFS),
    ("events", "zone_events.csv", ("zone_id", "time", "event"), "time", True, ZONE_TFS),
    ("snapshots", "zone_snapshots.csv", ("checkpoint", "zone_id"), "checkpoint", False, ZONE_TFS),
    ("setups", "setups.csv", ("setup_id",), "ready_at", False, TF411),
)
PRICE_COLS = frozenset(("price", "bottom", "top", "level", "ul", "ll", "aux", "A", "p1", "B", "p2"))
TOL_COLS = frozenset(("atr", "strength"))
REL_TOL = 1e-6
FIRST_N = 15
PASS_BYTES = 256 * 1024 * 1024  # file lớn được chia nhiều lượt theo hash khóa để giới hạn RAM
Q3 = Decimal("0.001")


def norm_price(s: str) -> str:
    if s == "":
        return s
    try:
        d = Decimal(s)
    except InvalidOperation:
        return s
    if not d.is_finite():
        return s
    r = format(d.quantize(Q3, rounding=ROUND_HALF_UP), "f")
    return "0.000" if r == "-0.000" else r


def eq_price(a: str, b: str) -> bool:
    return a == b or norm_price(a) == norm_price(b)


def rel_diff(a: str, b: str):
    """(abs, rel) hoặc None nếu không phải số."""
    try:
        x, y = float(a), float(b)
    except ValueError:
        return None
    if x != x or y != y:
        return None
    d = abs(x - y)
    m = max(abs(x), abs(y))
    return d, (d / m if m > 0 else 0.0)


def eq_tol(a: str, b: str) -> bool:
    if a == b:
        return True
    if a == "" or b == "":
        return False
    rd = rel_diff(a, b)
    return rd is not None and rd[1] <= REL_TOL


def eq_str(a: str, b: str) -> bool:
    return a == b


def col_kind(c: str):
    return eq_price if c in PRICE_COLS else eq_tol if c in TOL_COLS else eq_str


def open_csv(path: Path):
    with open(path, "rb") as f:
        head = f.read(4)
    if head[:2] in (b"\xff\xfe", b"\xfe\xff"):
        enc = "utf-16"
    elif head[:3] == b"\xef\xbb\xbf":
        enc = "utf-8-sig"
    else:
        enc = "utf-8"
    return open(path, "r", encoding=enc, errors="replace", newline=""), enc


def read_header(path: Path):
    f, enc = open_csv(path)
    with f:
        for raw in f:
            line = raw.rstrip("\r\n").lstrip("﻿")
            if line and not line.isspace():
                return [c.strip() for c in line.split(";")], enc
    return [], enc


def iter_rows(path: Path, ncols: int, r: dict, side: str):
    f, _ = open_csv(path)
    with f:
        first = True
        for raw in f:
            line = raw.rstrip("\r\n")
            if not line or line.isspace():
                continue
            if first:
                first = False
                continue
            fields = line.split(";")
            if len(fields) == ncols + 1 and fields[-1].strip() == "":
                fields.pop()
                line = line[:line.rfind(";")]
            if len(fields) != ncols:
                r["malformed_" + side] += 1
                continue
            yield line, fields


def tf_getter(cols):
    if "tf" in cols:
        i = cols.index("tf")
        return lambda f: f[i].strip()
    for c in ("zone_id", "setup_id"):
        if c in cols:
            i = cols.index(c)
            return lambda f: f[i].strip().split("|", 1)[0]
    return lambda f: "?"


def key_getter(cols, keys):
    idx = [cols.index(k) for k in keys]
    if len(idx) == 1:
        i = idx[0]
        return lambda f: f[i].strip()
    return lambda f: "\x1f".join(f[i].strip() for i in idx)


def add_rec(r, t, key, kind, fa, fb, diffs):
    sk = (t == "", t, key)
    thr = r["thr"]
    if thr is not None and sk >= thr:
        return
    recs = r["recs"]
    recs.append((sk, kind, key, fa, fb, diffs))
    if len(recs) >= 4 * FIRST_N:
        recs.sort(key=lambda x: x[0])
        del recs[FIRST_N:]
        r["thr"] = recs[-1][0]


def compare_file(spec, da: Path, db: Path, pass_bytes: int = PASS_BYTES) -> dict:
    name, fname, keys, sortcol, excl_w1, allowed = spec
    pa, pb = da / fname, db / fname
    r = {"name": name, "file": fname, "keys": keys, "sortcol": sortcol, "excl_w1": excl_w1,
         "status": "OK", "warn": [], "rows_a": 0, "rows_b": 0, "w1_a": 0, "w1_b": 0,
         "malformed_a": 0, "malformed_b": 0, "dup_a": 0, "dup_b": 0,
         "both": 0, "a_only": 0, "b_only": 0, "equal": 0, "diff": 0,
         "col_mis": {}, "tol": {}, "per_tf": {}, "recs": [], "thr": None,
         "state_pairs": {}, "reason_pairs": {}, "cols_a": [], "cols_b": [], "cmp_cols": []}
    ea, eb = pa.is_file(), pb.is_file()
    if not ea and not eb:
        r["status"] = "MISSING_BOTH"
        return r
    ca, enca = read_header(pa) if ea else ([], "")
    cb, encb = read_header(pb) if eb else ([], "")
    if not ea:
        r["status"], ca = "MISSING_A", list(cb)
    if not eb:
        r["status"], cb = "MISSING_B", list(ca)
    r["cols_a"], r["cols_b"] = ca, cb
    spec_cols = SPEC_COLS[name].split(";")
    for side, cols, enc, exists in (("A", ca, enca, ea), ("B", cb, encb, eb)):
        if not exists:
            continue
        if enc == "utf-16":
            r["warn"].append(f"{side}: file is UTF-16 (SPEC 43.9 requires UTF-8)")
        if cols != spec_cols:
            miss = [c for c in spec_cols if c not in cols]
            extra = [c for c in cols if c not in spec_cols]
            r["warn"].append(f"{side}: header differs from SPEC 43.9"
                             + (f"; missing {miss}" if miss else "")
                             + (f"; extra {extra}" if extra else "")
                             + ("; column order differs" if not miss and not extra else ""))
        if len(set(cols)) != len(cols):
            r["warn"].append(f"{side}: duplicate column names in header")
    if any(k not in ca or k not in cb for k in keys):
        r["status"] = "KEY_COLS_MISSING"
        return r
    cmp_plan = [(c, ca.index(c), cb.index(c), col_kind(c)) for c in ca if c in cb and c not in keys]
    r["cmp_cols"] = [c for c, _, _, _ in cmp_plan]
    for c in r["cmp_cols"]:
        r["col_mis"][c] = 0
    same = ca == cb
    kfa, kfb = key_getter(ca, keys), key_getter(cb, keys)
    tfa, tfb = tf_getter(ca), tf_getter(cb)
    sia = ca.index(sortcol) if sortcol in ca else None
    sib = cb.index(sortcol) if sortcol in cb else None
    is_setups = name == "setups"
    sta = ca.index("state") if "state" in ca else None
    stb = cb.index("state") if "state" in cb else None
    rsa = ca.index("ambiguous_reason") if "ambiguous_reason" in ca else None
    rsb = cb.index("ambiguous_reason") if "ambiguous_reason" in cb else None
    seen_tf = {}

    def tfrow(tf):
        row = r["per_tf"].get(tf)
        if row is None:
            row = r["per_tf"][tf] = [0, 0, 0, 0, 0, 0]  # rows_a rows_b both a_only b_only equal
        return row

    def val(f, i, missing="<no row>"):
        if f is None:
            return missing
        if i is None:
            return "<no col>"
        v = f[i].strip()
        return v if v else "(empty)"

    def group(fa, fb):
        if not is_setups:
            return
        k = (val(fa, sta), val(fb, stb))
        r["state_pairs"][k] = r["state_pairs"].get(k, 0) + 1
        k = (val(fa, rsa), val(fb, rsb))
        r["reason_pairs"][k] = r["reason_pairs"].get(k, 0) + 1

    size = max(pa.stat().st_size if ea else 0, pb.stat().st_size if eb else 0)
    npass = max(1, -(-size // pass_bytes))
    r["passes"] = npass
    for ip in range(npass):
        amap = {}
        if ea:
            for line, f in iter_rows(pa, len(ca), r, "a"):
                key = kfa(f)
                if npass > 1 and hash(key) % npass != ip:
                    continue
                tf = tfa(f)
                seen_tf[tf] = True
                if excl_w1 and tf == "W1":
                    r["w1_a"] += 1
                    continue
                r["rows_a"] += 1
                tfrow(tf)[0] += 1
                if key in amap:
                    r["dup_a"] += 1
                    n = 2
                    while f"{key}\x1e{n}" in amap:
                        n += 1
                    key = f"{key}\x1e{n}"
                amap[key] = line
        bseen = set()
        if eb:
            for line, f in iter_rows(pb, len(cb), r, "b"):
                key = kfb(f)
                if npass > 1 and hash(key) % npass != ip:
                    continue
                tf = tfb(f)
                seen_tf[tf] = True
                if excl_w1 and tf == "W1":
                    r["w1_b"] += 1
                    continue
                r["rows_b"] += 1
                row = tfrow(tf)
                row[1] += 1
                if key in bseen:
                    r["dup_b"] += 1
                    n = 2
                    while f"{key}\x1e{n}" in bseen:
                        n += 1
                    key = f"{key}\x1e{n}"
                bseen.add(key)
                la = amap.pop(key, None)
                if la is None:
                    r["b_only"] += 1
                    row[4] += 1
                    add_rec(r, f[sib].strip() if sib is not None else "", key, "B_ONLY", None, f, [])
                    group(None, f)
                    continue
                r["both"] += 1
                row[2] += 1
                if same and la == line:
                    r["equal"] += 1
                    row[5] += 1
                    continue
                fa = la.split(";")
                diffs = []
                for c, i, j, eq in cmp_plan:
                    a, b = fa[i].strip(), f[j].strip()
                    if not eq(a, b):
                        diffs.append(c)
                        r["col_mis"][c] += 1
                        if eq is eq_tol:
                            rd = rel_diff(a, b) if a and b else None
                            t = r["tol"].setdefault(c, [0.0, 0.0, 0, 0])  # max_abs max_rel n_abs<=1e-6 n_other
                            if rd is None:
                                t[3] += 1
                            else:
                                t[0], t[1] = max(t[0], rd[0]), max(t[1], rd[1])
                                t[2 if rd[0] <= 1.0000001e-6 else 3] += 1
                if not diffs:
                    r["equal"] += 1
                    row[5] += 1
                    continue
                r["diff"] += 1
                ts = [x for x in ((fa[sia].strip() if sia is not None else ""),
                                  (f[sib].strip() if sib is not None else "")) if x]
                add_rec(r, min(ts) if ts else "", key, "DIFF", fa, f, diffs)
                group(fa, f)
        for key, la in amap.items():
            fa = la.split(";")
            r["a_only"] += 1
            tfrow(tfa(fa))[3] += 1
            add_rec(r, fa[sia].strip() if sia is not None else "", key, "A_ONLY", fa, None, [])
            group(fa, None)
        del amap, bseen
    r["recs"].sort(key=lambda x: x[0])
    del r["recs"][FIRST_N:]
    ok_tfs = set(allowed) | ({"W1"} if excl_w1 else set())
    bad = sorted(t for t in seen_tf if t not in ok_tfs)
    if bad:
        r["warn"].append(f"TF values outside SPEC 43 for this file: {bad}")
    if not excl_w1 and "W1" in seen_tf:
        r["warn"].append("W1 rows present and compared (SPEC 43: W1 is context-only, not expected here)")
    for side in ("a", "b"):
        if r["malformed_" + side]:
            r["warn"].append(f"{side.upper()}: {r['malformed_' + side]} malformed rows skipped (wrong column count)")
        if r["dup_" + side]:
            r["warn"].append(f"{side.upper()}: {r['dup_' + side]} duplicate keys (compared by occurrence)")
    return r


def pct(eq: int, total: int) -> str:
    if total == 0:
        return "n/a"
    x = eq * 10000 // total  # làm tròn xuống: 100.00% chỉ khi khớp hết
    return f"{x // 100}.{x % 100:02d}%"


def file_pct(r) -> str:
    return pct(r["equal"], r["both"] + r["a_only"] + r["b_only"])


def tf_sort(tf):
    return (TF_ORDER.index(tf) if tf in TF_ORDER else len(TF_ORDER), tf)


def table(headers, rows, indent="  "):
    w = [len(h) for h in headers]
    for row in rows:
        w = [max(a, len(str(b))) for a, b in zip(w, row)]
    fmt = lambda row: indent + "  ".join(str(v).rjust(w[i]) if i else str(v).ljust(w[i])
                                         for i, v in enumerate(row))
    return [fmt(headers)] + [fmt(row) for row in rows]


def show_key(key: str) -> str:
    base, _, dup = key.partition("\x1e")
    s = "(" + ", ".join(base.split("\x1f")) + ")"
    return s + (f" [duplicate #{dup}]" if dup else "")


def render_file(r, la, lb) -> list:
    out = [f"== {r['name']} ({r['file']}) key=({', '.join(r['keys'])}) =="]
    out.append(f"status: {r['status']}" + (f" (hash passes: {r.get('passes', 1)})" if r.get("passes", 1) > 1 else ""))
    if r["status"] in ("MISSING_BOTH", "KEY_COLS_MISSING"):
        out += [f"WARNING: {w}" for w in r["warn"]]
        return out
    line = f"rows: {la}={r['rows_a']} {lb}={r['rows_b']}"
    if r["excl_w1"]:
        line += f" | W1 excluded (context only): {la}={r['w1_a']} {lb}={r['w1_b']}"
    out.append(line)
    out.append(f"keys: both={r['both']} {la}-only={r['a_only']} {lb}-only={r['b_only']} | "
               f"equal={r['equal']} diff={r['diff']} | match {file_pct(r)}")
    out += [f"WARNING: {w}" for w in r["warn"]]
    rows = []
    for tf in sorted(r["per_tf"], key=tf_sort):
        ra, rb, both, ao, bo, eq = r["per_tf"][tf]
        rows.append([tf, ra, rb, both, ao, bo, eq, both - eq, pct(eq, both + ao + bo)])
    if rows:
        out.append("per TF:")
        out += table(["TF", la, lb, "both", f"{la}-only", f"{lb}-only", "equal", "diff", "match%"], rows)
    out.append("column mismatches on common keys:")
    out += table(["column", "mismatches"], [[c, r["col_mis"][c]] for c in r["cmp_cols"]])
    for c, (mabs, mrel, n6, nother) in sorted(r["tol"].items()):
        out.append(f"  {c}: max_abs_diff={mabs:.3g} max_rel_diff={mrel:.3g} "
                   f"(abs<=1e-6, likely 6-dp rounding: {n6}; larger/non-numeric: {nother})")
    extra_a = [c for c in r["cols_a"] if c not in r["cols_b"]]
    extra_b = [c for c in r["cols_b"] if c not in r["cols_a"]]
    if extra_a or extra_b:
        out.append(f"  not compared (column only on one side): {la}={extra_a} {lb}={extra_b}")
    if r["name"] == "setups" and (r["state_pairs"] or r["reason_pairs"]):
        out.append(f"setup mismatches by state ({la} -> {lb}):")
        out += table(["state", "count"], [[f"{a} -> {b}", n] for (a, b), n in
                                          sorted(r["state_pairs"].items(), key=lambda x: (-x[1], x[0]))])
        out.append(f"setup mismatches by ambiguous_reason ({la} -> {lb}):")
        out += table(["ambiguous_reason", "count"], [[f"{a} -> {b}", n] for (a, b), n in
                                                     sorted(r["reason_pairs"].items(), key=lambda x: (-x[1], x[0]))])
    if r["recs"]:
        out.append(f"first {len(r['recs'])} mismatches by {r['sortcol']}:")
        cols = list(r["cols_a"]) + [c for c in r["cols_b"] if c not in r["cols_a"]]
        ia = {c: i for i, c in enumerate(r["cols_a"])}
        ib = {c: i for i, c in enumerate(r["cols_b"])}
        wc = max(len(c) for c in cols)
        for n, (sk, kind, key, fa, fb, diffs) in enumerate(r["recs"], 1):
            out.append(f"  #{n} {kind} key={show_key(key)} {r['sortcol']}={sk[1] or '(empty)'}"
                       + (f" diff_cols={','.join(diffs)}" if diffs else ""))
            va = [("<no row>" if fa is None else (fa[ia[c]].strip() if c in ia else "<no col>")) for c in cols]
            vb = [("<no row>" if fb is None else (fb[ib[c]].strip() if c in ib else "<no col>")) for c in cols]
            wa = max([len(la)] + [len(v) for v in va])
            out.append(f"      {'column'.ljust(wc)}  {la.ljust(wa)}  {lb}")
            for c, a, b in zip(cols, va, vb):
                out.append(f"    {'*' if c in diffs else ' '} {c.ljust(wc)}  {a.ljust(wa)}  {b}")
    return out


def verdict(results) -> str:
    parts = []
    for r in results:
        if r["status"] == "MISSING_BOTH":
            parts.append(f"{r['name']} MISSING")
        elif r["status"] == "KEY_COLS_MISSING":
            parts.append(f"{r['name']} KEY_COLS_MISSING")
        else:
            s = f"{r['name']} {file_pct(r)}"
            if r["status"] != "OK":
                s += f" ({r['status']})"
            parts.append(s)
    return "PARITY " + " | ".join(parts)


def compare_all(da, db, pass_bytes: int = PASS_BYTES):
    return [compare_file(spec, Path(da), Path(db), pass_bytes) for spec in FILES]


def render(results, la, lb, da, db) -> str:
    out = ["R411 causal-v2 M1 parity report (SPEC 43.9)",
           f"A = {la}: {da}", f"B = {lb}: {db}",
           "rules: prices normalized to 3 dp then exact; atr/strength rel tol 1e-6; other columns exact string", ""]
    for r in results:
        out += render_file(r, la, lb)
        out.append("")
    exact = all(r["status"] == "OK" and r["a_only"] == r["b_only"] == r["diff"] == 0 for r in results)
    out.append(verdict(results))
    out.append("PARITY_EXACT " + ("yes" if exact else "no"))
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- self-test
def _write(path: Path, header: str, rows, bom=False, crlf=False):
    nl = "\r\n" if crlf else "\n"
    text = nl.join([header] + [";".join(r) for r in rows]) + nl
    path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8"))


def selftest(base: Path) -> int:
    base = base.resolve()
    da, db = base / "A", base / "B"
    for d in (da, db):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
    t0, t1, t2 = "2023.01.02 10:00:00", "2023.01.02 10:15:00", "2023.01.02 11:00:00"
    # pivots: 1 giá lệch, 1 dòng thiếu ở B, 1 giá chỉ khác định dạng, 1 dòng W1 (loại, đếm riêng)
    piv_a = [["M15", "H", t0, "2050.120", t1, "SINGLE"],
             ["M15", "L", t1, "2049.500", t2, "SINGLE"],
             ["H1", "H", t0, "2051.000", t2, "HIGH_FIRST"],
             ["M30", "L", t2, "2048.000", t2, "SINGLE"],
             ["W1", "H", t0, "2060.000", t2, "SINGLE"]]
    piv_b = [["M15", "H", t0, "2050.130", t1, "SINGLE"],
             ["M15", "L", t1, "2049.5", t2, "SINGLE"],
             ["H1", "H", t0, "2051.000", t2, "HIGH_FIRST"],
             ["W1", "H", t0, "2060.000", t2, "SINGLE"]]
    z1, z2, z3 = f"M30|CLASSIC_V|{t0}|v1", f"H1|SWING_HIGH|{t0}|v1", f"W1|GAP_BULL|{t0}|v1"
    zon_a = [[z1, "M30", "CLASSIC_V", "SUP", "2050.000", "2050.000", "2050.000", "", "", t0, t2,
              "3.456789", "0.812345", "1", "", "2050.500", ""],
             [z2, "H1", "SWING_HIGH", "RES", "2051.000", "2055.000", "2055.000", "", "", t0, t2,
              "4.000000", "1.500000", "1", "", "", ""],
             [z3, "W1", "GAP_BULL", "SUP", "2040.000", "2045.000", "2042.000", "2040.000", "2045.000",
              t0, t2, "20.000000", "1.000000", "1", "", "", "1"]]
    zon_b = [list(zon_a[0]), list(zon_a[1]), list(zon_a[2])]
    zon_b[0][11] = "3.4567891"   # atr trong dung sai (rel ~2.9e-8)
    zon_b[1][12] = "1.500100"    # strength ngoài dung sai (rel ~6.7e-5)
    zon_b[1][4] = "2051.001"     # bottom lệch 0.001
    ev_a = [[z1, t2, "TOUCH_FIRST", "0", "SUP", "USED"],
            [z1, "2023.01.02 12:00:00", "INVALID", "0", "SUP", "USED"],
            [z1, "2023.01.02 12:00:00", "FLIP", "1", "RES", "FLIPPED_FRESH"],
            [z1, "2023.01.02 12:00:00", "FLIP", "1", "RES", "FLIPPED_FRESH"]]   # trùng khóa ở A
    ev_b = [[z1, t2, "TOUCH_FIRST", "0", "SUP", "USED"],
            [z1, "2023.01.02 12:00:00", "FLIP", "1", "RES", "FLIPPED_FRESH"],
            [z2, "2023.01.03 00:00:00", "TOUCH_FIRST", "0", "RES", "USED"]]
    snap = [["2023.04.01 00:00:00", z1, "1", "RES", "FLIPPED_FRESH", "0"],
            ["2023.04.01 00:00:00", z2, "0", "RES", "USED", "3"]]
    s1 = f"M15|SELL|{t0}|{t1}|{t2}|2023.01.02 11:15:00"
    s2 = f"M15|BUY|{t0}|{t1}|{t2}|2023.01.02 11:30:00"
    set_a = [[s1, "M15", "SELL", "2040.000", "2050.000", "2045.000", "2052.000", "2023.01.02 12:15:00",
              "USED", "2023.01.02 12:30:00", "2023.01.02 12:45:00", "2023.01.02 13:00:00", "", "", "", "", "0"],
             [s2, "M15", "BUY", "2060.000", "2050.000", "2055.000", "2048.000", "2023.01.02 12:30:00",
              "EXPIRED", "", "", "", "", "", "", "", "0"]]
    set_b = [list(set_a[0]), list(set_a[1])]
    set_b[0][8], set_b[0][11], set_b[0][14], set_b[0][15] = "AMBIGUOUS", "", "2023.01.02 13:07:00", "TOUCH_SAME_M1"
    for d, piv, zon, ev, bom, crlf in ((da, piv_a, zon_a, ev_a, False, False), (db, piv_b, zon_b, ev_b, True, True)):
        _write(d / "pivots.csv", SPEC_COLS["pivots"], piv, bom, crlf)
        _write(d / "zones.csv", SPEC_COLS["zones"], zon, bom, crlf)
        _write(d / "zone_events.csv", SPEC_COLS["events"], ev, bom, crlf)
        _write(d / "zone_snapshots.csv", SPEC_COLS["snapshots"], snap, bom, crlf)
        _write(d / "setups.csv", SPEC_COLS["setups"], set_a if d == da else set_b, bom, crlf)

    checks = []

    def check(name, cond):
        checks.append((name, bool(cond)))

    for pb_ in (PASS_BYTES, 64):  # 64 byte: ép chia nhiều lượt hash, kết quả phải y hệt
        res = {r["name"]: r for r in compare_all(da, db, pb_)}
        tag = "single-pass" if pb_ == PASS_BYTES else "multi-pass"
        p, z, e, s, u = (res[k] for k in ("pivots", "zones", "events", "snapshots", "setups"))
        check(f"{tag}: hash passes used", (e["passes"] > 1) == (pb_ == 64))
        check(f"{tag}: pivots price mismatch detected", p["col_mis"]["price"] == 1)
        check(f"{tag}: pivots missing row detected (A-only=1)", p["a_only"] == 1 and p["b_only"] == 0)
        check(f"{tag}: pivots '2049.5' == '2049.500' and BOM/CRLF tolerated", p["equal"] == 2 and p["both"] == 3)
        check(f"{tag}: pivots W1 excluded but counted", p["w1_a"] == 1 and p["w1_b"] == 1 and "W1" not in p["per_tf"])
        check(f"{tag}: pivots match% 50.00", file_pct(p) == "50.00%")
        check(f"{tag}: zones atr within tolerance not flagged", z["col_mis"]["atr"] == 0)
        check(f"{tag}: zones strength outside tolerance flagged", z["col_mis"]["strength"] == 1)
        check(f"{tag}: zones bottom 0.001 price mismatch flagged", z["col_mis"]["bottom"] == 1)
        check(f"{tag}: zones W1 excluded", z["w1_a"] == 1 and z["both"] == 2 and z["equal"] == 1)
        check(f"{tag}: events missing/extra rows", e["a_only"] == 2 and e["b_only"] == 1 and e["dup_a"] == 1)
        check(f"{tag}: snapshots identical -> 100.00%", file_pct(s) == "100.00%")
        check(f"{tag}: setups state pair grouped", u["state_pairs"] == {("USED", "AMBIGUOUS"): 1})
        check(f"{tag}: setups reason pair grouped", u["reason_pairs"] == {("(empty)", "TOUCH_SAME_M1"): 1})
        check(f"{tag}: setups diff columns", u["diff"] == 1 and u["col_mis"]["touch_bar"] == 1
              and u["col_mis"]["touch_m1"] == 1 and u["col_mis"]["A"] == 0)
        check(f"{tag}: first mismatches sorted by time", [x[0][1] for x in p["recs"]] == sorted(x[0][1] for x in p["recs"]))
        rep = render(list(res.values()), "MQL", "PY", da, db)
        check(f"{tag}: verdict line", "PARITY pivots 50.00% | zones 50.00% | events 40.00% | "
                                       "snapshots 100.00% | setups 50.00%" in rep and "PARITY_EXACT no" in rep)
    same = compare_all(da, da)
    check("A vs A: exact parity", all(r["equal"] == r["both"] and r["a_only"] == r["b_only"] == 0 for r in same)
          and "PARITY_EXACT yes" in render(same, "A", "A", da, da))
    (db / "zone_snapshots.csv").unlink()
    miss = {r["name"]: r for r in compare_all(da, db)}
    check("missing file reported", miss["snapshots"]["status"] == "MISSING_B" and file_pct(miss["snapshots"]) == "0.00%")
    _write(db / "zone_snapshots.csv", SPEC_COLS["snapshots"], snap, True, True)

    print(render(compare_all(da, db), "MQL", "PY", da, db))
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
    ap = argparse.ArgumentParser(description="R411 causal-v2 M1 parity report (SPEC 43.9)")
    ap.add_argument("--a", help="export dir A (e.g. MQL)")
    ap.add_argument("--b", help="export dir B (e.g. Python)")
    ap.add_argument("--label-a", default="A")
    ap.add_argument("--label-b", default="B")
    ap.add_argument("--report", help="also write the report to this file")
    ap.add_argument("--selftest", nargs="?", metavar="DIR",
                    const=str(Path(__file__).resolve().parents[1] / "local" / "r411-causal-v2-m1" / "selftest-parity"),
                    help="build synthetic dirs under DIR and check the tool")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest(Path(args.selftest))
    if not args.a or not args.b:
        ap.print_usage()
        print("error: --a and --b are required (or --selftest)")
        return 0
    for d in (args.a, args.b):
        if not Path(d).is_dir():
            print(f"WARNING: not a directory: {d}")
    text = render(compare_all(args.a, args.b), args.label_a, args.label_b, args.a, args.b)
    print(text, end="")
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(text, encoding="utf-8")
        print(f"report written: {args.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
