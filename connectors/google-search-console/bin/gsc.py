#!/usr/bin/env python3
"""Google Search Console helper (custom.google-search-console).

Usage:
  python3 gsc.py properties
      List the Search Console properties the connected account can access,
      with the permission level for each.

  python3 gsc.py performance [--site <property>] [--days 28]
                              [--start YYYY-MM-DD] [--end YYYY-MM-DD]
                              [--limit 25] [--type web] [--include-fresh]
      Totals for the period plus the top queries and top pages by clicks.

  python3 gsc.py top10-watch [--site <property>] [--days 28]
                             [--queries "q1,q2"] [--queries-file <file.json>]
                             [--start YYYY-MM-DD] [--end YYYY-MM-DD]
      For each target query, report the average position over the period,
      whether it sits inside the top 10, and the best ranking page.

  python3 gsc.py page-check --url <page URL> [--site <property>]
                            [--days 28] [--limit 25]
                            [--start YYYY-MM-DD] [--end YYYY-MM-DD]
      Per-query performance for one page, with the previous period of the
      same length alongside for comparison.

  python3 gsc.py inspect --url <page URL> [--site <property>] [--language ja]
      URL Inspection API result for one URL (index status, crawl state).

  python3 gsc.py sitemaps [--site <property>]
      Sitemap list for the property with submission and download state.

The property and the target query list are never hard-coded here. Pass
--site and --queries on the command line, or keep local defaults in
config.local.json beside this connector folder (see config.example.json).
That file is local only and must never be published.

Auth: service account. The helper reads the service account JSON key
whose path is named in config.local.json ("service_account_key"), builds
a short-lived RS256 JWT scoped to webmasters.readonly, and exchanges it
at oauth2.googleapis.com/token for an access token, which it sends as
Authorization: Bearer. Signing runs through the openssl CLI: the private
key is written only to a 0600 temporary file that is deleted immediately
after signing. The key material and the access token never appear in
arguments, environment, files, or output; the token lives in memory only
for the duration of the run. Redirects are refused. Every call is a
read, so a failed call is safe to retry.

Output: one JSON object per run. The envelope always carries the command,
the property (when one is in play), the period (when one is in play) and
fetched_at as an ISO 8601 timestamp in Asia/Tokyo time, so numbers are
never quoted without their context. Dates sent to the API follow the
Search Console convention (Pacific Time days). Search data lags two to
three days, so the default period ends three days before today.
"""
import argparse
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

CONNECTOR = "custom.google-search-console"
API_BASE = "https://www.googleapis.com/webmasters/v3"
INSPECT_ENDPOINT = "https://searchconsole.googleapis.com/v1/urlInspection/index:inspect"
TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
DEFAULT_KEY_PATH = os.path.expanduser("~/.config/muse-gsc/gsc-reader-key.json")
JST = ZoneInfo("Asia/Tokyo")
CONFIG_PATH = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config.local.json")
)
DATA_LAG_DAYS = 3


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("redirect refused, verify the endpoint")


def load_config() -> dict:
    """Read local defaults (site, queries) when the local config exists."""
    if not os.path.exists(CONFIG_PATH):
        return {}
    with open(CONFIG_PATH, encoding="utf-8") as f:
        config = json.load(f)
    if not isinstance(config, dict):
        raise RuntimeError(f"config file is not a JSON object: {CONFIG_PATH}")
    return config


_TOKEN_CACHE: dict = {"access_token": None, "expires_at": 0.0}
_CONFIG: dict = {}


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _load_key() -> dict:
    """Load the service account key JSON named by the local config."""
    path = os.path.expanduser(
        _CONFIG.get("service_account_key") or DEFAULT_KEY_PATH)
    if not os.path.exists(path):
        raise RuntimeError(
            f"service account key not found at {path}. Set "
            "\"service_account_key\" in config.local.json."
        )
    with open(path, encoding="utf-8") as f:
        key = json.load(f)
    if key.get("type") != "service_account" or not key.get("client_email") \
            or not key.get("private_key"):
        raise RuntimeError(f"key file is not a service account key: {path}")
    return key


def _sign_rs256(signing_input: bytes, private_key_pem: str) -> bytes:
    """Sign with the openssl CLI.

    The private key touches disk only as the 0600 temporary file that
    tempfile.mkstemp creates, and that file is deleted immediately after
    signing, whether signing succeeds or not.
    """
    fd, key_path = tempfile.mkstemp(prefix="gsc-key-", suffix=".pem")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(private_key_pem)
        proc = subprocess.run(
            ["openssl", "dgst", "-sha256", "-sign", key_path],
            input=signing_input, capture_output=True, timeout=30,
        )
        if proc.returncode != 0:
            detail = proc.stderr.decode("utf-8", "replace")[:500]
            raise RuntimeError(f"openssl signing failed: {detail}")
        return proc.stdout
    finally:
        try:
            os.unlink(key_path)
        except OSError:
            pass


def get_access_token() -> str:
    """Exchange a signed JWT for an access token, cached in memory only."""
    now = time.time()
    if _TOKEN_CACHE["access_token"] and now < _TOKEN_CACHE["expires_at"] - 60:
        return _TOKEN_CACHE["access_token"]
    key = _load_key()
    issued = int(now)
    header = {"alg": "RS256", "typ": "JWT"}
    claims = {
        "iss": key["client_email"],
        "scope": SCOPE,
        "aud": TOKEN_ENDPOINT,
        "iat": issued,
        "exp": issued + 3600,
    }
    signing_input = (
        _b64url(json.dumps(header, separators=(",", ":")).encode("utf-8"))
        + "."
        + _b64url(json.dumps(claims, separators=(",", ":")).encode("utf-8"))
    ).encode("ascii")
    signature = _sign_rs256(signing_input, key["private_key"])
    assertion = signing_input.decode("ascii") + "." + _b64url(signature)
    body = urllib.parse.urlencode({
        "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
        "assertion": assertion,
    }).encode("utf-8")
    request = urllib.request.Request(
        TOKEN_ENDPOINT, data=body, method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with urllib.request.build_opener(NoRedirect()).open(
                request, timeout=60) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:2000]
        raise RuntimeError(f"HTTP {e.code} from token endpoint: {detail}") from e
    token = result.get("access_token")
    if not token:
        raise RuntimeError(f"token endpoint returned no access token: {result}")
    _TOKEN_CACHE["access_token"] = token
    _TOKEN_CACHE["expires_at"] = now + int(result.get("expires_in", 3600))
    return token


def api_request(method: str, url: str, body: dict | None = None) -> dict:
    """Run one authenticated Search Console API call and return the JSON."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Authorization": f"Bearer {get_access_token()}"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=60) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:2000]
        raise RuntimeError(f"HTTP {e.code} from Search Console API: {detail}") from e


def site_path(site: str) -> str:
    """URL-encode a property name for use as a path segment."""
    return urllib.parse.quote(site, safe="")


def resolve_site(args, config: dict) -> str:
    site = getattr(args, "site", None) or config.get("site")
    if not site:
        raise RuntimeError(
            "no property given. Pass --site or set \"site\" in config.local.json. "
            "Run the properties command to see the exact property names."
        )
    return site


def resolve_period(args) -> tuple[date, date]:
    """Resolve the reporting period. Defaults end at the data lag horizon."""
    today = datetime.now(JST).date()
    end = date.fromisoformat(args.end) if args.end else today - timedelta(days=DATA_LAG_DAYS)
    start = date.fromisoformat(args.start) if args.start else end - timedelta(days=args.days - 1)
    if start > end:
        raise RuntimeError(f"period start {start} is after period end {end}")
    return start, end


def envelope(command: str, data: dict, site: str | None = None,
             period: tuple[date, date] | None = None) -> dict:
    out = {
        "connector": CONNECTOR,
        "command": command,
        "fetched_at": datetime.now(JST).isoformat(timespec="seconds"),
    }
    if site is not None:
        out["property"] = site
    if period is not None:
        start, end = period
        out["period"] = {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "days": (end - start).days + 1,
        }
    out.update(data)
    return out


def metric_row(keys: dict, row: dict | None) -> dict:
    """Normalize one Search Analytics row into named metrics."""
    if row is None:
        return {**keys, "clicks": 0, "impressions": 0, "ctr": 0.0,
                "ctr_percent": 0.0, "position": None}
    ctr = float(row.get("ctr", 0.0))
    return {
        **keys,
        "clicks": int(row.get("clicks", 0)),
        "impressions": int(row.get("impressions", 0)),
        "ctr": ctr,
        "ctr_percent": round(ctr * 100, 2),
        "position": round(float(row["position"]), 2) if "position" in row else None,
    }


def analytics_query(site: str, start: date, end: date, dimensions: list[str],
                    filters: list[dict] | None = None, row_limit: int = 1000,
                    search_type: str = "web", data_state: str = "final",
                    aggregation: str | None = None) -> list[dict]:
    """Run one searchAnalytics.query call and return its rows."""
    body: dict = {
        "startDate": start.isoformat(),
        "endDate": end.isoformat(),
        "type": search_type,
        "dataState": data_state,
        "rowLimit": row_limit,
    }
    if dimensions:
        body["dimensions"] = dimensions
    if filters:
        body["dimensionFilterGroups"] = [{"groupType": "and", "filters": filters}]
    if aggregation:
        body["aggregationType"] = aggregation
    url = f"{API_BASE}/sites/{site_path(site)}/searchAnalytics/query"
    result = api_request("POST", url, body)
    return result.get("rows", [])


def equals_filter(dimension: str, expression: str) -> dict:
    return {"dimension": dimension, "operator": "equals", "expression": expression}


def cmd_properties(args, config: dict) -> dict:
    result = api_request("GET", f"{API_BASE}/sites")
    entries = [
        {"property": e.get("siteUrl"), "permission_level": e.get("permissionLevel")}
        for e in result.get("siteEntry", [])
    ]
    return envelope("properties", {"properties": entries, "count": len(entries)})


def cmd_performance(args, config: dict) -> dict:
    site = resolve_site(args, config)
    start, end = resolve_period(args)
    data_state = "all" if args.include_fresh else "final"
    totals_rows = analytics_query(site, start, end, [], search_type=args.type,
                                  data_state=data_state)
    query_rows = analytics_query(site, start, end, ["query"], row_limit=args.limit,
                                 search_type=args.type, data_state=data_state)
    page_rows = analytics_query(site, start, end, ["page"], row_limit=args.limit,
                                search_type=args.type, data_state=data_state,
                                aggregation="byPage")
    data = {
        "search_type": args.type,
        "data_state": data_state,
        "summary": metric_row({}, totals_rows[0] if totals_rows else None),
        "top_queries": [
            metric_row({"query": r["keys"][0]}, r) for r in query_rows
        ],
        "top_pages": [
            metric_row({"page": r["keys"][0]}, r) for r in page_rows
        ],
    }
    return envelope("performance", data, site=site, period=(start, end))


def load_target_queries(args, config: dict) -> list[dict]:
    """Collect target queries from flags, a JSON file, or the local config.

    Each entry becomes {"query": str, "page": str | None}. A queries file is
    a JSON list of strings or of {"query": ..., "page": ...} objects.
    """
    raw: list = []
    if args.queries:
        raw = [q.strip() for q in args.queries.split(",") if q.strip()]
    elif args.queries_file:
        with open(args.queries_file, encoding="utf-8") as f:
            raw = json.load(f)
    elif config.get("queries"):
        raw = config["queries"]
    targets = []
    for item in raw:
        if isinstance(item, str):
            targets.append({"query": item, "page": None})
        elif isinstance(item, dict) and item.get("query"):
            targets.append({"query": item["query"], "page": item.get("page")})
    if not targets:
        raise RuntimeError(
            "no target queries. Pass --queries, --queries-file, or set "
            "\"queries\" in config.local.json."
        )
    return targets


def cmd_top10_watch(args, config: dict) -> dict:
    site = resolve_site(args, config)
    start, end = resolve_period(args)
    targets = load_target_queries(args, config)
    results = []
    for target in targets:
        filters = [equals_filter("query", target["query"])]
        if target["page"]:
            filters.append(equals_filter("page", target["page"]))
            rows = analytics_query(site, start, end, ["page"], filters=filters,
                                   row_limit=1)
            row = metric_row({"query": target["query"], "page": target["page"]},
                             rows[0] if rows else None)
            row["has_data"] = bool(rows)
            row["in_top10"] = row["position"] is not None and row["position"] <= 10.0
            results.append(row)
            continue
        rows = analytics_query(site, start, end, ["query"], filters=filters,
                               row_limit=1)
        row = metric_row({"query": target["query"]}, rows[0] if rows else None)
        row["has_data"] = bool(rows)
        row["in_top10"] = row["position"] is not None and row["position"] <= 10.0
        page_rows = analytics_query(site, start, end, ["page"], filters=filters,
                                    row_limit=25, aggregation="byPage")
        if page_rows:
            best = min(page_rows, key=lambda r: r.get("position", float("inf")))
            row["best_page"] = best["keys"][0]
            row["best_page_position"] = round(float(best["position"]), 2)
        else:
            row["best_page"] = None
            row["best_page_position"] = None
        results.append(row)
    results.sort(key=lambda r: (r["position"] is None, r["position"] or 0.0))
    inside = sum(1 for r in results if r["in_top10"])
    data = {
        "targets": results,
        "target_count": len(results),
        "in_top10_count": inside,
    }
    return envelope("top10-watch", data, site=site, period=(start, end))


def period_page_data(site: str, start: date, end: date, url: str,
                     limit: int) -> tuple[dict, list[dict]]:
    filters = [equals_filter("page", url)]
    totals_rows = analytics_query(site, start, end, [], filters=filters, row_limit=1)
    totals = metric_row({}, totals_rows[0] if totals_rows else None)
    query_rows = analytics_query(site, start, end, ["query"], filters=filters,
                                 row_limit=limit)
    queries = [metric_row({"query": r["keys"][0]}, r) for r in query_rows]
    return totals, queries


def delta(current, previous):
    if current is None or previous is None:
        return None
    return round(current - previous, 2)


def cmd_page_check(args, config: dict) -> dict:
    site = resolve_site(args, config)
    start, end = resolve_period(args)
    length = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=length - 1)
    cur_totals, cur_queries = period_page_data(site, start, end, args.url, args.limit)
    prev_totals, prev_queries = period_page_data(site, prev_start, prev_end,
                                                 args.url, args.limit)
    prev_by_query = {q["query"]: q for q in prev_queries}
    merged = []
    for q in cur_queries:
        p = prev_by_query.pop(q["query"], None)
        merged.append({
            **q,
            "previous_clicks": p["clicks"] if p else 0,
            "previous_impressions": p["impressions"] if p else 0,
            "previous_position": p["position"] if p else None,
            "clicks_delta": q["clicks"] - (p["clicks"] if p else 0),
            "impressions_delta": q["impressions"] - (p["impressions"] if p else 0),
            "position_delta": delta(q["position"], p["position"] if p else None),
        })
    for q in prev_by_query.values():
        merged.append({
            **metric_row({"query": q["query"]}, None),
            "previous_clicks": q["clicks"],
            "previous_impressions": q["impressions"],
            "previous_position": q["position"],
            "clicks_delta": -q["clicks"],
            "impressions_delta": -q["impressions"],
            "position_delta": None,
        })
    merged.sort(key=lambda r: r["clicks"], reverse=True)
    data = {
        "page": args.url,
        "current": {"totals": cur_totals, "queries": merged[: args.limit]},
        "previous_period": {
            "start": prev_start.isoformat(),
            "end": prev_end.isoformat(),
            "days": length,
            "totals": prev_totals,
        },
        "totals_delta": {
            "clicks": cur_totals["clicks"] - prev_totals["clicks"],
            "impressions": cur_totals["impressions"] - prev_totals["impressions"],
            "position": delta(cur_totals["position"], prev_totals["position"]),
        },
    }
    return envelope("page-check", data, site=site, period=(start, end))


def cmd_inspect(args, config: dict) -> dict:
    site = resolve_site(args, config)
    body = {
        "inspectionUrl": args.url,
        "siteUrl": site,
        "languageCode": args.language,
    }
    result = api_request("POST", INSPECT_ENDPOINT, body)
    inspection = result.get("inspectionResult", {})
    index_status = inspection.get("indexStatusResult", {})
    data = {
        "url": args.url,
        "verdict": index_status.get("verdict"),
        "coverage_state": index_status.get("coverageState"),
        "indexing_state": index_status.get("indexingState"),
        "robots_txt_state": index_status.get("robotsTxtState"),
        "page_fetch_state": index_status.get("pageFetchState"),
        "last_crawl_time": index_status.get("lastCrawlTime"),
        "crawled_as": index_status.get("crawledAs"),
        "google_canonical": index_status.get("googleCanonical"),
        "user_canonical": index_status.get("userCanonical"),
        "referring_urls": index_status.get("referringUrls", []),
        "mobile_usability_verdict": inspection.get(
            "mobileUsabilityResult", {}).get("verdict"),
        "rich_results_verdict": inspection.get(
            "richResultsResult", {}).get("verdict"),
    }
    return envelope("inspect", data, site=site)


def cmd_sitemaps(args, config: dict) -> dict:
    site = resolve_site(args, config)
    url = f"{API_BASE}/sites/{site_path(site)}/sitemaps"
    result = api_request("GET", url)
    sitemaps = []
    for s in result.get("sitemap", []):
        sitemaps.append({
            "path": s.get("path"),
            "type": s.get("type"),
            "is_pending": s.get("isPending"),
            "is_sitemaps_index": s.get("isSitemapsIndex"),
            "last_submitted": s.get("lastSubmitted"),
            "last_downloaded": s.get("lastDownloaded"),
            "warnings": int(s.get("warnings", 0)),
            "errors": int(s.get("errors", 0)),
            "contents": [
                {
                    "type": c.get("type"),
                    "submitted": int(c.get("submitted", 0)),
                    "indexed": int(c.get("indexed", 0)),
                }
                for c in s.get("contents", [])
            ],
        })
    return envelope("sitemaps", {"sitemaps": sitemaps, "count": len(sitemaps)},
                    site=site)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gsc.py", description="Google Search Console helper (read-only)."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("properties", help="List accessible properties.")

    def period_args(p):
        p.add_argument("--site", help="Property name (or config.local.json).")
        p.add_argument("--days", type=int, default=28,
                       help="Period length in days (default 28).")
        p.add_argument("--start", help="Start date YYYY-MM-DD (overrides --days).")
        p.add_argument("--end", help="End date YYYY-MM-DD (default: 3 days ago).")

    perf = sub.add_parser("performance", help="Period totals and rankings.")
    period_args(perf)
    perf.add_argument("--limit", type=int, default=25,
                      help="Rows per ranking (default 25).")
    perf.add_argument("--type", default="web",
                      help="Search type: web, image, video, news, discover.")
    perf.add_argument("--include-fresh", action="store_true",
                      help="Use dataState=all to include fresh, partial data.")

    watch = sub.add_parser("top10-watch", help="Target query positions.")
    period_args(watch)
    watch.add_argument("--queries", help="Comma-separated target queries.")
    watch.add_argument("--queries-file",
                       help="JSON file with target queries (strings or objects).")

    page = sub.add_parser("page-check", help="One page versus previous period.")
    period_args(page)
    page.add_argument("--url", required=True, help="Full page URL.")
    page.add_argument("--limit", type=int, default=25,
                      help="Query rows to return (default 25).")

    insp = sub.add_parser("inspect", help="URL Inspection API for one URL.")
    insp.add_argument("--url", required=True, help="Full URL to inspect.")
    insp.add_argument("--site", help="Property name (or config.local.json).")
    insp.add_argument("--language", default="ja",
                      help="Language code for the inspection (default ja).")

    maps = sub.add_parser("sitemaps", help="Sitemap state for the property.")
    maps.add_argument("--site", help="Property name (or config.local.json).")
    return parser


COMMANDS = {
    "properties": cmd_properties,
    "performance": cmd_performance,
    "top10-watch": cmd_top10_watch,
    "page-check": cmd_page_check,
    "inspect": cmd_inspect,
    "sitemaps": cmd_sitemaps,
}


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    args = build_parser().parse_args(argv[1:])
    config = load_config()
    _CONFIG.update(config)
    start = time.time()
    result = COMMANDS[args.command](args, config)
    result["elapsed_seconds"] = round(time.time() - start, 3)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
