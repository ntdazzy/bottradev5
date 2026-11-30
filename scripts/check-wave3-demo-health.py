import argparse
import json
from pathlib import Path
from wave3_demo_monitor import load, health

p=argparse.ArgumentParser()
p.add_argument("--root", type=Path, required=True)
p.add_argument("--allow-test", action="store_true")
p.add_argument("--json-out", type=Path)
a=p.parse_args()
try:
    result=health(load(a.root,a.allow_test))
except (OSError,ValueError,KeyError) as e:
    result=dict(status="ERROR",issues=[str(e)])
if a.json_out:
    a.json_out.parent.mkdir(parents=True,exist_ok=True)
    a.json_out.write_text(json.dumps(result,indent=2),encoding="utf8")
print(json.dumps(result,indent=2))
raise SystemExit(0 if result["status"]=="OK" else 2)
