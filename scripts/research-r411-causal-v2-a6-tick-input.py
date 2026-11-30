"""R411 causal-v2 A6: build 2026 real-tick validation input for R411CausalTickVerify.mq5.

Reads local/r411-causal-v2-route/run1/candidates.csv (M15 rows) and writes:
  Common\\Files\\R411\\causal_v2_tick_input_v1.csv      M15 CB core trades, T >= 2026.01.05
  Common\\Files\\R411\\causal_v2_tick_input_all_v1.csv  all graded M15 (grade_cb=1), T >= 2026.01.05
  run1\\tick_input_map.csv / tick_input_all_map.csv       same rows + setup_id, risk_scale, year, diagnostics
Row format: id;tf;bar_time;end_time;dir;level;atr;ohlc_r;road_r  (bar_time = T - 60 s, end_time = T + 240 min)
Every output is created with mode 'x' (refuses to overwrite). Read-only on everything else.
Run: python -B scripts\\research-r411-causal-v2-a6-tick-input.py
"""
import csv
import os
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(ROOT, "local", "r411-causal-v2-route", "run1")
COMMON = r"C:\Users\NTD\AppData\Roaming\MetaQuotes\Terminal\Common\Files"
M1_FILE = os.path.join(COMMON, "BotVang", "bars_XAUUSDm_M1_20260105.csv")
OUT_CORE = os.path.join(COMMON, "R411", "causal_v2_tick_input_v1.csv")
OUT_ALL = os.path.join(COMMON, "R411", "causal_v2_tick_input_all_v1.csv")
MAP_CORE = os.path.join(RUN, "tick_input_map.csv")
MAP_ALL = os.path.join(RUN, "tick_input_all_map.csv")
CUTOFF = "2026.01.05 00:00:00"
FMT = "%Y.%m.%d %H:%M:%S"
HEADER = "id;tf;bar_time;end_time;dir;level;atr;ohlc_r;road_r"


def load_m1():
    bars = {}
    with open(M1_FILE, newline="") as f:
        r = csv.reader(f, delimiter=";")
        next(r)
        for row in r:
            bars[row[0]] = (float(row[2]), float(row[3]))  # high, low (Bid)
    return bars


def build(rows, m1, core_ids):
    out = []
    for n, x in enumerate(rows, 1):
        t = datetime.strptime(x["T"], FMT)
        prev_key = (t - timedelta(seconds=60)).strftime(FMT)
        side = 1 if x["side"] == "BUY" else -1
        b = float(x["B"])
        cur = m1.get(x["T"])
        prev = m1.get(prev_key)
        touch = lambda hl: (hl[1] <= b) if side > 0 else (hl[0] >= b)
        out.append({
            "id": n,
            "tf": "M15",
            "bar_time": prev_key,
            "end_time": (t + timedelta(minutes=240)).strftime(FMT),
            "dir": side,
            "level": "%.3f" % b,
            "atr": "%.6f" % float(x["atr_prev"]),
            "ohlc_r": "%.6f" % float(x["result_R"]),
            "road_r": "%.6f" % float(x["road_r"]),
            "setup_id": x["setup_id"],
            "risk_scale": x["risk_scale"],
            "year": x["year"],
            "T": x["T"],
            "core_cb": x["core_cb"],
            "first_fail_reason": x["first_fail_reason"],
            "core_id": core_ids.get(x["setup_id"], ""),
            # diagnostics for reading the tick result, not filters
            "m1_T_touch": "" if cur is None else int(touch(cur)),
            "prev_m1_missing": int(prev is None),
            "prev_m1_touch": "" if prev is None else int(touch(prev)),
        })
    return out


def write_input(path, recs):
    with open(path, "x", encoding="utf-8", newline="") as f:
        f.write(HEADER + "\r\n")
        for r in recs:
            f.write(";".join(str(r[k]) for k in HEADER.split(";")) + "\r\n")


def write_map(path, recs, extra):
    cols = HEADER.split(";") + extra
    with open(path, "x", encoding="utf-8", newline="") as f:
        f.write(";".join(cols) + "\r\n")
        for r in recs:
            f.write(";".join(str(r[k]) for k in cols) + "\r\n")


def main():
    for p in (OUT_CORE, OUT_ALL, MAP_CORE, MAP_ALL):
        if os.path.exists(p):
            raise SystemExit("refuse: exists " + p)
    with open(os.path.join(RUN, "candidates.csv"), newline="") as f:
        cand = [x for x in csv.DictReader(f, delimiter=";") if x["tf"] == "M15"]
    cand.sort(key=lambda x: (x["T"], x["setup_id"]))
    core = [x for x in cand if x["core_cb"] == "1" and x["T"] >= CUTOFF]
    graded = [x for x in cand if x["grade_cb"] == "1" and x["T"] >= CUTOFF]
    m1 = load_m1()
    core_recs = build(core, m1, {})
    core_ids = {r["setup_id"]: r["id"] for r in core_recs}
    all_recs = build(graded, m1, core_ids)
    diag = ["T", "m1_T_touch", "prev_m1_missing", "prev_m1_touch"]
    write_input(OUT_CORE, core_recs)
    write_input(OUT_ALL, all_recs)
    write_map(MAP_CORE, core_recs, ["setup_id", "risk_scale", "year"] + diag)
    write_map(MAP_ALL, all_recs, ["setup_id", "risk_scale", "year", "core_cb", "first_fail_reason", "core_id"] + diag)
    print("core rows", len(core_recs), "all graded rows", len(all_recs))


if __name__ == "__main__":
    main()
