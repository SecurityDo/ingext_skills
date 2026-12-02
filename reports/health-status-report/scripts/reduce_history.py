#!/usr/bin/env python3
"""Reduce prom_query_range results to the per-application daily traffic history evaluate_health.py needs.

Input: one or more raw results of prom_query_range (resultType "matrix"), each a sum by (application) of daily
bytes (increase over 1d, step 1d, from -30d to now). Run it on the source side and the sink side:

  sum by (application) (increase(platform_component_bytes{component="datasource", action="input"}[1d]))
  sum by (application) (increase(platform_component_bytes{component="datasink", action="output"}[1d]))

Output history.json: for every application, one number per day (input + output bytes), oldest first, the last
value being the latest 24 hours. A series that starts late (a new application) is padded on the left with null,
so null means "did not exist yet", while 0 means "existed and sent nothing". Series without an application
label are ignored.

  reduce_history.py --raw RAW1.json [--raw RAW2.json ...] --out history.json
"""
import argparse, json, sys

STEP_MS = 86400000


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", action="append", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    per_app = {}   # application -> list of series (each a list of values, oldest first)
    last_ts = 0
    for path in a.raw:
        try:
            with open(path) as f:
                raw = json.load(f)
        except (OSError, ValueError) as e:
            sys.exit("cannot read %s: %s" % (path, e))
        for s in raw.get("series") or []:
            app = (s.get("metric") or {}).get("application")
            pts = s.get("points") or []
            if not app or not pts:
                continue
            per_app.setdefault(app, []).append([float(p.get("value") or 0) for p in pts])
            last_ts = max(last_ts, max(int(p.get("timestamp") or 0) for p in pts))
    if not per_app:
        sys.exit("no series with an application label; history not written")
    n = max(len(v) for series in per_app.values() for v in series)
    apps = {}
    for app, series in per_app.items():
        daily = [None] * n
        for v in series:                       # right-align: the last point is the latest 24 hours
            for i, x in enumerate(v):
                j = n - len(v) + i
                daily[j] = (daily[j] or 0) + x
        apps[app] = {"daily": [None if x is None else int(x) for x in daily]}
    out = {"capturedAtMs": last_ts, "stepMs": STEP_MS, "days": n, "apps": apps}
    with open(a.out, "w") as f:
        json.dump(out, f)
    print("wrote %s | %d applications, %d days" % (a.out, len(apps), n))


if __name__ == "__main__":
    main()
