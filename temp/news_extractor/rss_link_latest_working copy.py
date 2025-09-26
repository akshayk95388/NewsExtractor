import feedparser
import requests
from newspaper import Article
from urllib.parse import urljoin, urlparse
import time
import json
from datetime import datetime
from playwright.sync_api import sync_playwright

# --- Configuration ---
RSS_FEEDS = [
    "https://news.google.com/rss?hl=en-IN&gl=IN&ceid=IN:en",  # Top stories India
    # "https://news.google.com/rss/headlines/section/topic/WORLD?hl=en-IN&gl=IN&ceid=IN:en",  # World news
]

ARTICLE_LIMIT_PER_FEED = 10 # limit for testing
REQUEST_DELAY = 2           # seconds between requests to avoid hitting Google too fast

# --- Helper function to resolve Google News redirect to publisher URL ---
def get_publisher_url(google_url):
    try:
        # Follow redirects using HEAD first
        response = requests.head(google_url, allow_redirects=True, timeout=10)
        return response.url
    except:
        return google_url  # fallback to Google URL if request fails

# --- Function to verify image URL ---
def verify_image_url(url):
    """Verify if URL actually points to a valid image"""
    try:
        response = requests.head(url, timeout=5)
        content_type = response.headers.get('content-type', '').lower()
        return 'image' in content_type
    except:
        return False

# --- Function to fetch first image from article ---
def get_first_image(page, base_url):
    """Extract and verify the first valid image from the article page"""
    try:
        # First try meta tags (usually contain the main article image)
        meta_selectors = [
            'meta[property="og:image"]',
            'meta[name="twitter:image"]',
            'meta[property="og:image:url"]',
            'meta[name="twitter:image:src"]'
        ]

        meta_tags = page.locator(meta_selectors)
        
        for selector in meta_selectors:
            meta = page.locator(selector).first
            if meta:
                src = meta.get_attribute('content')
                if src:
                    # Skip Google cached images
                    if 'googleusercontent.com' in src.lower():
                        continue
                        
                    # Convert to absolute URL if needed
                    if src.startswith('//'):
                        src = 'https:' + src
                    elif not src.startswith('http'):
                        src = urljoin(base_url, src)
                        
                    # Verify it's an actual image file
                    if any(src.lower().endswith(ext) for ext in ['.jpg', '.jpeg', '.png', '.webp']):
                        print(f"✅ Found valid meta image: {src}")
                        return src
        
        # If no meta image, try article images
        image_selectors = [
            'article img[src*="/"]',  # Images in article with proper paths
            '.article-content img[src*="/"]',
            '.story-content img[src*="/"]',
            'main img[src*="/"]'
        ]
        
        for selector in image_selectors:
            images = page.query_selector_all(selector)
            for img in images:
                src = img.get_attribute('src') or img.get_attribute('data-src')
                if not src:
                    continue
                    
                # Skip Google cached images
                if 'googleusercontent.com' in src.lower():
                    continue
                    
                # Convert to absolute URL
                if src.startswith('//'):
                    src = 'https:' + src
                elif not src.startswith('http'):
                    src = urljoin(base_url, src)
                
                # Skip small images and icons
                width = img.get_attribute('width')
                height = img.get_attribute('height')
                if width and height:
                    try:
                        if int(width) < 300 or int(height) < 200:
                            continue
                    except:
                        pass
                
                # Skip icons, logos, and other unwanted images
                skip_patterns = ['icon', 'logo', 'avatar', 'thumb', 'button', 'advertisement']
                if any(pattern in src.lower() for pattern in skip_patterns):
                    continue
                
                # Verify it's an actual image file
                if any(src.lower().endswith(ext) for ext in ['.jpg', '.jpeg', '.png', '.webp']):
                    print(f"✅ Found valid article image: {src}")
                    return src
        
        print("❌ No valid article images found")
        return None
        
    except Exception as e:
        print(f"Error fetching image: {e}")
        return None

# --- Function to fetch full article text and image ---
def fetch_article_content(url, title):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)  # Changed to headless=True for faster execution
        page = browser.new_page()
        
        try:
            page.goto(url, timeout=30000)
            page.wait_for_timeout(2000)
            
            # Get the first image
            first_image = get_first_image(page, url)
            
            # Get all paragraphs for fallback
            paragraphs = page.locator("p").all_inner_texts()
            single_paragraph = " ".join(paragraphs)  # Combine into one paragraph

            browser.close()
            
            return title, single_paragraph, first_image
                
        except Exception as e:
            print(f"Failed to fetch article from {url}: {e}")
            browser.close()
            return title, "", None

# --- Function to save results to JSON ---
def save_to_json(articles, filename=None):
    """Save articles to JSON file with timestamp"""
    if filename is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"news_articles_{timestamp}.json"
    
    # Add metadata
    data = {
        "extraction_date": datetime.now().isoformat(),
        "total_articles": len(articles),
        "sources": RSS_FEEDS,
        "articles": articles
    }
    
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
        print(f"\nResults saved to: {filename}")
        return filename
    except Exception as e:
        print(f"Error saving to JSON: {e}")
        return None

# --- Main pipeline ---
def fetch_news_from_rss():
    all_articles = []

    for rss_url in RSS_FEEDS:
        print(f"\nFetching feed: {rss_url}")
        feed = feedparser.parse(rss_url)

        for entry in feed.entries[:ARTICLE_LIMIT_PER_FEED]:
            title = entry.title
            google_link = entry.link
            published_date = getattr(entry, 'published', '')

            # Resolve the real publisher URL
            publisher_url = get_publisher_url(google_link)
            print(f"Processing: {title}")
            print(f"Resolved URL: {publisher_url}")

            # Fetch full article content and image
            article_title, article_text, article_image = fetch_article_content(publisher_url, title)
            
            if article_text:
                # Simple summary: first 3 sentences
                sentences = article_text.split('.')
                summary = '. '.join([s.strip() for s in sentences[:3] if s.strip()]) + '.'
                
                article_data = {
                    "feed_title": title,
                    "publisher_url": publisher_url,
                    "google_link": google_link,
                    "article_title": article_title,
                    "summary": summary,
                    "article_text": article_text,
                    "first_image": article_image,
                    "published_date": published_date,
                    "extraction_time": datetime.now().isoformat()
                }
                
                all_articles.append(article_data)
                print(f"✓ Article processed. Image found: {'Yes' if article_image else 'No'}")
            else:
                print("✗ Failed to extract article text")

            time.sleep(REQUEST_DELAY)  # avoid hitting servers too fast
            
    print(f"\nTotal articles fetched: {len(all_articles)}")
    return all_articles

# --- Run the pipeline ---
if __name__ == "__main__":
    print("Starting news extraction...")
    news_articles = fetch_news_from_rss()
    
    # Save to JSON
    json_filename = save_to_json(news_articles)
    
    # Display summary
    print(f"\n=== EXTRACTION SUMMARY ===")
    print(f"Total articles: {len(news_articles)}")
    print(f"Articles with images: {sum(1 for art in news_articles if art.get('first_image'))}")
    print(f"Saved to: {json_filename}")
    
    # Display articles
    for idx, art in enumerate(news_articles, 1):
        print(f"\n--- Article {idx} ---")
        print("Article title:", art["article_title"])
        print("Publisher URL:", art["publisher_url"])
        print("First Image:", art["first_image"] or "No image found")
        print("Summary:", art["summary"][:100] + "..." if len(art["summary"]) > 100 else art["summary"])
