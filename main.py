import os
import json
import time
import html
import requests
import feedparser
from bs4 import BeautifulSoup

SEEN_FILE = "seen_ids.json"
MAX_ENTRIES_PER_RUN = 10

# Custom TED Europa RSS feed (expand this list later with other regional feeds)
RSS_FEEDS = [
    "https://ted.europa.eu/en/custom-rss/-/custom-rss/generate?query=%28classification-cpv+IN+%2835311000+35311100+35311200+35311300+35311400%29+OR+%28classification-cpv+IN+%2835111000+35111510+44511000+39298900%29+AND+FT+%7E+%28sword*+OR+sabre*+OR+saber*+OR+cutlass*+OR+bayonet*+OR+scabbard*+OR+%22fire+axe%22+OR+%22fireman+axe%22+OR+%22crash+axe%22+OR+%22ceremonial+shield%22+OR+%22presentation+shield%22%29%29%29+AND+notice-type+IN+%28cn-standard+cn-social+pin-cfc-standard%29+SORT+BY+publication-number+DESC&title=Ceremonial+Swords+and+Fire+Axes&description=%28classification-cpv+IN+%2835311000+35311100+35311200+35311300+3531&fields=publication-date%2C+deadline-receipt-request%2C+notice-type&language=EN&scope=ACTIVE&limit=50&onlyLatestVersions=false",
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
}


def load_seen_ids():
    try:
        with open(SEEN_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


def save_seen_ids(seen_ids):
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(list(seen_ids)[-500:], f, indent=2)


def clean_html(raw_html):
    if not raw_html:
        return ""
    soup = BeautifulSoup(raw_html, "html.parser")
    return soup.get_text(separator=" ", strip=True)


def fetch_feed(url):
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        return feedparser.parse(resp.content)
    except Exception as e:
        print(f"Failed to fetch feed {url}: {e}")
        return None


def build_tender_card(entry):
    raw_title = entry.get("title", "Untitled Tender").strip()
    raw_link = entry.get("link", "").strip()
    raw_published = entry.get("published", "Not specified").strip()
    raw_summary = clean_html(entry.get("summary", entry.get("description", "")))

    if len(raw_summary) > 350:
        raw_summary = raw_summary[:347] + "..."

    safe_title = html.escape(raw_title)
    safe_link = html.escape(raw_link)
    safe_published = html.escape(raw_published)
    safe_summary = html.escape(raw_summary) if raw_summary else "No additional description provided."

    return (
        f"⚔️ <b>New International Tender (EU TED)</b>\n\n"
        f"📋 <b>Notice:</b> {safe_title}\n"
        f"📅 <b>Published:</b> {safe_published}\n"
        f"📝 <b>Details:</b> {safe_summary}\n\n"
        f"🔗 <a href=\"{safe_link}\">View Official Notice on TED</a>"
    )


def send_telegram_message(bot_token, chat_id, text):
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    try:
        resp = requests.post(url, json=payload, timeout=12)
        if resp.status_code != 200:
            print(f"Telegram API error ({resp.status_code}): {resp.text}")
        return resp.status_code == 200
    except Exception as e:
        print(f"Network error dispatching to Telegram: {e}")
        return False


def main():
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")

    if not all([bot_token, chat_id]):
        print("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID. Exiting.")
        return

    seen_ids = load_seen_ids()
    new_seen_ids = set(seen_ids)
    processed_count = 0

    for feed_url in RSS_FEEDS:
        print(f"Fetching feed: {feed_url}")
        feed = fetch_feed(feed_url)
        if not feed or not feed.entries:
            print("No entries returned from feed.")
            continue

        print(f"Found {len(feed.entries)} total entries in feed.")
        for entry in feed.entries:
            entry_id = entry.get("id") or entry.get("guid") or entry.get("link", "")
            if not entry_id or entry_id in seen_ids:
                continue

            title = entry.get("title", "")
            print(f"Dispatching tender: {title[:65]}...")
            card = build_tender_card(entry)

            if send_telegram_message(bot_token, chat_id, card):
                print(f"Posted: {title[:50]}")
                new_seen_ids.add(entry_id)
                processed_count += 1
                time.sleep(1.5)
            else:
                print(f"Failed to post: {title[:50]}. Will retry on next run.")

            if processed_count >= MAX_ENTRIES_PER_RUN:
                break

        if processed_count >= MAX_ENTRIES_PER_RUN:
            break

    save_seen_ids(new_seen_ids)
    print(f"Run complete. Posted {processed_count} new tenders.")


if __name__ == "__main__":
    main()
