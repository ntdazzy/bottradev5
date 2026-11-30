"""Health of the CENT10 demo (WAVE3-SETUP1-DEMO-5-CENT10). Read-only; exit 0 only when status is OK.

Copy of check-wave3-demo-health.py (H50, unchanged) using wave3_demo_monitor_cent10.
Default --root is the CENT10 data folder in MT5 Common\\Files.
"""
import argparse
import json
import os
from pathlib import Path
from wave3_demo_monitor_cent10 import load, health

DEFAULT_ROOT = Path(os.environ.get("APPDATA", "")) / "MetaQuotes/Terminal/Common/Files/Wave3/demo/WAVE3-SETUP1-DEMO-5-CENT10"

p = argparse.ArgumentParser()
p.add_argument("--root", type=Path, default=DEFAULT_ROOT)
p.add_argument("--allow-test", action="store_true")
p.add_argument("--json-out", type=Path)
a = p.parse_args()
try:
    result = health(load(a.root, a.allow_test))
except (OSError, ValueError, KeyError) as e:
    result = dict(status="ERROR", issues=[str(e)])
if a.json_out:
    a.json_out.parent.mkdir(parents=True, exist_ok=True)
    a.json_out.write_text(json.dumps(result, indent=2), encoding="utf8")
print(json.dumps(result, indent=2))
raise SystemExit(0 if result["status"] == "OK" else 2)
