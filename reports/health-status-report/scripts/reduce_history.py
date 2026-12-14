#!/usr/bin/env python3
"""Reduce prom_query_range results to the daily traffic history evaluate_health.py needs.

Input: raw results of prom_query_range (resultType "matrix"), each over the last 30 days with a 1 d step:

  sum by (application) (increase(platform_component_bytes{component="datasource", action="input"}[1d]))
  sum by (application) (increase(platform_component_bytes{component="datasink", action="output"}[1d]))
  sum by (id)          (increase(platform_component_bytes{component="pipe", action="pass"}[1d]))

The first two are an application's data-source input and data-sink output. The third is what each pipe passed to its
sinks, by pipe ID: a pipe that writes only to a sink the application does not own (for example the shared WindowsAudit
sink, which carries no application label) shows up in no sink of the application, so evaluate_health.py counts that
pipe's output as the application's. Series with neither an application nor an id label are ignored.

Output history.json: HISTORY_DAYS + 1 day slots, oldest first, the last slot being the latest 24 hours (`slots` gives
each slot's end time, epoch ms). Each point is placed in the slot of its own day, so a series that ended weeks ago
does not look like one that started recently. null means "no series that day" (the application did not exist yet),
0 means "existed and sent nothing".
  apps   {application: {"daily": input + output bytes per slot}}
  pipes  {pipe id: pass bytes per slot}

  reduce_history.py --raw RAW1.json [--raw RAW2.json ...] --out history.json [--now-ms EPOCH_MS]

The latest point in the results is taken as "now" unless --now-ms is given.
"""
import argparse, json, math, sys

DAY_MS = 86400000
HISTORY_DAYS = 30


def js_round(x):
    return math.floor(x + 0.5)   # Math.round in the Fluency 9 page rounds halves up


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", action="append", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--now-ms", type=int)
    a = ap.parse_args()
    series_all = []   # (kind, key, points)
    last_ts = 0
    for path in a.raw:
        try:
            with open(path) as f:
                raw = json.load(f)
        except (OSError, ValueError) as e:
            sys.exit("cannot read %s: %s" % (path, e))
        for s in raw.get("series") or []:
            metric = s.get("metric") or {}
            pts = s.get("points") or []
            if not pts:
                continue
            if metric.get("application"):
                series_all.append(("app", metric["application"], pts))
            elif metric.get("id"):
                series_all.append(("pipe", metric["id"], pts))
            else:
                continue
            last_ts = max(last_ts, max(int(p.get("timestamp") or 0) for p in pts))
    if not series_all:
        sys.exit("no series with an application or id label; history not written")
    now = a.now_ms or last_ts
    n = HISTORY_DAYS + 1
    slots = [now - (HISTORY_DAYS - i) * DAY_MS for i in range(n)]
    apps, pipes = {}, {}
    for kind, key, pts in series_all:
        target = apps if kind == "app" else pipes
        values = target.setdefault(key, [None] * n)
        for p in pts:
            try:
                v = float(p.get("value"))
            except (TypeError, ValueError):
                sys.exit("invalid traffic history value %r" % (p.get("value"),))
            if v != v or v < 0:
                sys.exit("invalid traffic history value %r" % (p.get("value"),))
            slot = n - 1 - js_round((now - int(p.get("timestamp") or 0)) / DAY_MS)
            if 0 <= slot < n:
                values[slot] = (values[slot] or 0) + v
    out = {"capturedAtMs": now, "stepMs": DAY_MS, "days": n, "slots": slots,
           "apps": {k: {"daily": [None if x is None else int(x) for x in v]} for k, v in apps.items()},
           "pipes": {k: [None if x is None else int(x) for x in v] for k, v in pipes.items()}}
    with open(a.out, "w") as f:
        json.dump(out, f)
    print("wrote %s | %d applications, %d pipes, %d days" % (a.out, len(apps), len(pipes), n))


if __name__ == "__main__":
    main()
