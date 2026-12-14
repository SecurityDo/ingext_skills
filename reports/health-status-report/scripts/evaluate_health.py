#!/usr/bin/env python3
"""Evaluate the health of a tenant's installed applications and write health.json.

The status logic is a port of the Fluency 9 Applications page (ApplicationsPage.tsx, activity.ts,
traffic.ts, pipeline.ts): each installed application instance is Running, Error, Warning,
Disabled or Other. Every value is computed here from saved tool results; nothing is typed in.

Two modes, chosen by the input:
  full        --apps apps.json        from scrub_config.py (list_connector_config): state, errors, live
                                      components, last-active times and 24 h byte totals
  state_only  --connectors connectors.json   from reduce_connectors.py (list_connectors): state only.
                                      No traffic, errors or last-active exist, so status comes from the
                                      connector state alone and the limits say so
Optional: --dumps dumps.json (list_resource_dumps) adds the age of each resource feed.

Status, first match wins (as the Applications page does):
  error      state is Aborted, or the instance has an error message, or a component has an error
             state with active errors (an alert is not an error)
  disabled   any source has disable set
  warning    inactive (state Inactive, or, with --history, the application normally sends data and
             has stopped: see assess_history), or state WaitingForConsent, or a component
             that raised an alert in the last 24 h, or (with --history) no data at all in the history window
  running    traffic in the last 24 h, or state Running
  other      anything else
Missing component: a pending action names a resource that is not a live component. Only a reinstall fixes it, so
it is listed in `missingComponents` and never changes the status or the signals (types collector, datalakeIndex,
invitation, resourceGroup, routerSource are ignored).
Pipe output: a pipe whose sinks are all outside the application (a shared sink such as WindowsAudit) writes to no sink
the application owns, so what it passes counts as the application's output, live and in the history.

  evaluate_health.py (--apps apps.json | --connectors connectors.json) [--dumps dumps.json] --out health.json [--captured-at ISO]
"""
import argparse, datetime, json, re, sys

# Sources of these integrations write to a resource index, not through a router (constants.js).
NO_CONNECTION = {"Office365ResourceWatch", "SentinelOne", "LDAP", "Qualys", "TenableCloud", "BlackKite", "Bitwarden",
                 "MSDefenderEndpoint", "FalconResource", "GSuiteResource", "NetskopeResource"}
LABEL = {"error": "Error", "warning": "Warning", "disabled": "Disabled", "other": "Other", "running": "Running"}
ORDER = {"error": 0, "warning": 1, "disabled": 2, "other": 3, "running": 4}
IGNORED_MISSING = {"collector", "datalakeIndex", "invitation", "resourceGroup", "routerSource"}  # activity.ts
# Inactive (an outage signal) is judged against the application's own last 30 days of traffic, not the last 24 hours.
MIN_HISTORY_DAYS = 14   # fewer days of history than this: not assessed
MIN_ACTIVE_DAYS = 5     # sends data on fewer days than this: too sparse to infer an outage from silence
FLOOR_DAYS = 3          # never flag a silence shorter than 72 hours (covers a weekend)
GAP_FACTOR = 1.5        # silent longer than this many times its longest normal gap
NEW_DAYS = 7           # an application first seen (or installed) within this many days is NEW
HISTORY_DAYS = 30
DAY_MS = 86400000  # the 24 h window the connector reports; an alert newer than this is a warning


def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        sys.exit("cannot read %s: %s" % (path, e))


def parse_iso(t):
    try:
        txt = re.sub(r"(\.\d{6})\d+", r"\1", str(t).replace("Z", "+00:00"))
        d = datetime.datetime.fromisoformat(txt)
        return d if d.tzinfo else d.replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return None


def is_resource_source(s):
    integ = s.get("integration") if s.get("type") == "plugin" else (s.get("integration") or s.get("type"))
    return bool(integ and integ in NO_CONNECTION)


def assess_history(daily):
    """Classify one application's daily traffic (oldest first, last value = latest 24 h, None = did not exist yet).

    status: insufficient (under MIN_HISTORY_DAYS), never (no data at all), sparse (under MIN_ACTIVE_DAYS active days),
    active (data in the latest 24 h), quiet (silent now but within its normal gap), stopped (silent at least FLOOR_DAYS
    and longer than GAP_FACTOR times its longest normal gap)."""
    daily = daily or []
    vals = [v for v in daily if v is not None]
    n = len(vals)
    first = next((i for i, v in enumerate(daily) if v is not None), None)
    # seenDays: days from the first day with a value through the latest day, how long the application has been in the history
    res = {"status": "insufficient", "days": n, "activeDays": sum(1 for v in vals if v > 0), "silentDays": 0, "longestGapDays": 0,
           "seenDays": 0 if first is None else len(daily) - first}
    if n < MIN_HISTORY_DAYS:
        return res
    if res["activeDays"] == 0:
        res["status"] = "never"
        return res
    silent = 0
    for v in reversed(vals):
        if v > 0:
            break
        silent += 1
    res["silentDays"] = silent
    idx = [i for i, v in enumerate(vals) if v > 0]
    gap = 0
    for a_, b_ in zip(idx, idx[1:]):           # zero runs between active days; the current run and the leading zeros do not count
        gap = max(gap, b_ - a_ - 1)
    res["longestGapDays"] = gap
    if res["activeDays"] < MIN_ACTIVE_DAYS:
        res["status"] = "sparse"
    elif silent == 0:
        res["status"] = "active"
    elif silent >= FLOOR_DAYS and silent > GAP_FACTOR * gap:
        res["status"] = "stopped"
    else:
        res["status"] = "quiet"
    return res


def has_error(app, now_ms):
    if app.get("state") == "Aborted" or app.get("errorMsg"):
        return True
    for es in app.get("errorStates") or []:
        if es.get("errors"):
            return True
    return False


def has_alert(app, now_ms):
    """A component raised an alert in the last 24 h. An alert is history, not an active error."""
    for es in app.get("errorStates") or []:
        t = parse_iso((es.get("lastAlert") or {}).get("createdOn"))
        if t and t.timestamp() * 1000 > now_ms - DAY_MS:
            return True
    return False


def missing_components(app, live, pipe_ids):
    """Install actions that name a component the platform no longer has (ApplicationsPage.tsx, activity.ts)."""
    found, seen = [], set()
    for act in app.get("actions") or []:
        res, rid = act.get("resource"), act.get("id") or ""
        if not res or not rid or res in IGNORED_MISSING:
            continue
        # A router pipe is `<router ID>-<pipe ID>`, and either ID may itself contain a hyphen.
        if res == "routerPipe":
            gone = not any(rid == pid or rid.endswith("-" + pid) for pid in pipe_ids)
        else:
            gone = rid not in live
        if gone and (res, rid) not in seen:
            seen.add((res, rid))
            found.append({"resource": res, "id": rid})
    return found


def delivering_pipe_ids(app):
    """Pipes that send the application's events only to sinks it does not own; their output is in none of its sinks."""
    own = {k.get("id") for k in app["sinks"] if k.get("id")}
    return [p["id"] for p in app["pipes"] if p.get("id") and p.get("sinkIDs") and all(x not in own for x in p["sinkIDs"])]


def add(left, right):
    return None if left is None and right is None else (left or 0) + (right or 0)


def application_daily(app, own, pipe_hist):
    """The application's daily bytes in + out: its own series plus what its delivering pipes passed (None = no series)."""
    pipes = [pipe_hist[i] for i in delivering_pipe_ids(app) if i in pipe_hist]
    if own is None and not pipes:
        return None
    total = list(own) if own is not None else [None] * len(pipes[0])
    for values in pipes:
        total = [add(t, values[i] if i < len(values) else None) for i, t in enumerate(total)]
    return total


def day_text(ms):
    d = datetime.datetime.fromtimestamp(ms / 1000.0, datetime.timezone.utc)
    return "%s %d, %d" % (d.strftime("%b"), d.day, d.year)


def first_seen_at(slots, history):
    """The slot of the first day the application has a value in the history, or None."""
    seen = (history or {}).get("seenDays") or 0
    return slots[len(slots) - seen] if seen and slots and seen <= len(slots) else None


def new_application(app, history, first_seen, now_ms, tenant_full):
    """NEW: the traffic history shows it first appeared within NEW_DAYS (only trusted when other applications have the
    full window, so a tenant that is simply new is not all NEW); with no history for it, the integration creation time.
    Returns {"basis": "traffic" | "integration", "since": epoch ms or None} or None."""
    if history is not None and history["seenDays"] > NEW_DAYS:
        return None
    if history is not None and history["seenDays"] > 0 and tenant_full:
        return {"basis": "traffic", "since": first_seen}
    inst = app.get("installedMs")
    if inst and 0 <= now_ms - inst <= NEW_DAYS * DAY_MS:
        return {"basis": "integration", "since": inst}
    return None


def new_reason(new):
    if not new:
        return None
    if new["basis"] == "integration":
        return "Integration created on %s (UTC)" % day_text(new["since"])
    return "First seen in traffic in the last %d days" % NEW_DAYS if new["since"] is None else "First seen in traffic on %s (UTC)" % day_text(new["since"])


def evaluate_full(app, now_ms, hist=None, have_history=False, tenant_full=False, slots=None, pipe_hist=None):
    sources, routers, pipes, sinks = app["sources"], app["routers"], app["pipes"], app["sinks"]
    state = app.get("state") or ""
    tr, last = app.get("traffic") or {}, app.get("lastActive") or {}
    error = has_error(app, now_ms)
    disabled = any(s.get("disable") for s in sources)
    eligible = [s for s in sources if not is_resource_source(s)]
    resource_only = bool(sources) and not eligible and not routers and not pipes
    # No traffic view: every source is a resource source, or the application has no sources, routers, pipes or sinks
    # (an integration-only application such as the AI assistant). It is healthy unless an error shows.
    no_traffic = resource_only or not (sources or routers or pipes or sinks)
    applicable = not no_traffic
    inp = sum(tr.get(s["id"], {}).get("input", 0) for s in eligible if s.get("id"))
    out = sum(tr.get(k["id"], {}).get("output", 0) for k in sinks if k.get("id")) \
        + sum(tr.get(i, {}).get("pass", 0) for i in delivering_pipe_ids(app))
    has_traffic = applicable and (inp > 0 or out > 0)
    history = None
    if applicable and have_history:
        history = assess_history(application_daily(app, (hist or {}).get("daily"), pipe_hist or {}))
    active = (not error) and has_traffic
    # Inactive: the connector says so, or (history collected) the application normally sends data and has stopped.
    inactive = (not error) and (not active) and (state == "Inactive" or bool(history and history["status"] == "stopped"))
    # No data at all in the whole history window (at least MIN_HISTORY_DAYS): is the application even needed?
    nodata = (not error) and (not active) and bool(history and history["status"] == "never")
    live = {x.get("id") for k in ("sources", "routers", "pipes", "sinks", "integrations") for x in app[k]}
    missing = missing_components(app, live, [p["id"] for p in pipes if p.get("id")])
    new = new_application(app, history, first_seen_at(slots or [], history), now_ms, tenant_full)
    alert = (not error) and has_alert(app, now_ms)
    if error:
        kind = "error"
    elif disabled:
        kind = "disabled"
    elif inactive or alert or nodata or state == "WaitingForConsent":
        kind = "warning"
    elif active or state == "Running":
        kind = "running"
    else:
        kind = "other"
    labels = [LABEL[kind]]
    if kind == "warning":
        reasons = []
        if state == "WaitingForConsent":
            reasons.append("Waiting for consent")
        if inactive:
            reasons.append("Inactive")
        if alert:
            reasons.append("Alert")
        if nodata:
            reasons.append("No data in %d days" % min(history["days"], 30))
        labels = reasons or labels
    signals = [x for x, on in (("Error", error), ("Waiting for consent", state == "WaitingForConsent"), ("Disabled source", disabled), ("Inactive", inactive), ("Alert", alert), ("No data", nodata)) if on]
    comp_ids = [("source", s["id"], s["name"]) for s in sources if s.get("id")] + [("router", r["id"], r["name"]) for r in routers if r.get("id")] \
        + [("pipe", p["id"], p["name"]) for p in pipes if p.get("id")] + [("sink", k["id"], k["name"]) for k in sinks if k.get("id")]
    by_id = {cid: (comp, name) for comp, cid, name in comp_ids}
    msgs = []  # kind "error" = an active error; kind "alert" = a past alert (its time is `at`, epoch ms)
    if app.get("errorMsg"):
        msgs.append({"kind": "error", "component": "application", "type": "application", "name": "", "message": app["errorMsg"], "at": None})
    for es in app.get("errorStates") or []:
        cid = es.get("id")
        comp, name = by_id.get(cid, ("", ""))
        if isinstance(es.get("errors"), list):
            msgs += [{"kind": "error", "component": cid, "type": comp, "name": name, "at": None,
                      "message": ((x.get("subject") or "") + " " + (x.get("message") or "")).strip()} for x in es["errors"]]
        la = es.get("lastAlert")
        if la and (la.get("subject") or la.get("message")):
            t = parse_iso(la.get("createdOn"))
            msgs.append({"kind": "alert", "component": cid, "type": comp, "name": name, "at": int(t.timestamp() * 1000) if t else None,
                         "message": ((la.get("subject") or "") + " " + (la.get("message") or "")).strip()})
    err_rows = [{"id": cid, "component": comp, "name": name, "bytes": tr.get(cid, {}).get("error", 0)} for comp, cid, name in comp_ids if tr.get(cid, {}).get("error", 0) > 0]
    return {"status": kind, "labels": labels, "signals": signals, "inputBytes": inp if applicable else None, "outputBytes": out if applicable else None,
            "errorBytes": sum(r["bytes"] for r in err_rows) if applicable else None, "errorRows": err_rows, "errorMessages": msgs, "resourceOnly": resource_only, "noTraffic": no_traffic, "history": history, "new": bool(new), "newReason": new_reason(new), "firstSeenMs": first_seen_at(slots or [], history),
            "missingComponents": missing,
            "lastActiveMs": (max(last.values()) if last else None) if applicable else None, "resourceSources": [s["name"] for s in sources if is_resource_source(s)]}


def evaluate_state_only(app):
    state = app.get("state") or ""
    kind = {"Running": "running", "Aborted": "error", "WaitingForConsent": "warning", "Inactive": "warning"}.get(state, "other")
    labels = {"WaitingForConsent": ["Waiting for consent"], "Inactive": ["Inactive"], "Aborted": ["Aborted"]}.get(state, [LABEL[kind]])
    return {"status": kind, "labels": labels, "signals": [] if kind in ("running", "other") else [labels[0]], "inputBytes": None, "outputBytes": None, "errorBytes": None,
            "errorRows": [], "errorMessages": [], "resourceOnly": False, "noTraffic": False, "history": None, "new": False, "newReason": None, "firstSeenMs": None, "missingComponents": [], "lastActiveMs": None, "resourceSources": []}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apps")
    ap.add_argument("--connectors")
    ap.add_argument("--dumps")
    ap.add_argument("--history", help="history.json from reduce_history.py (30 days of daily traffic); enables the baseline Inactive rule")
    ap.add_argument("--out", required=True)
    ap.add_argument("--captured-at")
    a = ap.parse_args()
    if bool(a.apps) == bool(a.connectors):
        sys.exit("give exactly one of --apps (full) or --connectors (state only)")
    raw = load(a.apps or a.connectors)
    entries = raw.get("entries") or []
    if not entries:
        sys.exit("the input lists no applications; a failed pull is not a healthy tenant")
    now_ms = raw.get("capturedAtMs")
    if a.captured_at:
        now_ms = int(parse_iso(a.captured_at).timestamp() * 1000)
    if not now_ms:
        now_ms = int(datetime.datetime.now(datetime.timezone.utc).timestamp() * 1000)
    mode = "full" if a.apps else "state_only"
    hist = load(a.history) if (a.history and mode == "full") else {}
    hist_apps, pipe_hist, slots = hist.get("apps"), hist.get("pipes") or {}, hist.get("slots") or []
    # A tenant whose history is full for some application or pipe (28+ days with a value) can tell a new application from an old one.
    tenant_full = max([len([v for v in x.get("daily", []) if v is not None]) for x in (hist_apps or {}).values()]
                      + [len([v for v in x if v is not None]) for x in pipe_hist.values()] + [0]) >= 28
    have_history = bool(hist_apps) or bool(pipe_hist)
    apps = []
    for e in entries:
        r = evaluate_full(e, now_ms, (hist_apps or {}).get(e.get("application")), have_history, tenant_full, slots, pipe_hist) if mode == "full" else evaluate_state_only(e)
        r.update(application=e.get("application"), instance=e.get("instance"), displayName=e.get("displayName") or e.get("application"),
                 instanceName=e.get("instanceName"), state=e.get("state"))
        apps.append(r)
    apps.sort(key=lambda r: (ORDER[r["status"]], r["displayName"] or "", r["instance"] or ""))
    counts = {k: sum(1 for r in apps if r["status"] == k) for k in ORDER}

    feeds, newest = [], {}
    if a.dumps:
        for d in load(a.dumps).get("entries", []):
            t = parse_iso(d.get("createdOn"))
            age = (now_ms - t.timestamp() * 1000) / 86400000.0 if t else None
            cust = (d.get("customer") or "")
            feeds.append({"resource": d.get("resource"), "customer": cust, "createdOnMs": int(t.timestamp() * 1000) if t else None, "ageDays": age,
                          "count": d.get("count"), "empty": d.get("count") == 0, "stale": (age is not None and age > 1) or d.get("count") == 0})
            if t and (cust.lower() not in newest or t.timestamp() * 1000 > newest[cust.lower()]):
                newest[cust.lower()] = int(t.timestamp() * 1000)
    for r in apps:
        r["resourceSources"] = [{"name": n, "newestDumpMs": newest.get((n or "").lower())} for n in r["resourceSources"]]
    limits = ["Status follows the Fluency 9 Applications page. A Running connector does not prove its data is current: resource sources have no traffic, so see the resource-feed ages."]
    if mode == "state_only":
        limits.append("State only: the connector gave no traffic, errors, last-active times or live components, so status comes from the connector state alone. An application with a failing source or no recent data still reads Running.")
    else:
        limits += ["The connector does not expose a disabled flag beyond a source's disable setting. Only each error state's latest alert is kept.",
                   ]
        if have_history:
            hs = [r["history"] for r in apps if r.get("history")]
            ins = [r["displayName"] for r in apps if r.get("history") and r["history"]["status"] == "insufficient"]
            limits.append("Inactive is judged against each application's own last 30 days of traffic (platform metrics): it needs at least %d days of history and %d active days, and flags a silence of at least %d days that is also longer than %.1f times its longest normal gap. An application with no data at all in the window is also a warning (is it still needed?). Detection is on whole days, so an outage shows after about %d days at the earliest."
                          % (MIN_HISTORY_DAYS, MIN_ACTIVE_DAYS, FLOOR_DAYS, GAP_FACTOR, FLOOR_DAYS))
            limits.append("Output counts what a pipe passes to a sink the application does not own (such as the shared WindowsAudit sink), in the live 24 hours and in the history, so such an application is not read as idle.")
            if ins:
                limits.append("Not assessed for inactivity (under %d days of history): %s." % (MIN_HISTORY_DAYS, ", ".join(sorted(ins))))
        else:
            limits.append("Traffic history was not collected, so Inactive is raised only when the connector reports state Inactive. A silent application is not flagged.")
    if not a.dumps:
        limits.append("Resource-feed freshness was not collected.")
    out = {"mode": mode, "capturedAtMs": now_ms, "applications": apps, "counts": counts,
           "totals": {"inputBytes": sum(r["inputBytes"] for r in apps if r["inputBytes"] is not None) if mode == "full" else None,
                      "outputBytes": sum(r["outputBytes"] for r in apps if r["outputBytes"] is not None) if mode == "full" else None},
           "resourceFeeds": feeds if a.dumps else None, "limits": limits}
    with open(a.out, "w") as f:
        json.dump(out, f, indent=1)
    print("wrote %s | %s mode, %d applications: %d running, %d error, %d warning, %d disabled, %d other" % (a.out, mode, len(apps), counts["running"], counts["error"], counts["warning"], counts["disabled"], counts["other"]))


if __name__ == "__main__":
    main()
