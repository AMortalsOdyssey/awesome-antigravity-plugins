"""Render a private, local GA4 report. No visitor data goes into the Pages artifact."""

from collections import Counter, defaultdict
from datetime import date, timedelta
from html import escape
import json
import os
from pathlib import Path
from string import Template
import tempfile
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "private" / "analytics.html"
PLUGIN_EVENTS = ["view_plugin", "copy_install", "visit_repository", "bookmark_plugin"]
SEARCH_EVENTS = ["view_search_results", "search_empty"]


def run_report(property_id, token, metrics, dimensions=(), events=None, cohort=None):
    request = {
        "metrics": [{"name": name} for name in metrics],
        "dimensions": [{"name": name} for name in dimensions],
    }
    if cohort:
        request["cohortSpec"] = cohort
    else:
        request["dateRanges"] = [{"startDate": "30daysAgo", "endDate": "yesterday"}]
    if events:
        request["dimensionFilter"] = {"filter": {
            "fieldName": "eventName", "inListFilter": {"values": events},
        }}
    endpoint = f"https://analyticsdata.googleapis.com/v1beta/properties/{property_id}:runReport"
    rows = []
    while True:
        request["offset"] = str(len(rows))
        req = Request(endpoint, data=json.dumps(request).encode(), headers={
            "Authorization": "Bearer " + token, "Content-Type": "application/json",
        })
        with urlopen(req, timeout=25) as response:
            result = json.load(response)
        for row in result.get("rows", []):
            labels = [cell["value"] for cell in row.get("dimensionValues", [])]
            values = [int(cell["value"]) for cell in row["metricValues"]]
            rows.append((*labels, *values))
        if not result.get("rows") or len(rows) >= result.get("rowCount", 0):
            return rows


def fetch(property_id, token):
    def report(*args, **kwargs):
        return run_report(property_id, token, *args, **kwargs)

    metrics = ["totalUsers", "screenPageViews"]
    totals = report(metrics)
    days = sorted(report(metrics, ["date"]))
    terms = report(["eventCount"], ["eventName", "searchTerm"], SEARCH_EVENTS)
    plugins = report(["eventCount"], ["eventName", "customEvent:plugin_slug"], PLUGIN_EVENTS)
    # Measure exact day-7 return for seven first-session cohorts old enough to observe.
    cohorts = []
    for offset in range(8, 15):
        day = (date.today() - timedelta(days=offset)).isoformat()
        cohorts.append({"dimension": "firstSessionDate", "dateRange": {"startDate": day, "endDate": day}})
    retention = report(["cohortActiveUsers", "cohortTotalUsers"], ["cohort", "cohortNthDay"],
                       cohort={"cohorts": cohorts, "cohortsRange": {"granularity": "DAILY", "endOffset": 7}})
    users = sum(total for _, day, _, total in retention if int(day) == 0)
    returning = sum(active for _, day, active, _ in retention if int(day) == 7)
    return {
        "totals": totals[0] if totals else (0, 0), "days": days, "terms": terms, "plugins": plugins,
        "retention": f"{returning / users:.1%}" if users else "—",
    }


def table_rows(rows, columns):
    content = []
    for label, *values in rows:
        cells = "".join(f"<td>{value:,}</td>" for value in values)
        content.append(f'<tr><th scope="row">{escape(label)}</th>{cells}</tr>')
    return "".join(content) or f'<tr><td colspan="{columns}">暂无数据</td></tr>'


def render(data):
    by_plugin = defaultdict(Counter)
    counts = Counter()
    for event, plugin, value in data.get("plugins", []):
        by_plugin[plugin][event] += value
        counts[event] += value
    plugins = sorted(by_plugin.items(), key=lambda item: item[1]["view_plugin"], reverse=True)
    plugin_rows = [(name, *(values[event] for event in PLUGIN_EVENTS)) for name, values in plugins]
    searches = defaultdict(Counter)
    for event, term, value in data.get("terms", []):
        if term and term != "(not set)":
            searches[event][term] += value
    uv, pv = data.get("totals", ("—", "—"))
    peak = max([1] + [max(users, views) for _, users, views in data.get("days", [])])
    bars = []
    for day, users, views in data.get("days", []):
        label = f"{day[4:6]}/{day[6:]}"
        bars.append(f'<div tabindex="0" title="{label} · UV {users} · PV {views}">'
                    f'<i style="height:{views * 100 / peak:.2f}%"></i>'
                    f'<b style="height:{users * 100 / peak:.2f}%"></b><small>{label}</small></div>')
    template = Template(Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8"))
    return template.substitute(
        uv=uv, pv=pv, copies=counts["copy_install"] if data else "—",
        retention=data.get("retention", "—"), state="hidden" if data else "",
        generated=date.today().isoformat(), bars="".join(bars) or "<p>暂无访问记录</p>",
        plugins=table_rows(plugin_rows, 5),
        searches=table_rows(searches["view_search_results"].most_common(20), 2),
        gaps=table_rows(searches["search_empty"].most_common(20), 2),
    )


def main():
    property_id = os.getenv("GA_PROPERTY_ID", "")
    token = os.getenv("GA_ACCESS_TOKEN", "")
    if property_id and not property_id.isdecimal():
        raise SystemExit("Use a numeric GA_PROPERTY_ID.")
    if not (property_id and token) and OUTPUT.exists():
        raise SystemExit("Set GA_PROPERTY_ID and GA_ACCESS_TOKEN to refresh the existing report.")
    try:
        data = fetch(property_id, token) if property_id and token else {}
    except HTTPError as error:
        raise SystemExit(f"GA4 HTTP {error.code}. Check the property, read access and plugin_slug custom dimension.") from None
    except (URLError, TimeoutError) as error:
        raise SystemExit(f"GA4 connection failed: {error}") from None
    OUTPUT.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=OUTPUT.parent, mode="w", encoding="utf-8", delete=False) as output:
        output.write(render(data))
    Path(output.name).replace(OUTPUT)
    print("Private report:" if data else "Setup required:", OUTPUT)


if __name__ == "__main__":
    main()
