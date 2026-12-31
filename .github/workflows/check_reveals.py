import json
import os
import time
import urllib.parse
import requests

WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
API_URL = "https://fandom.com"
HEADERS = {"User-Agent": "VanguardRevealWebhook/1.0 (GitHub Actions)"}
STATE_FILE = "seen_cards.json"

def load_seen():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return set(json.load(f))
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
        "rclimit": 15,
        "format": "json"
    }
    res = requests.get(API_URL, params=params, headers=HEADERS, timeout=15)
    res.raise_for_status()
    return res.json().get("query", {}).get("recentchanges", [])

def get_card_details(page_id):
    params = {
        "action": "query",
        "pageids": page_id,
        "prop": "revisions|pageimages",
        "rvprop": "content",
        "rvslots": "main",
        "pithumbsize": 500,
        "format": "json"
    }
    res = requests.get(API_URL, params=params, headers=HEADERS, timeout=15)
    res.raise_for_status()
    page = res.json().get("query", {}).get("pages", {}).get(str(page_id), {})

    wikitext = (
        page.get("revisions", [{}])[0]
        .get("slots", {})
        .get("main", {})
        .get("*", "")
    )
    image_url = page.get("thumbnail", {}).get("source")
    return wikitext, image_url

def main():
    if not WEBHOOK_URL:
        raise ValueError("DISCORD_WEBHOOK_URL secret is missing or empty!")

    seen_ids = load_seen()
    new_pages = get_recent_new_pages()

    if not seen_ids:
        for item in new_pages:
            seen_ids.add(item["pageid"])
        save_seen(seen_ids)
        print("Initialized seen_cards.json with existing pages.")
        return

    updated = False
    for item in reversed(new_pages):
        page_id = item["pageid"]
        if page_id in seen_ids:
            continue

        seen_ids.add(page_id)
        updated = True

        wikitext, image_url = get_card_details(page_id)
        if "{{Card" not in wikitext:
            continue

        title = item["title"]
        encoded_title = urllib.parse.quote(title.replace(" ", "_"))
        page_url = f"https://fandom.com{encoded_title}"

        embed = {
            "title": f"New Card Reveal: {title}",
            "url": page_url,
            "color": 15158332
        }
        if image_url:
            embed["image"] = {"url": image_url}

        post_res = requests.post(
            WEBHOOK_URL,
            json={"username": "Vanguard Wiki Tracker", "embeds": [embed]},
            timeout=15
        )
        post_res.raise_for_status()
        time.sleep(0.5)

    if updated:
        save_seen(seen_ids)
        print("Updated seen_cards.json.")
    else:
        print("No new pages found.")

if __name__ == "__main__":
    main()
