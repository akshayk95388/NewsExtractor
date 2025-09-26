import feedparser
import requests
from newspaper import Article
from urllib.parse import urljoin, urlparse
import time
from playwright.sync_api import sync_playwright

# --- Configuration ---
RSS_FEEDS = [
    "https://news.google.com/rss?hl=en-IN&gl=IN&ceid=IN:en",  # Top stories India
    "https://news.google.com/rss/headlines/section/topic/WORLD?hl=en-IN&gl=IN&ceid=IN:en",  # World news
]

ARTICLE_LIMIT_PER_FEED = 2  # limit for testing
REQUEST_DELAY = 2           # seconds between requests to avoid hitting Google too fast

# --- Helper function to resolve Google News redirect to publisher URL ---
def get_publisher_url(google_url):
    try:
        # Follow redirects using HEAD first
        response = requests.head(google_url, allow_redirects=True, timeout=10)
        return response.url
    except:
        return google_url  # fallback to Google URL if request fails

# --- Function to fetch full article text ---
def fetch_article_text(url, title):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)  # False for debugging
        page = browser.new_page()
        page.goto(url)
        page.wait_for_timeout(1000)

        # Get all paragraphs using .locator
        paragraphs = page.locator("p").all_inner_texts()
        single_paragraph = " ".join(paragraphs)  # Combine into one paragraph

        # Use .locator to get the meta tag and extract content
        # meta_og_url = page.locator("meta[property='og:url']")
        # original_url = meta_og_url.get_attribute("content")
        return title, single_paragraph

# --- Main pipeline ---
def fetch_news_from_rss():
    all_articles = []

    for rss_url in RSS_FEEDS:
        print(f"\nFetching feed: {rss_url}")
        feed = feedparser.parse(rss_url)

        for entry in feed.entries[:ARTICLE_LIMIT_PER_FEED]:
            title = entry.title
            google_link = entry.link

            # Resolve the real publisher URL
            publisher_url = get_publisher_url(google_link)
            print(f"Resolved URL: {publisher_url}")

            # Fetch full article text
            article_title, article_text = fetch_article_text(publisher_url, title)
            if article_text:
                # Simple summary: first 3 sentences
                summary = '. '.join(article_text.split('.')[:3]) + '.'
                all_articles.append({
                    "feed_title": title,
                    "publisher_url": publisher_url,
                    "article_title": article_title,
                    "summary": summary,
                    "article_text": article_text,
                })

            time.sleep(REQUEST_DELAY)  # avoid hitting servers too fast
    print(f"Total articles fetched: {len(all_articles)}")
    print(all_articles)
    return all_articles

# --- Run the pipeline ---
if __name__ == "__main__":
    news_articles = fetch_news_from_rss()
    for idx, art in enumerate(news_articles, 1):
        print(f"\n--- Article {idx} ---")
        print("Feed title:", art["feed_title"])
        print("Article title:", art["article_title"])
        print("Publisher URL:", art["publisher_url"])
        print("Summary:", art["summary"])
