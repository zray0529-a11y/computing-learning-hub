#!/usr/bin/env python3
"""Read AIHOT solely for discovery; emit source links, not aggregator content."""
import gzip
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://aihot.news/api/v1/items?mode=selected&window=7d&limit=30"
TERMS = ("agent", "agents", "claude", "anthropic", "deepseek", "mcp",
         "openai", "codex", "gemini", "qwen", "workflow", "computer use",
         "multi-agent", "智能体", "数字员工", "工具调用", "tool use",
         "eval", "benchmark", "自动化", "企业应用", "商业化", "data licensing")


def safe_url(value):
    if not isinstance(value, str) or len(value) > 2048:
        return None
    try:
        p = urllib.parse.urlsplit(value)
        if p.scheme != "https" or not p.hostname or p.username or p.password:
            return None
        if p.hostname == "localhost" or p.hostname.endswith(".local"):
            return None
        return value
    except ValueError:
        return None


def safe_date(value):
    if isinstance(value, str) and len(value) >= 10 and value[:4].isdigit() and value[4] == "-":
        return value[:10]
    return "unknown"


def discover(payload, limit=10):
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
        raise ValueError("Unexpected AIHOT JSON schema")
    seen, found = set(), []
    for item in payload["items"]:
        if not isinstance(item, dict) or not isinstance(item.get("links"), dict):
            continue
        original, aihot = safe_url(item["links"].get("original")), safe_url(item["links"].get("aihot"))
        if (not original or not aihot or original in seen
                or urllib.parse.urlsplit(aihot).hostname != "aihot.news"):
            continue
        # Untrusted title is used only for classification, never printed.
        title = item.get("title") if isinstance(item.get("title"), str) else ""
        lowered = title.lower()
        # Financial headlines and popularity alone do not qualify as Agent progress.
        if any(term in (lowered + " " + original.lower()) for term in ("ipo", "stock price", "share price", "revenue forecast",
                                              "fundraising", "valuation", "融资", "股价", "上市估值")):
            continue
        if not any(term in lowered for term in TERMS):
            continue
        seen.add(original)
        found.append({"original": original, "aihot": aihot,
                      "publishedAt": safe_date(item.get("publishedAt")),
                      "discoveredAt": safe_date(item.get("discoveredAt"))})
        if len(found) >= limit:
            break
    return found


def main():
    req = urllib.request.Request(
        API, headers={"User-Agent": "aihot-api/2.0.0",
                      "Accept": "application/json", "Accept-Encoding": "gzip"})
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            body = resp.read(2_000_001)
            if len(body) > 2_000_000:
                raise ValueError("API response too large")
            if resp.headers.get("Content-Encoding", "").lower() == "gzip":
                body = gzip.decompress(body)
            payload = json.loads(body)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"AIHOT HTTP {exc.code}; Retry-After={exc.headers.get('Retry-After', 'not provided')}") from None
    leads = discover(payload)
    print(f"AIHOT_DISCOVERY_OK items_seen={len(payload['items'])} candidates={len(leads)}")
    for lead in leads:
        print("AIHOT_LEAD " + json.dumps(lead, ensure_ascii=False, separators=(",", ":")))
    print("AIHOT_DISCOVERY_END")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("AIHOT_DISCOVERY_ERROR " + str(exc), file=sys.stderr)
        sys.exit(1)
