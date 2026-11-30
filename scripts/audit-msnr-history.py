"""Read-only MSNR candle audit; never places orders or reports trading profit.

Python translation is NOT claimed to be Pine until native fixture comparison.
All settings are fixed to the 2026-10-06 research indicator defaults.
"""
import argparse
import hashlib
import json
import math
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/pine/BotVang_MSNR_Zones.pine"
LOCKED_SOURCE = "47E5D390244F6FD063B053EAC9DE4F6C3B37C94567A2FACDDF27049899154CBB"
SETTINGS = dict(chart_minutes=5, source_minutes=[5, 60, 240], band_atr=.05,
                doji_ratio=.10, keep_per_family=8, life_bars=300,
                pivot_len=3, ote_from=.62, ote_to=.79, leave_atr=.5,
                rebound_atr=.25, min_tick=.001)


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def load(paths):
    frames, sources = [], []
    for path in paths:
        frame = pd.read_csv(path, sep=";")
        frame["time"] = pd.to_datetime(frame["time"], format="%Y.%m.%d %H:%M:%S", utc=True)
        sources.append(dict(path=str(path), sha256=sha(path), rows=len(frame),
                            first=str(frame.time.iloc[0]), last=str(frame.time.iloc[-1])))
        frames.append(frame)
    bars = pd.concat(frames, ignore_index=True).sort_values("time")
    duplicates = bars[bars.time.duplicated(keep=False)]
    if len(duplicates) and duplicates.groupby("time")[["open", "high", "low", "close"]].nunique().max().max() > 1:
        raise ValueError("Conflicting OHLC rows in source overlap")
    bars = bars.drop_duplicates("time").set_index("time")
    if not bars.index.is_monotonic_increasing or bars.index.has_duplicates:
        raise ValueError("Unordered or duplicate timestamps")
    prices = bars[["open", "high", "low", "close"]].to_numpy(float)
    if (not np.isfinite(prices).all() or np.any(prices[:, 1] < prices[:, [0, 2, 3]].max(axis=1))
            or np.any(prices[:, 2] > prices[:, [0, 1, 3]].min(axis=1))):
        raise ValueError("Invalid source OHLC")
    return bars, sources


def aggregate(bars, minutes):
    frame = bars.resample(f"{minutes}min", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"})
    frame["m1_count"] = bars.close.resample(f"{minutes}min").count()
    return frame.dropna().copy()


def packet(frame):
    """Causal closed-source formulas. Pivot tie rule remains a parity target."""
    o, h, l, c = (frame[name].to_numpy(float) for name in ["open", "high", "low", "close"])
    times = frame.index.as_unit("s").asi8
    n = len(c)
    atr = np.full(n, np.nan)
    prev = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(abs(h - prev), abs(l - prev)))
    if n >= 14:
        atr[13] = tr[:14].mean()
        for i in range(14, n):
            atr[i] = (atr[i - 1] * 13 + tr[i]) / 14
    pair = np.zeros(n, dtype=int)
    doji = np.zeros(n, dtype=int)
    gap = np.zeros(n, dtype=int)
    gap_lo, gap_hi = np.full(n, np.nan), np.full(n, np.nan)
    side, leg_lo, leg_hi = np.zeros(n, dtype=int), np.full(n, np.nan), np.full(n, np.nan)
    ph, pl = np.full(n, np.nan), np.full(n, np.nan)
    last_high = last_low = None
    high_time = low_time = None
    for i in range(n):
        if i >= 1:
            old_up, old_down, up, down = c[i-1] > o[i-1], c[i-1] < o[i-1], c[i] > o[i], c[i] < o[i]
            pair[i] = -1 if old_up and down else 1 if old_down and up else 2 if old_up and up else -2 if old_down and down else 0
        if i >= 2:
            small = h[i-1] > l[i-1] and abs(c[i-1] - o[i-1]) <= (h[i-1] - l[i-1]) * .10
            doji[i] = 1 if small and c[i-2] > o[i-2] and c[i] > o[i] and c[i] > h[i-1] else -1 if small and c[i-2] < o[i-2] and c[i] < o[i] and c[i] < l[i-1] else 0
            gap[i] = 1 if l[i] > h[i-2] and c[i-1] > h[i-2] else -1 if h[i] < l[i-2] and c[i-1] < l[i-2] else 0
            if gap[i]:
                gap_lo[i], gap_hi[i] = (h[i-2], l[i]) if gap[i] == 1 else (h[i], l[i-2])
        if i >= 6:
            j = i - 3
            if h[j] >= max(h[j-3:j]) and h[j] > max(h[j+1:i+1]):
                ph[i] = h[j]
            if l[j] <= min(l[j-3:j]) and l[j] < min(l[j+1:i+1]):
                pl[i] = l[j]
            if not math.isnan(ph[i]) and math.isnan(pl[i]):
                if last_low is not None and low_time < times[j] and ph[i] > last_low:
                    side[i], leg_lo[i], leg_hi[i] = 1, last_low, ph[i]
                last_high, high_time = ph[i], times[j]
            if not math.isnan(pl[i]) and math.isnan(ph[i]):
                if last_high is not None and high_time < times[j] and last_high > pl[i]:
                    side[i], leg_lo[i], leg_hi[i] = -1, pl[i], last_high
                last_low, low_time = pl[i], times[j]
    return dict(t=times, o=o, h=h, l=l, c=c, atr=atr, pair=pair, doji=doji,
                gap=gap, gap_lo=gap_lo, gap_hi=gap_hi, side=side,
                leg_lo=leg_lo, leg_hi=leg_hi, ph=ph, pl=pl)


@dataclass
class Zone:
    identity: str
    kind: str
    tf: int
    side: int
    lo: float
    hi: float
    atr: float
    known: int
    origin: int
    age: int = 0
    status: int = 0
    touches: int = 0
    armed: bool = False
    visiting: bool = False
    visit: dict | None = None


def run(bars, stop=None, collect=True):
    if stop is not None:
        bars = bars[bars.index < pd.Timestamp(stop)]
    frames = {tf: aggregate(bars, tf) for tf in [5, 60, 240]}
    packets = {tf: packet(frame) for tf, frame in frames.items()}
    chart = packets[5]
    last_observed = int(bars.index[-1].timestamp()) + 60
    zones, visits, formations, trace = [], [], [], []
    seen = {tf: None for tf in [5, 60, 240]}

    def finish(z, reason, at):
        if z.visit is not None:
            z.visit["ended"] = at
            z.visit["end_reason"] = reason
            z.visit = None

    def add(kind, tf, direction, lo, hi, atr, origin, at, previous_close):
        if not all(math.isfinite(x) for x in [lo, hi, atr]) or atr <= 0 or hi < lo:
            return
        identity = f"{tf}:{kind}:{origin}:{direction}:{lo:.3f}"
        if any(z.identity == identity for z in zones):
            return
        family = [z for z in zones if z.kind == kind and z.tf == tf]
        if len(family) >= 8:
            old = family[0]
            finish(old, "CAP_EVICTED", at)
            zones.remove(old)
        armed = previous_close > hi + atr * .5 if direction == 1 else previous_close < lo - atr * .5
        z = Zone(identity, kind, tf, direction, lo, hi, atr, at, origin, armed=armed)
        zones.append(z)
        event = dict(known=at, origin=origin, kind=kind, tf=tf, side=direction, lo=lo, hi=hi, atr=atr)
        if collect:
            formations.append(event)
        trace.append([at, "CREATE", identity, round(lo, 8), round(hi, 8)])

    for i, at in enumerate(chart["t"]):
        at = int(at)
        # This is the chart opening time. Its OHLC is NOT read before close.
        if at > last_observed or i == 0:
            continue
        pt = int(chart["t"][i-1])
        h, l, c, a = (chart[key][i-1] for key in ["h", "l", "c", "atr"])
        for z in zones:
            if z.status or z.known > pt:
                continue
            touch = l <= z.hi and h >= z.lo
            away = c - z.hi if z.side == 1 else z.lo - c
            if z.armed and not z.visiting and touch:
                finish(z, "NEXT_VISIT", at)
                z.touches += 1
                z.armed, z.visiting = False, True
                visit = dict(zone=z.identity, kind=z.kind, tf=z.tf, side=z.side,
                             lo=z.lo, hi=z.hi, known=z.known, touch_bar=pt,
                             observed=at, visit_no=z.touches, reclaimed=False,
                             reclaim_at=None, pierced=False, max_close_bounce_atr=0.,
                             ended=None, end_reason="CENSORED")
                z.visit = visit
                visits.append(visit)
                trace.append([at, "TOUCH", z.identity, z.touches])
            elif not touch and away >= z.atr * .5:
                z.visiting, z.armed = False, True
            if z.visit is not None:
                visit = z.visit
                visit["max_close_bounce_atr"] = max(visit["max_close_bounce_atr"], max(0., away/z.atr))
                if touch:
                    visit["pierced"] |= bool(l < z.lo if z.side == 1 else h > z.hi)
                    reacted = c > z.hi and c-l >= a*.25 if z.side == 1 else c < z.lo and h-c >= a*.25
                    if reacted and not visit["reclaimed"]:
                        visit["reclaimed"], visit["reclaim_at"] = True, at
                        trace.append([at, "RECLAIM_CLOSED", z.identity, round(c, 8)])
        for tf, source in packets.items():
            # Match request.security(... source[1]): previous source bar only.
            j = bisect_right(source["t"], at) - 2
            if j < 0:
                continue
            origin, known = int(source["t"][j]), int(source["t"][j]) + tf*60
            if known > at or seen[tf] == known:
                continue
            seen[tf] = known
            sc, atr, leg_side = float(source["c"][j]), float(source["atr"][j]), int(source["side"][j])
            flips = []
            for z in zones:
                if z.tf != tf or z.status:
                    continue
                z.age += 1
                broken = sc < z.lo if z.side == 1 else sc > z.hi
                if broken and origin >= z.known:
                    z.status = 1
                    finish(z, "BROKEN", at)
                    if z.kind in ["A/V", "GAP", "DOJI"]:
                        flips.append(z)
                elif z.age > 300:
                    z.status = 3
                    finish(z, "EXPIRED", at)
                elif leg_side and z.kind == "OTE":
                    z.status = 2
                    finish(z, "REPLACED_LEG", at)
                if z.status:
                    trace.append([at, "END", z.identity, z.status])
            for z in flips:
                add("FLIP", tf, -z.side, z.lo, z.hi, z.atr, origin, at, c)
            band = max(.001, atr*.05)
            pair = int(source["pair"][j])
            if pair and j >= 1:
                level = float(source["c"][j-1])
                add("A/V" if abs(pair) == 1 else "GAP", tf, 1 if pair > 0 else -1,
                    level-band, level+band, atr, origin, at, c)
            doji, gap = int(source["doji"][j]), int(source["gap"][j])
            if doji:
                level = float(source["o"][j])
                add("DOJI", tf, doji, level-band, level+band, atr, origin, at, c)
            if gap:
                add("FVG", tf, gap, float(source["gap_lo"][j]), float(source["gap_hi"][j]), atr, origin, at, c)
            if leg_side:
                bottom, top = float(source["leg_lo"][j]), float(source["leg_hi"][j])
                lo, hi = (top-(top-bottom)*.79, top-(top-bottom)*.62) if leg_side == 1 else (bottom+(top-bottom)*.62, bottom+(top-bottom)*.79)
                if (leg_side == 1 and sc >= lo) or (leg_side == -1 and sc <= hi):
                    add("OTE", tf, leg_side, lo, hi, atr, origin, at, c)
    return dict(visits=visits, formations=formations, trace=trace, frames=frames,
                packets=packets, state=[vars(z) | {"visit": None} for z in zones])


def summary(visits):
    frame = pd.DataFrame(visits)
    frame["year"] = pd.to_datetime(frame.touch_bar, unit="s", utc=True).dt.year
    frame = frame[frame.year.isin([2025, 2026])].copy()
    frame["bucket"] = frame.visit_no.clip(upper=4)
    frame["broken_without_reclaim"] = (frame.end_reason == "BROKEN") & ~frame.reclaimed
    frame["censored"] = frame.end_reason.isin(["CENSORED", "CAP_EVICTED", "REPLACED_LEG", "EXPIRED"])
    tables = {}
    for name, keys in [("by_year_visit", ["year", "bucket"]),
                       ("by_kind_timeframe_visit", ["year", "kind", "tf", "bucket"])]:
        result = frame.groupby(keys).agg(visits=("zone", "size"),
            reclaim_closed=("reclaimed", "sum"), pierced=("pierced", "sum"),
            broken_without_reclaim=("broken_without_reclaim", "sum"), censored=("censored", "sum"),
            median_close_bounce_atr=("max_close_bounce_atr", "median")).reset_index()
        result["reclaim_percent_descriptive"] = result.reclaim_closed/result.visits*100
        tables[name] = result
    return frame, tables


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bars", nargs="+", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pine-source", type=Path, default=SOURCE)
    parser.add_argument("--render-existing", action="store_true")
    args = parser.parse_args()
    out = args.out.resolve()
    if args.render_existing:
        if not out.is_relative_to((ROOT/"local").resolve()) or not (out/"visits.csv").is_file():
            raise ValueError("An existing audit below repo/local is required")
        from PIL import Image, ImageDraw, ImageFont
        bars, _ = load(args.bars)
        chart = aggregate(bars, 5)
        visits = pd.read_csv(out/"visits.csv")
        image = Image.new("RGB", (1280, 880), "white")
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 18)
        small = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 14)
        for row, year in enumerate([2025, 2026]):
            for col, positive in enumerate([True, False]):
                eligible = visits[(visits.year == year) & (visits.kind == "A/V") & (visits.tf == 5)
                    & (visits.touch_bar >= pd.Timestamp(f"{year}-02-01", tz="UTC").timestamp())]
                eligible = eligible[eligible.reclaimed] if positive else eligible[(eligible.end_reason == "BROKEN") & ~eligible.reclaimed]
                sample = eligible.iloc[0]
                touch_time = pd.Timestamp(int(sample.touch_bar), unit="s", tz="UTC")
                center = chart.index.get_indexer([touch_time])[0]
                if center < 0 or sample.known > sample.touch_bar:
                    raise ValueError("Example time or known time mismatch")
                window = chart.iloc[max(0, center-24):center+25]
                left, top, width, height = 25+col*640, 115+row*400, 580, 245
                bottom = top+height
                minimum, maximum = min(window.low.min(), sample.lo), max(window.high.max(), sample.hi)
                pad = max((maximum-minimum)*.1, .01)
                minimum, maximum = minimum-pad, maximum+pad
                y = lambda value: bottom-(float(value)-minimum)/(maximum-minimum)*height
                x = lambda index: left+index/max(1,len(window)-1)*width
                times = window.index.as_unit("s").asi8
                zone_start = int(np.searchsorted(times,int(sample.known)))
                zone_end = len(window)-1 if pd.isna(sample.ended) else min(len(window)-1,int(np.searchsorted(times,int(sample.ended))))
                draw.rectangle((x(zone_start),y(sample.hi),x(zone_end),y(sample.lo)),fill="#e7f2fa",outline="#497ea5",width=2)
                for index, candle in enumerate(window.itertuples()):
                    color = "#1c8e75" if candle.close>=candle.open else "#c75c58"
                    px = x(index)
                    draw.line((px,y(candle.high),px,y(candle.low)),fill=color,width=2)
                    body_top, body_bottom = sorted([y(candle.open),y(candle.close)])
                    draw.rectangle((px-3,body_top,px+3,max(body_bottom,body_top+1)),fill=color)
                tx = x(center-max(0,center-24))
                draw.line((tx,top,tx,bottom),fill="#263c4d",width=1)
                marker_at = sample.reclaim_at if positive else sample.ended
                marker_index = chart.index.searchsorted(pd.Timestamp(int(marker_at),unit="s",tz="UTC"))-1
                start_index = max(0,center-24)
                if start_index <= marker_index < start_index+len(window):
                    px, py = x(marker_index-start_index), y(chart.close.iloc[marker_index])
                    draw.ellipse((px-6,py-6,px+6,py+6),fill="white",outline="#168a74" if positive else "#c75c58",width=3)
                role = "hỗ trợ" if sample.side == 1 else "kháng cự"
                title = f"{year} · M5 · {role} · " + ("Có râu bật lại" if positive else "Bị phá trước khi bật đủ")
                draw.text((left,top-36),title,fill="#172b37",font=font)
                draw.text((left,bottom+10),str(touch_time)+" · lần chạm "+str(int(sample.visit_no)),fill="#172b37",font=small)
                draw.text((left,bottom+32),f"Vùng {sample.lo:.3f}–{sample.hi:.3f}; biết từ "+str(pd.Timestamp(int(sample.known),unit="s",tz="UTC")),fill="#172b37",font=small)
                draw.text((left+width-65,top),f"{maximum:.2f}",fill="#596a75",font=small)
                draw.text((left+width-65,bottom-18),f"{minimum:.2f}",fill="#596a75",font=small)
        draw.text((25,18),"Giá thật MT5/Exness · ví dụ đầu tiên theo tiêu chí cố định: có râu và vùng bị phá",fill="#172b37",font=font)
        draw.text((25,49),"Vùng xanh: MSNR A/V; vạch đứng: chạm đầu đợt; vòng xanh: râu đạt điều kiện; vòng đỏ: nến phá vùng.",fill="#172b37",font=small)
        draw.text((25,850),"Râu cuối nến không chứng minh vào được ngay giữa nến. Không phải lợi nhuận hay tỷ lệ thắng.",fill="#9b3d2f",font=font)
        image.save(out/"reaction_examples.png")
        print("EXAMPLES",out/"reaction_examples.png")
        return
    if not out.is_relative_to((ROOT/"local").resolve()) or out.exists():
        raise ValueError("Choose a NEW output directory below repo/local")
    if sha(args.pine_source) != LOCKED_SOURCE:
        raise ValueError("Baseline source differs: pass --pine-source local/msnr-indicator-20261006/history-v3/indicator_source.pine for the archived pre-cap audit")
    bars, source_info = load(args.bars)
    # Warmup is fixed before the measurement window. Never tuned from outcomes.
    bars = bars[bars.index >= pd.Timestamp("2024-06-01", tz="UTC")]
    out.mkdir(parents=True)
    manifest = dict(pine_sha256=LOCKED_SOURCE, pine_path=str(args.pine_source), settings=SETTINGS, sources=source_info,
                    warmup_start="2024-06-01 UTC", data_first=str(bars.index[0]),
                    data_last=str(bars.index[-1]), price_type="M1 Bid OHLC; not ticks",
                    profit_test=False, native_pine_parity="NOT_RUN")
    (out/"manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
    result = run(bars)
    if not result["formations"] or not result["visits"] or not result["trace"]:
        raise AssertionError("Empty market audit: cannot claim a passing check")
    checks = []
    for stop in ["2025-07-01T00:00:00Z", "2026-03-01T00:00:00Z", "2026-09-01T00:00:00Z"]:
        cut = int(pd.Timestamp(stop).timestamp())
        short = run(bars, stop, collect=False)
        expected = [event for event in result["trace"] if event[0] < cut]
        actual = [event for event in short["trace"] if event[0] < cut]
        passed = expected == actual
        checks.append(dict(cut=stop, passed=passed, full_events=len(expected), prefix_events=len(actual)))
        print("PREFIX", stop, "PASS" if passed else "FAIL", len(expected), flush=True)
    if not all(check["passed"] for check in checks):
        (out/"prefix_checks.json").write_text(json.dumps(checks, indent=2), encoding="utf8")
        raise AssertionError("Prefix mismatch: no result may be called causal")
    visits, tables = summary(result["visits"])
    visits.to_csv(out/"visits.csv", index=False)
    pd.DataFrame(result["formations"]).to_csv(out/"formations.csv", index=False)
    for name, table in tables.items():
        table.to_csv(out/(name+".csv"), index=False)
    (out/"prefix_checks.json").write_text(json.dumps(checks, indent=2), encoding="utf8")
    # Real-price sequential fixture: enables a separate native Pine comparison.
    # Sparse real-price windows only for formula parity, not a market replay.
    fixture_frame = pd.concat([result["frames"][5][result["frames"][5].index.year == year].iloc[:180]
                               for year in [2025, 2026]])
    fixture_packet = packet(fixture_frame)
    fixture = fixture_frame.reset_index()
    for key in ["atr", "pair", "doji", "gap", "gap_lo", "gap_hi", "side", "leg_lo", "leg_hi", "ph", "pl"]:
        fixture[key] = fixture_packet[key]
    fixture.to_csv(out/"pine_fixture.csv", index=False)
    (out/"fixture_scope.txt").write_text(
        "180 actual M5 OHLC bars from 2025 + 180 from 2026. Sparse sequential inputs. "
        "ATR/pivots recomputed on this test input, not full-year trading state. "
        "Native comparison checks formulas only, not the full zone ledger or live events.", encoding="utf8")
    coverage = dict(m1_rows=len(bars), gaps_over_5min=int((bars.index.to_series().diff().dt.total_seconds()>300).sum()),
                    years={str(year): dict(m1_rows=int(sum(bars.index.year == year)),
                            first=str(bars[bars.index.year == year].index.min()),
                            last=str(bars[bars.index.year == year].index.max())) for year in [2025, 2026]},
                    known_at_violations=int(sum(v["known"]>v["touch_bar"] for v in result["visits"])),
                    source_rows={str(tf):len(frame) for tf, frame in result["frames"].items()})
    (out/"coverage.json").write_text(json.dumps(coverage, indent=2), encoding="utf8")
    print(tables["by_year_visit"].to_string(index=False), flush=True)
    print("CAUTION: closed-candle description; Python/Pine parity pending; no live-entry or profit proof", flush=True)


if __name__ == "__main__":
    main()
