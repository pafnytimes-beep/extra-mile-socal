import json
import feedparser
import requests

HEADERS = {"User-Agent": "ExtraMileSoCal/1.0 (+https://github.com)"}

with open("data/feeds.json", "r", encoding="utf-8") as f:
    feeds = json.load(f)

for feed in feeds:
    url = feed["rss_url"]
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        parsed = feedparser.parse(r.content)
        count = len(parsed.entries)
        status = "OK" if r.status_code == 200 and count > 0 else "WARN"
        print(f"[{status}] {feed['outlet']} ({r.status_code}, {count} items) -> {url}")
    except Exception as e:
        print(f"[FAIL] {feed['outlet']} -> {e}")