"""Authorized September-only raw archive validation; never opens July or orders."""
import csv
import hashlib
import io
import json
import math
import zipfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "docs/research/141-september-validation-lock.json"
WORK = ROOT / "local/author-portfolio-20261011/september141"
DTYPE = np.dtype([("ms", "<i8"), ("bid", "<f8"), ("ask", "<f8")])
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def sha(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, value):
    with Path(path).open("x", encoding="utf-8") as handle:
        json.dump(value, handle, allow_nan=False, separators=(",", ":"))


def parse_quote(row, symbol, previous):
    assert len(row) == 5 and row[0] == "exness" and row[1] == symbol, "Wrong archive row identity"
    at = datetime.fromisoformat(row[2].replace("Z", "+00:00"))
    assert at.utcoffset() == timedelta(0) and at.microsecond % 1000 == 0
    assert at.year == 2026 and at.month == 9, "Outside authorized September"
    delta = at - EPOCH
    ms = delta.days * 86400000 + delta.seconds * 1000 + delta.microseconds // 1000
    assert ms >= previous, "Source quotes moved backwards"
    bid, ask = Decimal(row[3]), Decimal(row[4])
    assert bid.is_finite() and ask.is_finite() and bid > 0 and ask >= bid, "Invalid Bid/Ask"
    b, a = float(bid), float(ask)
    assert math.isfinite(b) and math.isfinite(a)
    assert Decimal(str(b)) == bid and Decimal(str(a)) == ask, "Price precision cannot roundtrip"
    return ms, b, a


def candles(quotes, minutes):
    bucket = quotes["ms"] // (minutes * 60000) * (minutes * 60000)
    first = np.r_[0, np.flatnonzero(bucket[1:] != bucket[:-1]) + 1]
    last = np.r_[first[1:] - 1, len(quotes) - 1]
    high = np.maximum.reduceat(quotes["bid"], first)
    low = np.minimum.reduceat(quotes["bid"], first)
    bars = [{"openTime": int(bucket[i]), "closeTime": int(bucket[i] + minutes * 60000),
             "open": float(quotes["bid"][i]), "high": float(h), "low": float(l),
             "close": float(quotes["bid"][j]), "volume": int(j-i+1)}
            for i, j, h, l in zip(first, last, high, low)]
    for bar, i, j in zip(bars, first, last):
        segment = quotes["bid"][i:j+1]
        assert bar["high"] == float(segment.max()) and bar["low"] == float(segment.min())
        assert bar["open"] == float(segment[0]) and bar["close"] == float(segment[-1])
        assert bar["volume"] == len(segment)
        assert bar["openTime"] <= int(quotes["ms"][i]) <= int(quotes["ms"][j]) < bar["closeTime"]
    assert sum(b["volume"] for b in bars) == len(quotes)
    return bars


def main():
    assert sha(LOCK) == LOCK.with_suffix(".sha256").read_text().strip()
    lock = read(LOCK)
    old_path = ROOT / lock["original_money_definitions"]["path"]
    assert sha(old_path) == lock["original_money_definitions"]["sha256"]
    settings = read(old_path)
    out = WORK / "data"
    out.mkdir(exist_ok=False)
    write(out / "before-data.json", {"lock_sha256": sha(LOCK), "script_sha256": sha(__file__)})
    datasets = []
    for symbol in lock["symbols"]:
        archive = WORK / "raw" / symbol / f"Exness_{symbol}_2026_09.zip"
        archive_hash = sha(archive)
        name = f"Exness_{symbol}_2026_09.csv"
        parts, block, daily = [], [], {}
        previous, equal_ms = -1, 0
        with zipfile.ZipFile(archive) as zipped:
            assert zipped.namelist() == [name]
            info = zipped.getinfo(name)
            with zipped.open(name) as binary:
                reader = csv.reader(io.TextIOWrapper(binary, encoding="utf-8-sig", newline=""))
                assert next(reader) == ["Exness", "Symbol", "Timestamp", "Bid", "Ask"]
                for row in reader:
                    record = parse_quote(row, symbol, previous)
                    equal_ms += record[0] == previous
                    previous = record[0]
                    day = row[2][:10]
                    daily[day] = daily.get(day, 0) + 1
                    block.append(record)
                    if len(block) == 100000:
                        parts.append(np.array(block, dtype=DTYPE)); block = []
                if block:
                    parts.append(np.array(block, dtype=DTYPE))
        assert parts and sha(archive) == archive_hash
        quotes = np.concatenate(parts)
        del parts, block
        assert np.all(quotes["ms"][1:] >= quotes["ms"][:-1]) and len(quotes) == sum(daily.values())
        quote_path = out / f"{symbol}_quotes.npy"
        np.save(quote_path, quotes, allow_pickle=False)
        reread = np.load(quote_path, mmap_mode="r", allow_pickle=False)
        assert np.array_equal(reread, quotes)
        quote_hash = sha(quote_path)
        for minutes in (1, 5, 15, 60):
            bars = candles(quotes, minutes)
            path = out / f"{symbol}_m{minutes}.json"
            write(path, bars)
            datasets.append({"symbol": symbol, "minutes": minutes, "path": str(path), "sha256": sha(path),
                             "bars": len(bars), "quote_path": str(quote_path), "quotes_sha256": quote_hash,
                             "quotes": len(quotes), "source_archive": str(archive), "source_sha256": archive_hash,
                             "csv_crc32": f"{info.CRC:08x}", "csv_bytes": info.file_size,
                             "source_rows_skipped": 0, "duplicate_ms_preserved": equal_ms, "daily_quotes": daily,
                             "spec": settings["instrument_model"][symbol]})
            print(json.dumps({"symbol": symbol, "minutes": minutes, "bars": len(bars), "quotes": len(quotes),
                              "wrong_month_or_skipped_rows": 0}), flush=True)
        del quotes, reread
    write(out / "receipt.json", {"status": "SEPTEMBER_RAW_QUOTES_AND_CANDLES_CHECKED", "datasets": datasets,
          "lock_sha256": sha(LOCK), "script_sha256": sha(__file__), "money_opened": False})


if __name__ == "__main__":
    main()
