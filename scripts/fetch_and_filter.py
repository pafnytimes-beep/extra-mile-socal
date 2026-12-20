import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone
from html import unescape
import feedparser
import requests

CF_ACCOUNT_ID = os.environ["CLOUDFLARE_ACCOUNT_ID"]
CF_API_TOKEN = os.environ["CLOUDFLARE_API_TOKEN"]
MODEL = "@cf/ibm-granite/granite-4.0-h-micro"
HEADERS = {"User-Agent": "ExtraMileSoCal/1.0 (+https://github.com)"}

FEEDS_PATH = "data/feeds.json"
CITIES_PATH = "data/cities.json"
BLOCKED_PATH = "data/blocked_urls.txt"
SEEN_PATH = "data/seen_ids.json"
STORIES_PATH = "public/data/stories.json"

BLOCKLIST = [
    r"\bobituary\b", r"\bobituaries\b", r"\bhomicide\b", r"\bmurder\b",
    r"\bsentenced\b", r"\bindicted\b", r"\bfatal crash\b", r"\bfatal collision\b",
    r"\bstabbing\b", r"\bshooting\b", r"\barrested\b", r"\bpleads guilty\b",
    r"\bdeath investigation\b", r"\bhit-and-run\b", r"\bfound dead\b"
]
BLOCK_REGEX = re.compile("|".join(BLOCKLIST), re.IGNORECASE)
ALLOWED_CATEGORIES = {"neighbor", "school", "environment", "frontline"}


def clean_text(raw):
    text = re.sub(r"<[^>]+>", " ", raw or "")
    return re.sub(r"\s+", " ", unescape(text)).strip()


def make_id(url, title):
    return hashlib.sha256(f"{url}|{title}".encode()).hexdigest()[:16]


def load_blocked_urls():
    if not os.path.exists(BLOCKED_PATH):
        return set()
    with open(BLOCKED_PATH, "r", encoding="utf-8") as f:
        return {
            line.strip() for line in f
            if line.strip() and not line.strip().startswith("#")
        }


def match_city(text, cities):
    for city_name, coords in cities.items():
        if re.search(rf"\b{re.escape(city_name)}\b", text, re.IGNORECASE):
            return city_name, coords[0], coords[1], "city"
    return None


def classify_story(title, summary):
    endpoint = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/v1/chat/completions"
    system_prompt = (
        "You curate uplifting Southern California community news for 'The Extra Mile'.\n"
        "Respond ONLY with valid JSON:\n"
        '{"is_good_news": boolean, "category": "neighbor"|"school"|"environment"|"frontline", "is_copyable_action": boolean}\n'
        "Editorial Rules:\n"
        "1. is_good_news=true ONLY for genuine uplifting human/community stories—including neighbors helping each other recover after disasters or hardships.\n"
        "2. is_good_news=false for: crime, lawsuits, partisan politics, routine city/county press releases, generic budget/grant approvals, ribbon cuttings, pro sports scores, and celebrity news.\n"
        "3. is_copyable_action=true ONLY when everyday people ('normal Joes') do something a regular resident could copy locally (volunteering, tutoring, park cleanups, mutual aid, food drives, community gardens). Set false for big institutional/government actions or rare extraordinary rescues.\n"
        "4. category: neighbor (community/volunteers/housing/arts), school (students/teachers/libraries), environment (parks/trees/wildlife/water), frontline (nurses/firefighters/civic helpers)."
    )
    user_prompt = f"Headline: {title}\nSummary: {summary[:320]}"

    resp = requests.post(
        endpoint,
        headers={"Authorization": f"Bearer {CF_API_TOKEN}"},
        json={
            "model": MODEL,
            "temperature": 0,
            "max_tokens": 120,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        },
        timeout=25,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    match = re.search(r"\{.*\}", content, re.DOTALL)
    if not match:
        return None
    data = json.loads(match.group(0))
    if not isinstance(data.get("is_good_news"), bool):
        return None
    if data.get("category") not in ALLOWED_CATEGORIES:
        data["category"] = "neighbor"
    data["is_copyable_action"] = bool(data.get("is_copyable_action", False))
    return data


def main():
    with open(FEEDS_PATH, "r", encoding="utf-8") as f:
        feeds = json.load(f)
    with open(CITIES_PATH, "r", encoding="utf-8") as f:
        cities = json.load(f)

    blocked_urls = load_blocked_urls()

    existing_stories = []
    if os.path.exists(STORIES_PATH):
        with open(STORIES_PATH, "r", encoding="utf-8") as f:
            existing_stories = json.load(f).get("stories", [])

    seen_ids = set()
    if os.path.exists(SEEN_PATH):
        with open(SEEN_PATH, "r", encoding="utf-8") as f:
            seen_ids = set(json.load(f))

    new_stories = []
    for feed in feeds:
        try:
            r = requests.get(feed["rss_url"], headers=HEADERS, timeout=15)
            r.raise_for_status()
            parsed = feedparser.parse(r.content)
        except Exception as e:
            print(f"Skipping {feed['outlet']}: {e}")
            continue

        for entry in parsed.entries[:15]:
            title = clean_text(entry.get("title", ""))
            url = entry.get("link", "").strip()
            summary = clean_text(entry.get("summary", ""))
            if not title or not url or url in blocked_urls:
                continue

            story_id = make_id(url, title)
            if story_id in seen_ids:
                continue
            seen_ids.add(story_id)

            if BLOCK_REGEX.search(f"{title} {summary}"):
                continue

            try:
                verdict = classify_story(title, summary)
            except Exception as e:
                print(f"AI error on '{title}': {e}")
                continue

            if not verdict or not verdict["is_good_news"]:
                continue

            # Option C location pinning
            city_hit = match_city(f"{title} {summary}", cities)
            if city_hit:
                city_label, lat, lng, pin_type = city_hit
            else:
                city_label = feed["city"]
                lat, lng = feed["lat"], feed["lng"]
                pin_type = feed.get("scope", "local")

            pub_parsed = entry.get("published_parsed")
            pub_dt = (
                datetime(*pub_parsed[:6], tzinfo=timezone.utc)
                if pub_parsed else datetime.now(timezone.utc)
            )

            new_stories.append({
                "id": story_id,
                "title": title,
                "url": url,
                "outlet": feed["outlet"],
                "city": city_label,
                "subregion": feed["subregion"],
                "lat": lat,
                "lng": lng,
                "pin_type": pin_type,
                "access": feed.get("access", "free"),
                "category": verdict["category"],
                "is_copyable_action": verdict["is_copyable_action"],
                "published_at": pub_dt.isoformat(),
            })

    cutoff = datetime.now(timezone.utc) - timedelta(days=21)
    by_url = {}
    for s in existing_stories + new_stories:
        if s["url"] in blocked_urls:
            continue
        try:
            if datetime.fromisoformat(s["published_at"]) >= cutoff:
                by_url[s["url"]] = s
        except ValueError:
            continue

    final_stories = sorted(
        by_url.values(),
        key=lambda s: (not s["is_copyable_action"], s["published_at"]),
        reverse=False,
    )
    # Sort copyable first, then newest date descending
    final_stories.sort(key=lambda s: s["published_at"], reverse=True)
    final_stories.sort(key=lambda s: s["is_copyable_action"], reverse=True)

    with open(STORIES_PATH, "w", encoding="utf-8") as f:
        json.dump(
            {"updated_at": datetime.now(timezone.utc).isoformat(), "stories": final_stories},
            f,
            indent=2,
        )

    with open(SEEN_PATH, "w", encoding="utf-8") as f:
        json.dump(list(seen_ids)[-2000:], f)

    print(f"Added {len(new_stories)} new stories. Active total: {len(final_stories)}.")


if __name__ == "__main__":
    main()