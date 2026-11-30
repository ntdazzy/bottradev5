"""Describe actual demo quote paths; do not invent a trading filter from losses."""
import argparse
import base64
import csv
import io
import json
import math
import runpy
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT/"local/author-portfolio-20261011"
H = runpy.run_path(str(ROOT/"scripts/check-author-demo-source.py"), run_name="path_evidence")
A = runpy.run_path(str(ROOT/"scripts/audit-author-demo-losses.py"), run_name="unchanged_execution_audit")
read, write, sha, csv_rows = H["read"], H["write"], H["sha"], H["rows"]
VN = timezone(timedelta(hours=7))
LOCK = ROOT/"docs/research/145-live-price-path-lock.json"


def stamp(ms):
    return datetime.fromtimestamp(ms/1000, VN).isoformat(timespec="milliseconds")


def context(bars, entry_ms, minutes):
    rows = [b for b in bars if entry_ms-minutes*60000 < int(b["known_ms"]) <= entry_ms]
    if len(rows) != minutes:
        return {"available": False, "closed_bars": len(rows)}
    opened, closed = float(rows[0]["open"]), float(rows[-1]["close"])
    high, low = max(float(b["high"]) for b in rows), min(float(b["low"]) for b in rows)
    return {"available": True, "first_known_ms": int(rows[0]["known_ms"]), "last_known_ms": int(rows[-1]["known_ms"]),
            "change": closed-opened, "high": high, "low": low, "range": high-low,
            "last_close": closed, "entry_location_percent": 100*(closed-low)/(high-low) if high > low else None,
            "mean_candle_range": sum(float(b["high"])-float(b["low"]) for b in rows)/minutes}


def path_metrics(values, trade, contract):
    begin, stop = int(trade["opened_ms"]), int(trade["closed_ms"])
    first = int(np.searchsorted(values["ms"], begin, side="left"))
    end = int(np.searchsorted(values["ms"], stop, side="right"))
    if first >= end:
        return {"available": False, "quotes": 0}
    side, fill, volume = int(trade["side"]), float(trade["entry"]), float(trade["volume"])
    source = values[first:end]
    price = source["bid"] if side == 1 else source["ask"]
    move = side*(price-fill)
    best, worst = int(np.argmax(move)), int(np.argmin(move))
    risk = None if trade["stop"] is None else side*(fill-float(trade["stop"]))
    risk = risk if risk is not None and risk > 0 else None
    factor = volume*contract
    times = source["ms"]
    changes = side*np.diff(price)
    spread = source["ask"]-source["bid"]
    result = {"available": True, "quotes": len(source), "holding_minutes": (stop-begin)/60000,
              "first_quote_ms": int(times[0]), "last_quote_ms": int(times[-1]),
              "max_favorable_price": max(0., float(move[best])), "max_adverse_price": max(0., -float(move[worst])),
              "best_price": float(price[best]), "worst_price": float(price[worst]),
              "best_time_vn": stamp(int(times[best])), "worst_time_vn": stamp(int(times[worst])),
              "max_favorable_usd": max(0., float(move[best]))*factor,
              "max_adverse_usd": max(0., -float(move[worst]))*factor,
              "largest_received_gap_ms": int(np.max(np.diff(times))) if len(times) > 1 else 0,
              "largest_one_quote_adverse_price": max(0., -float(np.min(changes))) if len(changes) else 0.,
              "spread_at_first_quote": float(spread[0]), "largest_spread": float(np.max(spread)),
              "risk_price": risk, "risk_usd": None if risk is None else risk*factor,
              "path_efficiency": abs(float(price[-1]-price[0]))/float(np.sum(np.abs(changes))) if np.any(changes) else None,
              "near_entry_quote_share_percent": None, "entry_side_alternations": None,
              "max_favorable_r": None, "max_adverse_r": None, "first_half_r_vn": None, "first_one_r_vn": None}
    if risk:
        result.update(max_favorable_r=max(0., float(move[best]))/risk, max_adverse_r=max(0., -float(move[worst]))/risk,
                      near_entry_quote_share_percent=100*float(np.mean(np.abs(move) <= .25*risk)))
        states = np.sign(move[np.abs(move) >= .1*risk])
        result["entry_side_alternations"] = int(np.count_nonzero(states[1:] != states[:-1]))
        for value, label in ((.5, "first_half_r_vn"), (1., "first_one_r_vn")):
            reached = np.flatnonzero(move >= value*risk)
            if len(reached):
                result[label] = stamp(int(times[int(reached[0])]))
    for minutes in (1,5,15):
        keep = times < min(stop+1, begin+minutes*60000)
        moves = move[keep]
        result[f"first_{minutes}m"] = {"quotes": int(np.sum(keep)),
              "best_r": None if not len(moves) or risk is None else max(0., float(moves.max()))/risk,
              "worst_r": None if not len(moves) or risk is None else max(0., -float(moves.min()))/risk}
    for minutes in (5,15):
        boundary = stop+minutes*60000
        if values["ms"][-1] < boundary:
            result[f"post_exit_{minutes}m_hindsight"] = None
            continue
        at = int(np.searchsorted(values["ms"], boundary, side="right"))-1
        post_price = float(values["bid" if side == 1 else "ask"][at])
        result[f"post_exit_{minutes}m_hindsight"] = {"quote_ms": int(values["ms"][at]), "price": post_price,
                    "signed_distance_from_entry": side*(post_price-fill)}
    return result


def chart(values, t, destination):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.dates import DateFormatter
    begin, end = int(t["opened_ms"]), int(t["closed_ms"])
    a = int(np.searchsorted(values["ms"], begin-3600000))
    b = int(np.searchsorted(values["ms"], end+900000, side="right"))
    indexes = np.unique(np.r_[np.linspace(a,b-1,min(5000,b-a),dtype=int),
                               np.searchsorted(values["ms"], [begin,end])])
    indexes = indexes[(indexes>=0)&(indexes<len(values))]
    dates = [datetime.fromtimestamp(int(ms)/1000,VN) for ms in values["ms"][indexes]]
    price = values["bid" if t["side"] == 1 else "ask"][indexes].copy()
    price[np.r_[False,np.diff(values["ms"][indexes])>60000]] = np.nan
    entry, exited = datetime.fromtimestamp(begin/1000,VN), datetime.fromtimestamp(end/1000,VN)
    fig, ax = plt.subplots(figsize=(12,5.7), layout="constrained")
    ax.plot(dates,price,color="#176b91",linewidth=1,label="Giá bán ra" if t["side"] == 1 else "Giá mua lại")
    for value, color, label in ((t["entry"],"#2563ad","Vào"),(t["stop"],"#ba423e","Dừng"),(t["target"],"#16866b","Chốt")):
        if value is not None:
            ax.axhline(float(value),color=color,linestyle="--",linewidth=.9,label=f"{label}: {float(value):,.2f}")
    ax.axvline(entry,color="#2563ad",linewidth=1)
    if not t.get("still_open",False):
        ax.axvline(exited,color="#ba423e",linewidth=1)
        ax.axvspan(exited,dates[-1],color="#dde1e4",alpha=.6,label="Sau khi thoát (nhìn lại)")
        ax.scatter([entry,exited],[float(t["entry"]),float(t["exit"])],color=["#2563ad","#ba423e"],s=34,zorder=5)
    else:
        ax.scatter([entry],[float(t["entry"])],color="#2563ad",s=34,zorder=5)
    names={4:"Phá vùng, kiểm tra lại",5:"Đảo chiều 1-2-3",7:"Co hẹp rồi bật lại",10:"Ba nến đảo chiều",11:"Tiếp diễn kênh giá",12:"Vượt nến phản ứng"}
    source=next(d["source"] for d in read(WORK/"code-isolation.json")["catalogue"] if d["id"]==t["provider"])
    status="CÒN MỞ theo lần đọc" if t.get("still_open",False) else "Đã đóng"
    ax.set_title(f"BTC {'MUA' if t['side']==1 else 'BÁN'} | {names.get(source,t['method'])} ({t['minutes']} phút)\n{t['entry_time_vn'][:16]} | {status}: {float(t['net']):+.2f} USD",fontsize=12)
    ax.xaxis.set_major_formatter(DateFormatter("%d/%m %H:%M",tz=VN))
    ax.tick_params(axis="x",labelrotation=15)
    ax.set_ylabel("Giá USD"); ax.set_xlabel("Giờ Việt Nam"); ax.grid(alpha=.18); ax.legend(loc="best",fontsize=9,ncol=2)
    fig.savefig(destination,dpi=145)
    plt.close(fig)


def main(price_run, probe_run, run):
    assert sha(LOCK) == LOCK.with_suffix(".sha256").read_text().strip()
    launch = read(WORK/price_run/"launch.json")
    assert launch["mode"] == "PriceAudit" and launch["confirmed_last4"] == 6616
    assert "Enabled=0\r\nAllowLiveTrading=0" in launch["configuration"]
    folder = Path(launch["output"])
    meta = {r["key"]:r["value"] for r in csv_rows(folder/"meta.csv")}
    assert meta["price_path"] == meta["complete"] == "true" and meta["authority"] == "READ_ONLY_NO_ORDERS"
    assert int(meta["from_ms"]) >= 1785542400000 and int(meta["until_ms"])-int(meta["from_ms"]) == 172800000
    probe_launch = read(WORK/probe_run/"launch.json")
    probe_path = Path(probe_launch["output"])
    probe_rows = csv_rows(probe_path)
    probe = {r["key"]:r["value"] for r in probe_rows if r["key"] != "owned_deal_b64"}
    assert probe["account_key"] == meta["account_key"] and probe["account_last4"] == "6616" and probe["hedging"] == "true"
    common = folder.parent.parent
    journal = common/"accounts"/meta["account_key"]/meta["symbol"]/"events.csv"
    output = WORK/run
    output.mkdir(exist_ok=False)
    inputs = [LOCK, WORK/price_run/"launch.json", WORK/probe_run/"launch.json", probe_path, journal,
              folder/"quotes.csv",folder/"deals.csv",folder/"bars.csv",folder/"meta.csv",folder/"positions.csv",
              Path(__file__), ROOT/"scripts/audit-author-demo-losses.py",WORK/"code-isolation.json"]
    hashes = {str(p):sha(p) for p in inputs}
    write(output/"before-analysis.json", {"lock_sha256":sha(LOCK),"inputs_sha256":hashes,"no_strategy_change":True})
    contents = journal.read_bytes()
    with (output/"events-snapshot.csv").open("xb") as handle:
        handle.write(contents)
    events = list(csv.DictReader(io.StringIO(contents.decode("utf-8-sig"))))
    execution_rows = csv_rows(folder/"deals.csv")
    deals = [{**{k:int(r[k]) for k in ("deal","position","time_ms","entry")}, "symbol":r["symbol"],
              **{k:A["decimal"](r[k]) for k in ("volume","price","profit","commission","swap","fee")}} for r in execution_rows]
    # The account probe covers 24h; the bounded execution audit covers the full 48h.
    by_deal = {d["deal"]:d for d in deals}
    for r in probe_rows:
        if r["key"] != "owned_deal_b64":
            continue
        d = json.loads(base64.b64decode(r["value"],validate=True),parse_float=A["Decimal"])
        assert d["deal"] in by_deal
        actual = by_deal[d["deal"]]
        for k in d:
            if k in ("volume","price","profit","commission","swap","fee"):
                assert abs(A["decimal"](actual[k])-A["decimal"](d[k])) < A["EPS"]
            else:
                assert actual[k] == d[k]
    catalogue = {d["id"]:d for d in read(WORK/"code-isolation.json")["catalogue"]}
    audited = A["audit"](events,deals,catalogue,A["decimal"](meta["tick_size"]))
    A["execution_details"](audited,execution_rows,csv_rows(folder/"bars.csv"),meta)
    values = np.loadtxt(folder/"quotes.csv",delimiter=",",skiprows=1,dtype=[("ms","<i8"),("bid","<f8"),("ask","<f8"),("flags","<u4")])
    assert len(values) == int(meta["quote_count"]) and np.all(np.diff(values["ms"])>=0)
    assert np.all(values["bid"]>0) and np.all(values["ask"]>=values["bid"])
    assert np.all(np.isfinite(values["bid"])) and np.all(np.isfinite(values["ask"]))
    assert values["ms"][0] >= int(meta["from_ms"]) and values["ms"][-1] <= int(meta["quotes_until_ms"])
    bars = csv_rows(folder/"bars.csv")
    results = []
    for trade in audited["trades"]:
        t = json.loads(json.dumps(trade,default=str))
        t.update(side=int(t["side"]),opened_ms=int(t["opened_ms"]),closed_ms=int(t["closed_ms"]))
        t["context"] = {str(m): context(bars,t["opened_ms"],m) for m in (5,15,60)}
        t["path"] = path_metrics(values,t,float(meta["contract_size"]))
        active = [o for o in audited["trades"] if int(o["opened_ms"]) <= t["opened_ms"] < int(o["closed_ms"]) and o["token"] != t["token"]]
        t["other_positions_at_entry"] = len(active)
        t["same_side_positions_at_entry"] = sum(int(o["side"]) == t["side"] for o in active)
        t["known_combined_initial_risk_usd"] = sum(abs(float(o["entry"])-float(o["stop"]))*float(o["volume"])*float(meta["contract_size"])
            for o in active+[trade] if o["stop"] is not None)
        results.append(t)
        print({"method": t["method"],"side":t["side"],"volume":t["volume"],"net":t["net"],
               "favorable_r":t["path"].get("max_favorable_r"),"near_entry_percent":t["path"].get("near_entry_quote_share_percent")},flush=True)
    losses = [t for t in results if float(t["net"])<0]
    illustrations = [min(losses,key=lambda t:float(t["net"])),
                     max((t for t in losses if t["path"].get("entry_side_alternations") is not None),key=lambda t:t["path"]["entry_side_alternations"])]
    charts = []
    for i,t in enumerate(illustrations):
        path = output/f"loss_case_{i+1}.png"
        chart(values,t,path)
        charts.append({"token":t["token"],"path":str(path),"sha256":sha(path)})
    open_positions=[]
    for p in csv_rows(folder/"positions.csv"):
        fill=next(e for e in events if e["event"]=="BROKER_FILLED" and e["position_id"]==p["position"])
        definition=catalogue[int(p["provider"])]
        assert fill["provider"]==definition["name"] and abs(float(fill["fill"])-float(p["fill"]))<1e-8
        t={"token":fill["token"],"provider":int(p["provider"]),"method":definition["name"],"minutes":definition["minutes"],
           "side":int(p["side"]),"entry":p["fill"],"stop":float(fill["stop"]) if fill["stop"] else None,
           "target":float(fill["target"]),"volume":p["volume"],"opened_ms":int(p["opened_ms"]),
           "closed_ms":int(meta["quotes_until_ms"]),"entry_time_vn":stamp(int(p["opened_ms"])),
           "net":float(p["profit"])+float(p["swap"]),"still_open":True,
           "pnl_is_broker_floating_before_entry_costs":True,"position":p["position"]}
        t["path"]=path_metrics(values,t,float(meta["contract_size"]))
        t["context"]={str(m):context(bars,t["opened_ms"],m) for m in (5,15,60)}
        path=output/f"open_position_{p['provider']}.png"
        chart(values,t,path)
        t["chart"]={"path":str(path),"sha256":sha(path)}
        open_positions.append(t)
    for path,digest in hashes.items():
        assert sha(path)==digest,path
    write(output/"verification.json", {"status":"ACTUAL_DEMO_PRICE_PATHS_AND_EXECUTION_CHECKED","lock_sha256":sha(LOCK),
          "before_analysis_sha256":sha(output/"before-analysis.json"),"inputs_sha256":hashes,"trades":results,
          "closed_summary":json.loads(json.dumps(audited["total"],default=str)),"execution_checks":json.loads(json.dumps(audited["execution_checks"],default=str)),
          "quotes":len(values),"charts":charts,"open_positions":open_positions,
          "explanations_are_retrospective":True,"trading_rules_changed":False,
          "limits":["Bid/Ask quote observations are not every exchange transaction or liquidity data.",
                    "Within-millisecond order between a broker deal and quote cannot be established.",
                    "Near-entry percentage is a share of received quotes, not a guaranteed share of wall-clock time.",
                    "Post-exit prices are hindsight only; cannot choose original entries or widen stops using them.",
                    "This small, already observed sample cannot prove a new trading filter will improve future results."]})


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--price-run",required=True);parser.add_argument("--probe-run",required=True);parser.add_argument("--run",required=True)
    args=parser.parse_args();main(args.price_run,args.probe_run,args.run)
