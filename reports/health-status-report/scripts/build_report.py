#!/usr/bin/env python3
"""Render the Installed Applications Health report (HTML + CSV) from health.json.

health.json is written by scripts/evaluate_health.py, which applies the
Fluency 9 Applications-page status logic. This script only lays the result out; it computes nothing about
status, so the report and every other consumer of health.json agree. Missing evidence is stated,
never assumed healthy.

  build_report.py --health health.json --tenant acme --tenant-name "Example Corp" --site Develop --out report.html --csv applications.csv
"""
import argparse, csv, datetime, html, json, os, sys
import os as _os, sys as _sys, glob as _glob
def _find_brand_kit():
    # The Fluency report brand kit lives only in the `fluency-report` skill (scripts/). Find that skill next to this one.
    here = _os.path.dirname(_os.path.abspath(__file__)); home = _os.path.expanduser("~")
    cands = [_os.environ.get("FLUENCY_BRAND_DIR"), here]
    up = here
    for _ in range(5):
        up = _os.path.dirname(up); cands.append(_os.path.join(up, "fluency-report", "scripts"))
    cands += [_os.path.join(home, ".claude", "skills", "fluency-report", "scripts")]
    cands += _glob.glob(_os.path.join(home, ".claude", "skills", "**", "fluency-report", "scripts"), recursive=True)
    for c in cands:
        if c and _os.path.exists(_os.path.join(c, "fluency_brand.py")):
            return c
    raise SystemExit("The Fluency report brand kit was not found. Install the `fluency-report` skill (this report uses its "
                     "scripts/fluency_brand.py and brand.css), or set FLUENCY_BRAND_DIR to that skill's scripts folder.")
_sys.path.insert(0, _find_brand_kit())
import fluency_brand as fb  # Fluency report brand kit, from the fluency-report skill

# Status colours are rgb() on purpose: fluency_brand.apply_brand remaps every #hex colour in the body onto
# its editorial palette (green would become blue), and rgb() values are left alone.
KINDS = {"error": ("Error", "rgb(185,28,28)"), "warning": ("Warning", "rgb(234,179,8)"), "disabled": ("Disabled", "rgb(100,116,139)"),
         "other": ("Other", "rgb(100,116,139)"), "running": ("Running", "rgb(21,128,61)")}
KPI_COLOR = {"running": "rgb(21,128,61)", "warning": "rgb(202,138,4)", "error": "rgb(185,28,28)"}  # warning text is darker yellow to stay readable on white
ORDER = {"error": 0, "warning": 1, "disabled": 2, "other": 3, "running": 4}


CSS = """:root{--navy:#14213d;--ink:#1f2937;--mut:#64748b;--line:#e2e8f0;--bg:#f4f6fa;--card:#fff;--acc:#1d4ed8}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.55 -apple-system,"Segoe UI",Inter,Helvetica,Arial,sans-serif}
.wrap{max-width:1060px;margin:0 auto;padding:0 28px 48px}
.hero{background:linear-gradient(135deg,#0f1a33 0%,#1d3461 100%);color:#fff;padding:38px 0 70px}
.hero .wrap{padding-bottom:0}
.eyebrow{letter-spacing:.14em;text-transform:uppercase;font-size:11px;color:#9db4e0;font-weight:600}
.hero h1{margin:6px 0 4px;font-size:30px;font-weight:700;letter-spacing:-.01em}
.chips{margin-top:18px}.chip{display:inline-block;background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.22);color:#e6edfb;border-radius:999px;padding:3px 12px;font-size:12px;margin:0 8px 6px 0}
.chip code{font-family:ui-monospace,Menlo,Consolas,monospace}
.kpis{display:grid;grid-template-columns:repeat(var(--k,4),1fr);gap:14px;margin-top:-46px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;box-shadow:0 2px 8px rgba(15,26,51,.06);border-top:4px solid var(--c)}
.kpi b.sm{font-size:20px;padding:6px 0}.kpi b{display:block;font-size:32px;line-height:1.1;color:var(--c)}.kpi span{color:var(--mut);font-size:12px;text-transform:uppercase;letter-spacing:.06em;font-weight:600}
.panel{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px 22px;margin-top:18px;box-shadow:0 1px 4px rgba(15,26,51,.04)}
.panel p{margin:6px 0}.panel p:first-child{margin-top:0}.panel p:last-child{margin-bottom:0}
h2{font-size:18px;margin:34px 0 4px;color:var(--navy);display:flex;align-items:center;gap:10px;break-after:avoid;page-break-after:avoid}
h2 .n{background:var(--navy);color:#fff;border-radius:6px;font-size:12px;padding:2px 8px;font-weight:600}
.read{border-left:4px solid var(--acc);background:#eff4ff;border-radius:0 10px 10px 0;padding:14px 18px;margin-top:18px;color:#1e3a8a;break-inside:avoid}
.bar{display:flex;height:14px;border-radius:7px;overflow:hidden;background:var(--line);margin:10px 0 6px}.bar i{display:block;height:100%}
.legend{display:flex;flex-wrap:wrap;gap:16px;color:var(--mut);font-size:12px}.legend em{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px;vertical-align:-1px}
table{border-collapse:separate;border-spacing:0;width:100%;table-layout:fixed;font-size:13px}
th{background:#f1f5f9;color:#475569;text-align:left;font-size:11px;text-transform:uppercase;letter-spacing:.07em;padding:10px 12px;border-bottom:1px solid var(--line);position:sticky;top:0}
td{padding:11px 12px;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere}
tr:last-child td{border-bottom:0}tbody tr:hover td{background:#f8fafc}
td.app{border-left:4px solid var(--c)}
.tw{border:1px solid var(--line);border-radius:12px;overflow:hidden;overflow:clip;background:var(--card);margin-top:10px}
.pill{display:inline-block;color:#fff;border-radius:999px;padding:2px 11px;font-size:11px;font-weight:600;white-space:nowrap;background:var(--c)}
.small{font-size:12px;color:var(--mut)}.cap{font-size:12px;color:var(--navy);margin-bottom:4px;font-weight:600}
.two{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:10px;align-items:start}.two>div{min-width:0}
.two .panel{margin-top:0}.fig{break-inside:avoid}.fig svg{display:block;max-width:100%;height:auto}
.gaps{margin:0;padding-left:20px}.gaps li{margin:5px 0}
.foot{margin-top:34px;color:var(--mut);font-size:12px;border-top:1px solid var(--line);padding-top:14px}.foot p{margin:4px 0}
@media (max-width:760px){.kpis{grid-template-columns:1fr 1fr}.two{grid-template-columns:1fr}.hero h1{font-size:24px}}
@media print{.kpi b.sm{font-size:14px;padding:8px 0}body{background:#fff}.wrap{max-width:none;padding:0 0 16px}.hero{border-radius:12px;padding:26px 0 62px}.hero .wrap{padding:0 24px}.kpis{grid-template-columns:repeat(var(--k,4),1fr);margin:-46px 14px 0}.two{grid-template-columns:1fr 1fr}tr,.card,.kpi,.panel,.fig,.read{break-inside:avoid}th{position:static}.hero,.kpi,.pill,.bar i,td.app,.read,.n,.legend em,.chip{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
"""

def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def size(n):
    if n is None:
        return "-"
    n = float(n)
    for u in ("B", "KB", "MB", "GB", "TB", "PB"):
        if abs(n) < 1024 or u == "PB":
            return ("%d %s" % (n, u)) if u == "B" else ("%.1f %s" % (n, u))
        n /= 1024.0


def esc(s):
    return html.escape(str(s))


def nm(v):
    """Application name, with a [NEW] tag in front when it was added in the last week."""
    tag = '<b title="%s" style="color:rgb(23,93,154);font-size:.82em;letter-spacing:.04em;margin-right:6px">[NEW]</b>' % esc(v.get("new_reason") or "") if v.get("new") else ""
    return tag + esc(v["app"]["displayName"])


def pill(kind, label):
    c = KINDS[kind][1]
    fg = "rgb(31,41,55)" if kind == "warning" else "white"  # dark text on the yellow pill
    return '<span class="pill" style="--c:%s;background:%s;border-color:%s;color:%s">%s</span>' % (c, c, c, fg, esc(label))


def age(ms, now_ms):
    if not ms:
        return "no activity in 24 h"
    h = (now_ms - ms) / 3600000.0
    return "%.0f min ago" % (h * 60) if h < 1 else "%.1f h ago" % h


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--health", required=True, help="health.json from scripts/evaluate_health.py")
    ap.add_argument("--tenant", required=True)
    ap.add_argument("--tenant-name", required=True)
    ap.add_argument("--site", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--csv", required=True)
    a = ap.parse_args()
    h = load(a.health)
    if not h or not h.get("applications"):
        sys.exit("health.json is missing or lists no applications; run scripts/evaluate_health.py first")
    now_ms = h["capturedAtMs"]
    now = datetime.datetime.fromtimestamp(now_ms / 1000.0, datetime.timezone.utc).replace(tzinfo=None, microsecond=0)
    state_only = h.get("mode") == "state_only"
    views = []
    for r in h["applications"]:
        views.append({"kind": r["status"], "labels": r["labels"], "signals": r["signals"], "input": r["inputBytes"], "output": r["outputBytes"],
                      "error_bytes": r["errorBytes"], "err_rows": r["errorRows"],
                      "err_msgs": r["errorMessages"], "history": r.get("history"), "new": bool(r.get("new")), "new_reason": r.get("newReason"), "missing": r.get("missingComponents") or [], "resource_only": r["resourceOnly"], "no_traffic": r.get("noTraffic", r["resourceOnly"]), "state": r["state"],
                      "last_active": r["lastActiveMs"], "app": {"application": r["application"], "instance": r["instance"], "displayName": r["displayName"], "instanceName": r["instanceName"],
                                                                 "sources": [{"name": x["name"], "newest": x["newestDumpMs"]} for x in r["resourceSources"]]}})
    cnt = h["counts"]
    tot_in, tot_out = h["totals"]["inputBytes"], h["totals"]["outputBytes"]

    with open(a.csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["application", "instance", "display_name", "connector_state", "status", "reasons", "input_bytes_24h", "output_bytes_24h", "error_bytes_24h", "signals", "new", "new_reason", "missing_components"])
        for v in views:
            ap_ = v["app"]
            w.writerow([ap_["application"], ap_["instance"], ap_["displayName"], v["state"], v["kind"], " | ".join(v["labels"]),
                        "" if v["input"] is None else v["input"], "" if v["output"] is None else v["output"], "" if v["error_bytes"] is None else v["error_bytes"], " | ".join(v["signals"]), "yes" if v["new"] else "", v["new_reason"] or "",
                        " | ".join("%s %s" % (m["resource"], m["id"]) for m in v["missing"])])

    def traffic(v):
        if v["no_traffic"]:
            return "-"
        return "n/a (state only)" if state_only else ("n/a" if v["input"] is None else "\u2193 %s<br>\u2191 %s" % (size(v["input"]), size(v["output"])))
    rows = "".join("<tr><td class=\"app\" style=\"--c:%s;border-left:4px solid %s;padding-left:14px\"><b>%s</b><br><span class=\"small\">%s</span></td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
        KINDS[v["kind"]][1], KINDS[v["kind"]][1], nm(v), esc(v["app"]["instanceName"] or v["app"]["instance"] or ""),
        " ".join(pill(v["kind"], l) for l in v["labels"]), traffic(v),
        "-" if v["no_traffic"] else ("n/a" if v["error_bytes"] is None else size(v["error_bytes"])), "-" if v["no_traffic"] else ("n/a" if state_only else esc(age(v["last_active"], now_ms)))) for v in views)
    # One row per component that has error bytes or an active error; its error messages sit in the same row.
    def comp_label(typ, name):
        return ("%s: %s" % (typ.capitalize(), name)) if typ and name else (typ.capitalize() or name or "Application")
    err_out = []
    for v in views:
        rows_by = {}
        for e in v["err_rows"]:
            rows_by[e.get("id") or e["name"]] = {"label": comp_label(e["component"], e["name"]), "bytes": e["bytes"], "msgs": []}
        for m in v["err_msgs"]:
            if m["kind"] != "error":
                continue
            r_ = rows_by.setdefault(m["component"], {"label": comp_label(m["type"], m["name"]), "bytes": None, "msgs": []})
            r_["msgs"].append(m["message"].strip() or "(no message)")
        err_out += [(nm(v), r_) for r_ in rows_by.values()]
    err_tr = "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
        a_, esc(r_["label"]), "-" if r_["bytes"] is None else size(r_["bytes"]), "<br>".join(esc(x) for x in r_["msgs"]) or "-") for a_, r_ in err_out) \
        or '<tr><td colspan="4">%s</td></tr>' % ("Not collected in state-only mode." if state_only else "No component reported error bytes or an active error in the last 24 hours.")
    # Warnings: one row per application with status warning; the detail depends on the reason.
    def warn_detail(v, label):
        if label == "Alert":
            al = [m for m in v["err_msgs"] if m["kind"] == "alert" and m["at"] and m["at"] > now_ms - 86400000]
            return "<br>".join("%s (%s): %s" % (esc(comp_label(m["type"], m["name"])), esc(age(m["at"], now_ms)), esc(m["message"])) for m in al) or "Alert in the last 24 hours."
        if label.startswith("No data"):
            return "%s Is the application still needed? If yes, the sender was probably never set up; if not, it can be removed." % esc(label + ".")
        if label == "Inactive":
            hs = v.get("history")
            if hs and hs["status"] == "stopped":
                return "No data for %d days; its longest normal gap in the last %d days was %d day(s)." % (hs["silentDays"], min(hs["days"], 30), hs["longestGapDays"])
            return "The connector reports state Inactive."
        if label == "Waiting for consent":
            return "Admin consent has not been completed, so no data is flowing."
        return esc(label)
    warn_tr = "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (nm(v), " ".join(pill("warning", l) for l in v["labels"]),
                                                                    "<br>".join(warn_detail(v, l) for l in v["labels"]))
                      for v in views if v["kind"] == "warning") or '<tr><td colspan="3">No application has a warning.</td></tr>'
    # Missing components never change a status: only a reinstall recreates them, so they are listed, not warned.
    miss = [(v, m) for v in views for m in v["missing"]]
    miss_tr = "".join("<tr><td>%s</td><td>%s</td><td><code>%s</code></td></tr>" % (nm(v), esc(m["resource"]), esc(m["id"])) for v, m in miss) \
        or '<tr><td colspan="3">No installed application is missing a component.</td></tr>'
    res_rows = []
    for v in views:
        for src in v["app"]["sources"]:
            res_rows.append("<tr><td>%s</td><td>%s</td></tr>" % (esc(src["name"]), esc(("%.1f h ago" % ((now_ms - src["newest"]) / 3600000.0)) if src["newest"] else "no dump listed")))
    res_tr = "".join(res_rows) or '<tr><td colspan="2">No resource sources.</td></tr>'
    attn = [v for v in views if v["kind"] in ("error", "warning")]
    actions = ["<li><b>%s</b>: %s. %s</li>" % (nm(v), esc(" · ".join(v["labels"])),
               "Open the application and read its error." if v["kind"] == "error" else ("Confirm with the customer whether it is still needed. If yes, fix the sender; if no, remove the application." if any(l.startswith("No data") for l in v["labels"]) else "Check the installation and its data sources.")) for v in attn] \
        or ["<li>No application is in error or has a warning from this evidence.</li>"]
    title = "%s Installed Applications Health Report" % a.tenant_name
    head = "no application is in error or has a warning" if not attn else "%d application(s) are in error or have a warning" % len(attn)
    kp = "".join('<div class="kpi" style="--c:%s"><b%s%s>%s</b><span>%s</span></div>' % (c, ' class="sm"' if len(str(v)) > 8 else "", ' style="color:%s"' % c if c in KPI_COLOR.values() else "", v, l) for v, l, c in [
        (len(views), "Installed", "#14213D"), (cnt["running"], "Running", KPI_COLOR["running"]), (cnt["error"], "Error", KPI_COLOR["error"]),
        (cnt["warning"], "Warning", KPI_COLOR["warning"]), ("n/a" if state_only else "\u2193 %s<br>\u2191 %s" % (size(tot_in), size(tot_out)), "\u2193 In \u2191 Out, 24 h", "#1D4ED8")])
    nv = len(views) or 1
    pbar = '<div class="bar" aria-hidden="true">%s</div><div class="legend">%s</div>' % (
        "".join('<i style="width:%.1f%%;background:%s"></i>' % (100.0 * cnt[k] / nv, KINDS[k][1]) for k in ORDER if cnt[k]),
        "".join('<span><em style="background:%s"></em>%s %d</span>' % (KINDS[k][1], KINDS[k][0], cnt[k]) for k in ORDER))
    doc = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title><style>{css}</style></head><body>
<div class="hero"><div class="wrap"><div class="eyebrow">Application health</div><h1>{title}</h1><div class="chips"><span class="chip">Tenant: {tname} (grid account <code>{tenant}</code>)</span><span class="chip">Last 24 hours to {now} UTC</span><span class="chip">Site: {site}</span></div></div></div>
<div class="wrap">
<div class="kpis" style="--k:5">{kp}</div>
<div class="panel"><b>Status mix</b>{pbar}</div>
<div class="panel">
<p><b>What the evidence shows.</b> {tname} has {n} installed applications: {c_run} running, {c_err} in error, {c_att} with a warning, {c_dis} disabled, {c_oth} other. {head}.</p>
<p><b>Why it matters.</b> An application in error or waiting for consent is a data source the customer believes is monitored but is not delivering.</p>
<p><b>Result.</b> Status follows the Fluency 9 Applications page: the connector state, recent traffic through the application's sources and sinks, and whether it has ever carried data. Output includes what its pipes pass to sinks it does not own.</p>
<p><b>Evidence strength.</b> {strength}</p></div>
<h2><span class="n">1</span>Installed applications</h2>
<div class="tw"><table><colgroup><col style="width:28%"><col style="width:24%"><col style="width:20%"><col style="width:12%"><col style="width:16%"></colgroup><thead><tr><th>Application</th><th>Status</th><th>\u2193 In \u2191 Out, 24 h</th><th>Error bytes</th><th>Last active</th></tr></thead><tbody>{rows}</tbody></table></div>
<div class="read">Running means the connector reports Running or the application moved data in the last 24 hours. A Running connector does not prove its data is current: a resource source (Office 365 resource watch, Qualys) has no traffic, so check the freshness table below.</div>
<h2><span class="n">2</span>Errors</h2>
<div class="tw"><table><colgroup><col style="width:22%"><col style="width:24%"><col style="width:12%"><col style="width:42%"></colgroup><thead><tr><th>Application</th><th>Component</th><th>Error bytes</th><th>Error message</th></tr></thead><tbody>{err_tr}</tbody></table></div>
<h2><span class="n">3</span>Warnings</h2>
<div class="tw"><table><colgroup><col style="width:24%"><col style="width:22%"><col style="width:54%"></colgroup><thead><tr><th>Application</th><th>Reason</th><th>Detail</th></tr></thead><tbody>{warn_tr}</tbody></table></div>
<h3>Missing components</h3>
<div class="tw"><table><colgroup><col style="width:34%"><col style="width:22%"><col style="width:44%"></colgroup><thead><tr><th>Application</th><th>Component type</th><th>ID</th></tr></thead><tbody>{miss_tr}</tbody></table></div>
<p class="small">The install created these components, but they no longer exist. Uninstall and install the application again to recreate them. They do not change an application's status.</p>
<h2><span class="n">4</span>Resource sources: freshness</h2>
<div class="tw"><table><colgroup><col style="width:60%"><col style="width:40%"></colgroup><thead><tr><th>Source</th><th>Newest dump written</th></tr></thead><tbody>{res_tr}</tbody></table></div>
<p class="small">Informational only; it does not change an application's status.</p>
<h2><span class="n">5</span>Recommended actions</h2><div class="panel"><ul class="gaps">{actions}</ul></div>
<div class="foot"><h2><span class="n">6</span>Limits</h2><ul class="gaps">{limits}</ul>
<h2><span class="n">7</span>Methodology</h2><p>Read-only calls through the {site} MCP connector against account <code>{tenant}</code> on {now} UTC, evaluated by scripts/evaluate_health.py ({mode}). Credentials in the raw result were removed before use. A per-application CSV accompanies this report.</p></div>
</div></body></html>""".format(
        css=CSS, miss_tr=miss_tr, pbar=pbar, title=esc(title), tname=esc(a.tenant_name), tenant=esc(a.tenant), now=now.strftime("%d %b %Y %H:%M"), site=esc(a.site), n=len(views),
        c_run=cnt["running"], c_err=cnt["error"], c_att=cnt["warning"], c_dis=cnt["disabled"], c_oth=cnt["other"], head=head[0].upper() + head[1:],
        kp=kp, warn_tr=warn_tr, rows=rows, err_tr=err_tr, res_tr=res_tr, actions="".join(actions),
        limits="".join("<li>%s</li>" % esc(x) for x in h["limits"]), mode=esc("state-only mode" if state_only else "full mode"),
        strength=esc("Confirmed: the connector state of each application. Unknown: traffic, errors, last-active times and missing components, which this run could not read." if state_only else "Confirmed: connector state, errors, 24-hour traffic and error bytes, and each component's last activity within the 24-hour window, all from the tenant's own connector configuration. Unknown: whether a source is disabled beyond its disable setting."))
    with open(a.out, "w") as f:
        f.write(fb.apply_brand(doc))
    print("wrote", a.out, a.csv, "| %d apps: %d running, %d error, %d warning, %d disabled, %d other" % (len(views), cnt["running"], cnt["error"], cnt["warning"], cnt["disabled"], cnt["other"]))


if __name__ == "__main__":
    main()
