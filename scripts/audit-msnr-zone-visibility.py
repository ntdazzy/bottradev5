"""Bounded, closed-candle visibility audit. No orders, no profit/strength claims.

Reference pool: never-retested, never-broken Classic A/V levels only.
Native Pine checks use the exact display selector, not a complete Pine replay.
"""
import argparse
import hashlib
import importlib.util
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/pine/BotVang_MSNR_Zones.pine"
LOCKED_OLD = "638441E83CE6A48D4A0E78A970999B2BCFF6E75FD149163943A393E011605A63"
LOCKED = "539B03FFBFAA5EC6BD30AA0795DDC4DFC8439961C1AE662608E445DC636C77AE"
CUTS = ["2025-03-03 12:35", "2025-09-01 12:35",
        "2026-03-02 12:35", "2026-09-01 12:35"]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest().upper()


def helpers():
    # Reuse validated data loading/aggregation/ATR only, NEVER the old zone ledger.
    spec = importlib.util.spec_from_file_location("msnr_data", ROOT / "scripts/audit-msnr-history.py")
    module = importlib.util.module_from_spec(spec)
    import sys
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def levels(chart, frame, atr, tf, cut, chart_start):
    records = []
    identities = set()
    values = frame[["open", "high", "low", "close"]].to_numpy(float)
    known = frame.index + pd.Timedelta(minutes=tf)
    boundary = np.flatnonzero(known <= chart_start)
    boundary = int(boundary[-1]) if len(boundary) else -1
    for i in range(max(1, len(frame) - 301), len(frame)):
        o0, _, _, c0 = values[i - 1]
        o1, _, _, c1 = values[i]
        side = 1 if c0 < o0 and c1 > o1 else -1 if c0 > o0 and c1 < o1 else 0
        if not side or not np.isfinite(atr[i]):
            continue
        band = max(.001, float(atr[i]) * .05)
        lo, hi = float(c0 - band), float(c0 + band)
        identity = (side, format(lo, '.3f'), format(hi, '.3f'))
        if identity in identities:
            continue
        # Original role only; deliberately exclude any level broken since creation.
        closes = values[i + 1:, 3]
        if np.any(closes < lo if side == 1 else closes > hi):
            continue
        observed = chart[chart.index >= known[i]]
        if observed.empty:
            continue
        # Stronger than <=3: no candle overlap at all, so the visit count is exactly 0.
        if np.any((observed.low <= hi) & (observed.high >= lo)):
            continue
        price = float(chart.close.iloc[-1])
        if (side == 1 and price < lo) or (side == -1 and price > hi):
            continue
        identities.add(identity)
        records.append(dict(tf=str(tf), kind="A/V", side=side, lo=lo, hi=hi,
                            atr=float(atr[i]), level=float(c0), age=len(frame) - 1 - i,
                            known=int(known[i].timestamp() * 1000),
                            origin=int(frame.index[i].timestamp() * 1000),
                            anchor=int(frame.index[i - 1].timestamp() * 1000),
                            known_text=str(known[i]), loaded=bool(known[i] >= chart_start or i == boundary),
                            distance=max(lo - price, price - hi, 0), visits=0))
    return sorted(records, key=lambda r: r["distance"])


def draw_case(chart, h4, case, output):
    image = Image.new("RGB", (1180, 720), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 20)
    small = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 16)
    draw.text((35, 16), f"Vàng - chỉ dùng giá trước {case['cut']} (giờ ghi trong CSV)", fill="#202735", font=font)
    draw.text((35, 45), "Mức tham chiếu Classic A/V; không phải ảnh đầu ra toàn bộ chỉ báo hoặc điểm vào lệnh.", fill="#505967", font=small)
    old = [r for r in case["reference"] if r["tf"] == "240" and not r["loaded"]]
    old = old[0] if old else None
    if old:
        begin = pd.Timestamp(old["anchor"], unit="ms", tz="UTC")
        h4 = h4[h4.index >= begin].tail(302)
    else:
        h4 = h4.tail(90)
    for rows, top, bottom, title in [(h4, 105, 365, "Khung 4 giờ"), (chart.tail(80), 445, 665, "Khung 5 phút")]:
        left, right = 60, 1070
        low, high = float(rows.low.min()), float(rows.high.max())
        if old and top == 105:
            low, high = min(low, old["lo"]), max(high, old["hi"])
        padding = max((high - low) * .08, .1)
        low, high = low - padding, high + padding
        y = lambda p: bottom - (float(p) - low) / (high - low) * (bottom - top)
        draw.text((left, top - 27), title, fill="#202735", font=font)
        for ratio in np.linspace(0, 1, 5):
            yy = top + ratio * (bottom - top)
            draw.line((left, yy, right, yy), fill="#e5e8ee")
            draw.text((right + 8, yy - 8), f"{high-ratio*(high-low):.2f}", fill="#596273", font=small)
        width = (right - left) / len(rows)
        for j, row in enumerate(rows.itertuples()):
            x = left + (j + .5) * width
            color = "#178b78" if row.close >= row.open else "#cd5a57"
            draw.line((x, y(row.high), x, y(row.low)), fill=color)
            draw.rectangle((x - max(1, width * .3), min(y(row.open), y(row.close)),
                            x + max(1, width * .3), max(y(row.open), y(row.close)) + 1), fill=color)
        for j in [0, len(rows) // 2, len(rows) - 1]:
            draw.text((left + j * width, bottom + 7), rows.index[j].strftime("%d/%m %H:%M"), fill="#596273", font=small)
        if old and top == 105:
            yy = y(old["level"])
            known_index = int(rows.index.searchsorted(pd.Timestamp(old["known"], unit="ms", tz="UTC")))
            draw.line((left + known_index * width, yy, right, yy), fill="#245dc4", width=2)
            x = left + max(0, int(rows.index.searchsorted(pd.Timestamp(case["chart_start"])))) * width
            draw.line((x, top, x, bottom), fill="#d48018", width=2)
            draw.text((left + 5, max(top + 5, min(bottom - 22, yy - 24))),
                      f"Mức cũ {old['level']:.3f}; chưa chạm, chưa bị phá", fill="#245dc4", font=small)
    note = f"1500 nến M5 bắt đầu: {case['chart_start'][:16]} | Mức cũ H4 không nằm trong sự kiện nạp: {case['old_h4_count']}"
    draw.text((35, 402), note, fill="#8d5405", font=small)
    draw.text((35, 695), "Cam: đầu cửa sổ nạp M5. Xanh: từ lúc biết mức. Không đánh giá sức mạnh hoặc lợi nhuận.", fill="#505967", font=small)
    image.save(output)


def native_cases(code, cases, restore=False):
    types = code[code.index("type Zone"):code.index("varip array<Zone> zones")]
    methods = code[code.index("method observeClosed"):code.index("f_packet() =>")]
    view = code[code.index("f_viewSelection("):code.index("var array<box> boxes")]
    flow = code[code.index("f_add(string kind"):code.index("// Counters use CLOSED chart bars")]
    flow = flow.replace("close[1]", "fixturePriorClose")
    flow = re.sub(r"\btime\b", "fixtureClock", flow)
    seed = ""
    if restore:
        seed = code[code.index('f_classicSeed() =>'):code.index('f_add(string kind')]
        seed = seed.replace('    float sourceAtr = ta.atr(14)\n', '')
        names = dict(close='seedClose', open='seedOpen', sourceAtr='seedAtr', time_close='seedEnd', time='seedTime')
        seed = re.sub(r'\b(close|open|sourceAtr|time_close|time)\[(i(?: \+ 1)?)\]',
                      lambda m: f'array.get({names[m[1]]},array.size(seedClose)-1-({m[2]}))', seed)
    lines = ['//@version=6', 'indicator("BotVang - real zone visibility cases",overlay=true,calc_bars_count=20)', types, methods, view,
             'varip array<Zone> zones=array.new<Zone>()', 'varip array<int> seen=array.new<int>(3,0)',
             'varip array<float> fibValues=array.new<float>(3,na)',
             'varip int fixtureClock=0', 'varip float fixturePriorClose=na',
             'int keepPerFamily=8', 'int lifeBars=300', 'float leaveAtr=0.5', 'float bandAtr=0.05',
             'bool useGap=false', 'bool useDoji=false', 'bool useFvg=false', 'bool useOte=false',
             'float oteFrom=0.62', 'float oteTo=0.79', flow,
             'var seedClose=array.new<float>()', 'var seedOpen=array.new<float>()', 'var seedAtr=array.new<float>()',
             'var seedTime=array.new<int>()', 'var seedEnd=array.new<int>()', seed,
             'var int fixtureStage=0', 'if barstate.isnew', '    fixtureStage += 1',
             'var table report=table.new(position.middle_center,8,6)', 'if barstate.isfirst',
             '    table.merge_cells(report,0,5,7,5)',
             '    for [col, heading] in array.from("Cut", "H1 refs", "H1 loadable", "H1 selected", "H4 refs", "H4 loadable", "H4 selected", "Old H4 absent")',
             '        table.cell(report,col,0,heading,text_color=color.black,bgcolor=color.white)']
    for row, case in enumerate(cases, 1):
        # Actual source candles available during the M5 load window, ordered by reception.
        for field in ([] if restore else ["tf", "known", "origin", "price", "atr", "pair", "level", "clock", "prior"]):
            values = [event[field] for event in case["events"]]
            literals = ','.join(format(value, '.17g') for value in values)
            # Numeric literals expand Pine's compiled main body. Small CSV strings do not.
            lines += [f'var a{field}{row}=str.split("{literals}",",")']
        if not restore:
            lines += ['if fixtureStage==1', '    array.clear(zones)', '    array.fill(seen,0)',
                  f'    for event=0 to array.size(atf{row})-1',
                  f'        int tf=int(str.tonumber(array.get(atf{row},event)))',
                  f'        fixtureClock := int(str.tonumber(array.get(aclock{row},event)))',
                  f'        fixturePriorClose := str.tonumber(array.get(aprior{row},event))',
                  f'        f_ingest(tf==60 ? 1 : 2,str.tostring(tf),int(str.tonumber(array.get(aknown{row},event))),int(str.tonumber(array.get(aorigin{row},event))),str.tonumber(array.get(aprice{row},event)),str.tonumber(array.get(aatr{row},event)),int(str.tonumber(array.get(apair{row},event))),str.tonumber(array.get(alevel{row},event)),0,0,0,na,na,0,na,na)']
        if restore:
            cut_time = int(pd.Timestamp(case['cut'],tz='UTC').timestamp()*1000)
            # Previously verified loaded reference subset is explicit input, not a replay claim.
            lines += ['if fixtureStage==1', f'    fixtureClock := {cut_time}',
                      f'    fixturePriorClose := {case["price"]:.17g}']
            for field in ['tf','side','lo','hi','atr','origin']:
                values = ','.join(str(r[field]) if field == 'tf' else format(r[field],'.17g')
                                  for r in case['reference'] if r['loaded'])
                lines += [f'    base{field}=str.split("{values}",",")']
            lines += ['    for i=0 to array.size(basetf)-1',
                      '        f_add("A/V",array.get(basetf,i),int(str.tonumber(array.get(baseside,i))),str.tonumber(array.get(baselo,i)),str.tonumber(array.get(basehi,i)),str.tonumber(array.get(baseatr,i)),int(str.tonumber(array.get(baseorigin,i))))']
            for stage, tf in enumerate(['60','240'],2):
                lines += [f'if fixtureStage=={stage}', f'    fixtureClock := {cut_time}', f'    fixturePriorClose := {case["price"]:.17g}']
                data = case['seed_inputs'][tf]
                for field, name, cast in [('close','seedClose',''),('open','seedOpen',''),('atr','seedAtr',''),
                                          ('time','seedTime','int'),('end','seedEnd','int')]:
                    # Add a poisoned current source bar. Exact source loop must ignore offset 0.
                    values = [r[field] for r in data] + [9999999999999 if cast else 99999.0]
                    text_values = ','.join(format(v,'.17g') for v in values)
                    lines += [f'    array.clear({name})', f'    input{field}{tf}=str.split("{text_values}",",")',
                              f'    for value in input{field}{tf}']
                    expr = f'{cast}(str.tonumber(value))' if cast else 'str.tonumber(value)'
                    lines += [f'        array.push({name},{expr})']
                lines += [f'    f_restoreClassic("{tf}",f_classicSeed(),{int(pd.Timestamp(case["chart_start"]).timestamp()*1000)})']
        lines += [f'if fixtureStage=={4 if restore else 2}',
                  f'    int imported1{row}=0', f'    int imported4{row}=0',
                  '    array<Zone> pool'+str(row)+'=array.new<Zone>()', f'    int unknown{row}=0']
        # One matching loop rather than a separately cloned Pine scope per reference.
        for field in ["tf", "side", "lo", "hi"]:
            values = ','.join(str(r[field]) if field == "tf" else format(r[field], '.17g') for r in case["reference"])
            lines += [f'    refs{field}{row}=str.split("{values}",",")']
        lines += [f'    for ref=0 to array.size(refstf{row})-1', '        for z in zones',
                  f'            if z.status==0 and z.kind=="A/V" and z.tf==array.get(refstf{row},ref) and z.side==int(str.tonumber(array.get(refsside{row},ref))) and str.tostring(z.lo,format.mintick)==str.tostring(str.tonumber(array.get(refslo{row},ref)),format.mintick) and str.tostring(z.hi,format.mintick)==str.tostring(str.tonumber(array.get(refshi{row},ref)),format.mintick)',
                  f'                array.push(pool{row},z)', f'                imported1{row} += z.tf=="60" ? 1 : 0',
                  f'                imported4{row} += z.tf=="240" ? 1 : 0']
        if restore:
            lines += [f'                unknown{row} += z.countKnown ? 0 : 1',
                      '                if not z.countKnown and z.probeAllowed()',
                      '                    runtime.error("Unknown history allowed probe")']
        lines += [f'    array<int> selected{row}=f_viewSelection(pool{row},{case["price"]:.17g},"5","60","240",2)',
                  f'    int shown1{row}=0', f'    int shown4{row}=0', f'    for index in selected{row}',
                  f'        Zone z=array.get(pool{row},index)', f'        shown1{row} += z.tf=="60" ? 1 : 0',
                  f'        shown4{row} += z.tf=="240" ? 1 : 0']
        counts = case["counts"]
        expected_index = 0 if restore else 1
        lines += [f'    if imported1{row}!={counts["60"][expected_index]} or imported4{row}!={counts["240"][expected_index]}',
                  '        runtime.error("Reference vs native loading mismatch; do not use numbers")']
        if restore:
            expected_unknown = sum(not r['loaded'] for r in case['reference'])
            lines += [f'    if unknown{row} < {expected_unknown}', '        runtime.error("Recovered old reference labeled as fresh")']
        for col, value in enumerate([case["cut"][:10], str(counts["60"][0]), str(counts["60"][1]), None,
                                     str(counts["240"][0]), str(counts["240"][1]), None, str(0 if restore else case["old_h4_count"]) ]):
            expr = (f'str.tostring(imported1{row})' if col == 2 else f'str.tostring(shown1{row})' if col == 3
                    else f'str.tostring(imported4{row})' if col == 5 else f'str.tostring(shown4{row})' if col == 6 else json.dumps(value))
            lines += [f'    table.cell(report,{col},{row},{expr},text_color=color.black,bgcolor=color.white)']
        lines += [f'    if shown1{row} > 1 or shown4{row} > 1', '        runtime.error("Unexpected selector behavior")']
    footer = ('Exact seed/import; real prices + supplied initial subset. NOT full history / profit proof.' if restore
              else 'Exact A/V loader + selector; real inputs. NOT complete history / importance / profit proof.')
    lines += ['if barstate.isfirst', f'    table.cell(report,0,5,"{footer}",text_color=color.black,bgcolor=color.white)',
              'plot(0,display=display.none)']
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--pine-source", default=str(SOURCE))
    args = parser.parse_args()
    out = Path(args.out).resolve()
    if ROOT / "local" not in out.parents or out.exists():
        raise ValueError("Use a new, nonexisting directory under repo/local")
    pine_source = Path(args.pine_source)
    source_hash = sha(pine_source)
    restore = source_hash == LOCKED
    if source_hash not in [LOCKED, LOCKED_OLD]:
        raise ValueError("Indicator changed; review and lock this audit again")
    out.mkdir()
    # Persist scope BEFORE reading outcomes. Same four predeclared cuts, no fishing.
    (out / "scope.json").write_text(json.dumps(dict(cuts=CUTS, source_sha256=source_hash,restore=restore,
        pool="unbroken, NEVER-overlapped Classic A/V only; not all important zones",
        price="closed M1 Bid; clock interpreted consistently, broker UTC offset not verified",
        min_tick=.001, band_atr=.05, max_source_age=300, chart_history=1500,
        native_scope=("isolated exact seed/import on real 302-candle inputs; previously verified loaded reference subset supplied; no full window loader replay" if restore
                      else "exact Classic-only loader + selector; source reception clock/prior close supplied; no M5 counters replay")), indent=2), encoding="utf8")
    lib = helpers()
    folder = Path("C:/Users/NTD/AppData/Roaming/MetaQuotes/Terminal/Common/Files/BotVang")
    bars, sources = lib.load([folder / "bars_XAUUSDm_M1_20230102.csv", folder / "bars_XAUUSDm_M1_20260105.csv"])
    cases = []
    for value in CUTS:
        cut = pd.Timestamp(value, tz="UTC")
        prefix = bars[bars.index < cut]
        chart = lib.aggregate(prefix, 5)
        chart = chart[chart.index + pd.Timedelta(minutes=5) <= cut]
        start = chart.index[-1500]
        case = dict(cut=value, chart_start=str(start), price=float(chart.close.iloc[-1]), reference=[], events=[],seed_inputs={})
        h4 = None
        for tf in [60, 240]:
            frame = lib.aggregate(prefix, tf)
            frame = frame[frame.index + pd.Timedelta(minutes=tf) <= cut]
            atr = lib.packet(frame)["atr"]
            if restore:
                case['seed_inputs'][str(tf)] = [dict(time=int(frame.index[i].timestamp()*1000),
                    end=int((frame.index[i]+pd.Timedelta(minutes=tf)).timestamp()*1000),
                    open=float(frame.open.iloc[i]),close=float(frame.close.iloc[i]),atr=float(atr[i]))
                    for i in range(len(frame)-302,len(frame))]
            case["reference"] += levels(chart, frame, atr, tf, cut, start)
            known = frame.index + pd.Timedelta(minutes=tf)
            initial = np.flatnonzero(known <= start)
            first = int(initial[-1]) if len(initial) else 1
            for i in range(max(1, first), len(frame)):
                reception = start if i == first else known[i]
                pos = int(chart.index.searchsorted(reception))
                if pos == len(chart) or not np.isfinite(atr[i]):
                    continue
                reception = chart.index[pos]
                previous, current = frame.iloc[i-1], frame.iloc[i]
                pair = (1 if previous.close < previous.open and current.close > current.open
                        else -1 if previous.close > previous.open and current.close < current.open else 0)
                case["events"].append(dict(tf=tf, known=int(known[i].timestamp()*1000),
                    origin=int(frame.index[i].timestamp()*1000), price=float(current.close), atr=float(atr[i]),
                    pair=pair, level=float(previous.close), clock=int(reception.timestamp()*1000),
                    prior=float(chart.close.iloc[pos-1])))
            if tf == 240:
                h4 = frame
        case["counts"] = {str(tf): [sum(r["tf"] == str(tf) for r in case["reference"]),
                                    sum(r["tf"] == str(tf) and r["loaded"] for r in case["reference"])] for tf in [60, 240]}
        case["old_h4_count"] = sum(r["tf"] == "240" and not r["loaded"] for r in case["reference"])
        case["events"].sort(key=lambda event: (event["clock"], event["tf"]))
        draw_case(chart, h4, case, out / (value[:10] + ".png"))
        cases.append(case)
        print(value, case["counts"], "OLD_H4_NOT_LOADED", case["old_h4_count"], flush=True)
    (out / "cases.json").write_text(json.dumps(dict(sources=sources, cases=cases), indent=2), encoding="utf8")
    code = pine_source.read_text(encoding="utf8")
    # Independent small programs avoid cloning four loader/selector call scopes.
    for case in cases:
        name = "BotVang_MSNR_Visibility_" + case["cut"][:10].replace("-", "") + ".pine"
        (out / name).write_text(native_cases(code, [case],restore), encoding="utf8")
    print("NATIVE_NOT_RUN: compile each of the four date-specific Pine files; read actual counts")


if __name__ == "__main__":
    main()
