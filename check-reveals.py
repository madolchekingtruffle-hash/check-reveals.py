import json
import os
import re
import time
import urllib.parse
import requests

WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
FORCE_TEST = os.environ.get("FORCE_TEST", "false").lower() == "true"
WIKI_HOST = "cardfight" + ".fandom.com"
API_URL = f"https://{WIKI_HOST}/api.php"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": f"https://{WIKI_HOST}/"
}
STATE_FILE = "seen_cards.json"

NATION_COLORS = {
    "Dragon Empire": 15158332,      # Red
    "Dark States": 10181046,        # Purple
    "Brandt Gate": 3447003,         # Blue
    "Keter Sanctuary": 15844367,    # Gold
    "Stoicheia": 3066993,           # Green
    "Lyrical Monasterio": 15277667  # Pink
}

SKIP_PREFIXES = (
    "Card Gallery:", "Card Trivia:", "Card Rulings:", "Card Lore:",
    "DZ ", "VL ", "D ", "V ", "G ", "BT", "EB", "TD", "SS", "PR/"
)

def fetch_json(params):
    res = requests.get(API_URL, params=params, headers=HEADERS, timeout=20)
    if res.status_code != 200 or not res.text.strip().startswith("{"):
        raise RuntimeError(
            f"Wiki API blocked or returned non-JSON (HTTP {res.status_code}): {res.text[:200]}"
        )
    return res.json()

def load_seen():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return set(data)
        except json.JSONDecodeError:
            pass
    return set()

def save_seen(seen_ids):
    with open(STATE_FILE, "w") as f:
        json.dump(sorted(list(seen_ids)), f)

def get_recent_new_pages():
    params = {
        "action": "query",
        "list": "recentchanges",
        "rctype": "new",
        "rcnamespace": 0,
        "rclimit": 50,
        "format": "json"
    }
    data = fetch_json(params)
    return data.get("query", {}).get("recentchanges", [])

def get_card_details(page_id):
    params = {
        "action": "query",
        "pageids": page_id,
        "prop": "revisions|pageimages",
        "rvprop": "content",
        "rvslots": "main",
        "pithumbsize": 600,
        "format": "json"
    }
    data = fetch_json(params)
    page = data.get("query", {}).get("pages", {}).get(str(page_id), {})

    wikitext = (
        page.get("revisions", [{}])[0]
        .get("slots", {})
        .get("main", {})
        .get("*", "")
    )
    image_url = page.get("thumbnail", {}).get("source")
    return wikitext, image_url

def extract_field(wikitext, field_name):
    match = re.search(rf"\|\s*{field_name}\s*=\s*(.+)", wikitext, re.IGNORECASE)
    if not match:
        return ""
    val = match.group(1).strip()
    val = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]", r"\1", val)
    return val

def is_current_standard_card(title, wikitext):
    if title.startswith(SKIP_PREFIXES):
        return False
    if "#REDIRECT" in wikitext.upper():
        return False

    # Must look like a card page (has grade, power, skill, effect, nation, or card template)
    has_card_stats = bool(re.search(r"\|\s*(?:grade|power|skill|effect|nation|sets)\s*=", wikitext, re.IGNORECASE))
    if not has_card_stats:
        return False

    # Exclude old V/G/Original clan-only cards that lack a Nation
    clan = extract_field(wikitext, "clan")
    nation = extract_field(wikitext, "nation")
    if clan and not nation:
        return False

    return True

def post_to_discord(title, wikitext, image_url):
    encoded_title = urllib.parse.quote(title.replace(" ", "_"))
    page_url = f"https://{WIKI_HOST}/wiki/{encoded_title}"

    nation = extract_field(wikitext, "nation") or "Unknown"
    grade = extract_field(wikitext, "grade") or "-"
    power = extract_field(wikitext, "power") or "-"
    card_set = extract_field(wikitext, "sets") or "New Reveal"

    embed = {
        "title": f"New Reveal: {title}",
        "url": page_url,
        "color": NATION_COLORS.get(nation, 15158332),
        "fields": [
            {"name": "Nation", "value": nation, "inline": True},
            {"name": "Grade / Power", "value": f"G{grade} / {power}", "inline": True},
            {"name": "Set", "value": card_set, "inline": True},
        ]
    }
    if image_url:
        embed["image"] = {"url": image_url}

    post_res = requests.post(
        WEBHOOK_URL,
        json={"username": "Vanguard Reveal Tracker", "embeds": [embed]},
        timeout=15
    )
    post_res.raise_for_status()

def main():
    if not WEBHOOK_URL:
        raise ValueError("DISCORD_WEBHOOK_URL secret is missing or empty!")

    seen_ids = load_seen()
    new_pages = get_recent_new_pages()
    print(f"Fetched {len(new_pages)} recent pages. Loaded {len(seen_ids)} seen IDs. Force test: {FORCE_TEST}")

    if FORCE_TEST:
        # Look for Red Hood Princess, Maisie first if present, otherwise latest 3 cards
        target_items = [item for item in new_pages if "Maisie" in item["title"]]
        if not target_items:
            target_items = new_pages

        posted = 0
        for item in target_items:
            title = item["title"]
            wikitext, image_url = get_card_details(item["pageid"])
            if is_current_standard_card(title, wikitext):
                print(f"Test posting: {title}")
                post_to_discord(title, wikitext, image_url)
                posted += 1
                time.sleep(0.5)
                if posted >= 3:
                    break
        print(f"Force test complete. Posted {posted} cards.")
        return

    if not seen_ids:
        for item in new_pages:
            seen_ids.add(item["pageid"])
        save_seen(seen_ids)
        print("Initialized seen_cards.json with existing pages.")
        return

    updated = False
    posted_count = 0
    for item in reversed(new_pages):
        page_id = item["pageid"]
        title = item["title"]
        if page_id in seen_ids:
            continue

        seen_ids.add(page_id)
        updated = True

        wikitext, image_url = get_card_details(page_id)
        if not is_current_standard_card(title, wikitext):
            print(f"Skipped: {title}")
            continue

        print(f"Posting Standard card: {title}")
        post_to_discord(title, wikitext, image_url)
        posted_count += 1
        time.sleep(0.5)

    if updated:
        save_seen(seen_ids)
        print(f"Done. Posted {posted_count} cards and updated seen_cards.json.")
    else:
        print("No unseen pages found.")

if __name__ == "__main__":
    main()
