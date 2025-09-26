import feedparser
import requests
from newspaper import Article
from urllib.parse import urljoin, urlparse, unquote
import time
import json
from datetime import datetime
from playwright.sync_api import sync_playwright


class NewsExtractorConfig:
    """Configuration class for news extraction settings"""
    
    RSS_FEEDS = [
        "https://news.google.com/rss?hl=en-IN&gl=IN&ceid=IN:en",  # Top stories India
        # "https://news.google.com/rss/headlines/section/topic/WORLD?hl=en-IN&gl=IN&ceid=IN:en",  # World news
    ]
    
    ARTICLE_LIMIT_PER_FEED = 10  # limit for testing
    REQUEST_DELAY = 2            # seconds between requests to avoid hitting Google too fast
    IMAGE_EXTENSIONS = ['.jpg', '.jpeg', '.png', '.webp', '.gif']
    
    META_SELECTORS = [
        'meta[property="og:image"]',
        'meta[name="twitter:image"]',
        'meta[property="og:image:url"]',
        'meta[name="twitter:image:src"]'
    ]
    
    IMAGE_SELECTORS = [
        'article img[src*="/"]',
        '.article-content img[src*="/"]',
        '.story-content img[src*="/"]',
        'main img[src*="/"]'
    ]

class URLHelper:
    """Helper class for URL operations"""
    
    @staticmethod
    def get_publisher_url(google_url):
        """Resolve Google News redirect to publisher URL"""
        try:
            response = requests.head(google_url, allow_redirects=True, timeout=10)
            return response.url
        except:
            return google_url  # fallback to Google URL if request fails

    @staticmethod
    def verify_image_url(url):
        """Verify if URL actually points to a valid image"""
        try:
            response = requests.head(url, timeout=5)
            content_type = response.headers.get('content-type', '').lower()
            return 'image' in content_type
        except:
            return False

    @staticmethod
    def has_image_extension(url):
        """Check if URL has a valid image extension"""
        path = unquote(urlparse(url).path)
        return any(path.lower().endswith(ext) for ext in NewsExtractorConfig.IMAGE_EXTENSIONS)

class ImageExtractor:
    """Class responsible for extracting images from web pages"""
    
    def __init__(self, config):
        self.config = config
        
    def get_first_image(self, page, base_url):
        """Extract and verify the first valid image from the article page"""
        try:
            # First try meta tags (usually contain the main article image)
            meta_selector_str = ','.join(self.config.META_SELECTORS)
            meta_tags = page.locator(meta_selector_str)
            
            count = meta_tags.count()
            for i in range(count):
                meta = meta_tags.nth(i)
                src = meta.get_attribute('content')
                if not src:
                    continue
                    
                src = self._process_image_url(src, base_url)
                if src and URLHelper.has_image_extension(src):
                    print(f"✅ Found valid meta image: {src}")
                    return src

            # If no valid meta image, try article images
            for selector in self.config.IMAGE_SELECTORS:
                images = page.locator(selector)
                count = images.count()
                for i in range(count):
                    img = images.nth(i)
                    src = img.get_attribute('src') or img.get_attribute('data-src')
                    if not src:
                        continue
                        
                    src = self._process_image_url(src, base_url)
                    if not src:
                        continue
                        
                    # Skip small images and icons
                    if self._is_small_image(img):
                        continue
                        
                    # Skip unwanted image patterns
                    if self._is_unwanted_image(src):
                        continue
                        
                    if URLHelper.has_image_extension(src):
                        print(f"✅ Found valid article image: {src}")
                        return src
            
            print("❌ No valid article images found")
            return None
            
        except Exception as e:
            print(f"Error fetching image: {e}")
            return None
    
    def _process_image_url(self, src, base_url):
        """Process and validate image URL"""
        if not src:
            return None
            
        # Skip Google cached images
        if 'googleusercontent.com' in src.lower():
            return None
            
        # Convert to absolute URL if needed
        if src.startswith('//'):
            src = 'https:' + src
        elif not src.startswith('http'):
            src = urljoin(base_url, src)
            
        return src
    
    def _is_small_image(self, img):
        """Check if image is too small"""
        width = img.get_attribute('width')
        height = img.get_attribute('height')
        if width and height:
            try:
                if int(width) < 300 or int(height) < 200:
                    return True
            except:
                pass
        return False
    
    def _is_unwanted_image(self, src):
        """Check if image matches unwanted patterns"""
        skip_patterns = ['icon', 'logo', 'avatar', 'thumb', 'button', 'advertisement']
        return any(pattern in src.lower() for pattern in skip_patterns)

class ArticleProcessor:
    """Class responsible for processing articles and extracting content"""
    
    def __init__(self, config):
        self.config = config
        self.image_extractor = ImageExtractor(config)
    
    def fetch_article_content(self, url, title):
        """Fetch full article text and image using Playwright"""
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False)
            page = browser.new_page()
            
            try:
                page.goto(url, timeout=30000)
                page.wait_for_timeout(2000)
                
                # Get the first image
                first_image = self.image_extractor.get_first_image(page, url)
                
                # Get all paragraphs for fallback
                paragraphs = page.locator("p").all_inner_texts()
                single_paragraph = " ".join(paragraphs)
                
                browser.close()
                return title, single_paragraph, first_image
                    
            except Exception as e:
                print(f"Failed to fetch article from {url}: {e}")
                browser.close()
                return title, "", None
    
    def create_summary(self, article_text):
        """Create a simple summary from article text"""
        sentences = article_text.split('.')
        return '. '.join([s.strip() for s in sentences[:3] if s.strip()]) + '.'

class JSONExporter:
    """Class responsible for saving data to JSON files"""
    
    @staticmethod
    def save_to_json(articles, rss_feeds, filename=None):
        """Save articles to JSON file with timestamp"""
        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"news_articles_{timestamp}.json"
        
        # Add metadata
        data = {
            "extraction_date": datetime.now().isoformat(),
            "total_articles": len(articles),
            "sources": rss_feeds,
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


class NewsExtractor:
    """Main class for extracting news from RSS feeds"""
    
    def __init__(self, config=None):
        self.config = config or NewsExtractorConfig()
        self.article_processor = ArticleProcessor(self.config)
        self.json_exporter = JSONExporter()
    
    def fetch_news_from_rss(self):
        """Main pipeline to fetch news from RSS feeds"""
        all_articles = []

        for rss_url in self.config.RSS_FEEDS:
            print(f"\nFetching feed: {rss_url}")
            feed = feedparser.parse(rss_url)

            for entry in feed.entries[:self.config.ARTICLE_LIMIT_PER_FEED]:
                title = entry.title
                google_link = entry.link
                published_date = getattr(entry, 'published', '')

                # Resolve the real publisher URL
                publisher_url = URLHelper.get_publisher_url(google_link)
                print(f"Processing: {title}")
                print(f"Resolved URL: {publisher_url}")

                # Fetch full article content and image
                article_title, article_text, article_image = self.article_processor.fetch_article_content(publisher_url, title)
                
                if article_text:
                    # Create summary
                    summary = self.article_processor.create_summary(article_text)
                    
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

                time.sleep(self.config.REQUEST_DELAY)  # avoid hitting servers too fast
                
        print(f"\nTotal articles fetched: {len(all_articles)}")
        return all_articles
    
    def run(self):
        """Run the complete news extraction pipeline"""
        print("Starting news extraction...")
        news_articles = self.fetch_news_from_rss()
        
        # Save to JSON
        json_filename = self.json_exporter.save_to_json(
            news_articles, 
            self.config.RSS_FEEDS
        )
        
        # Display summary
        self._display_summary(news_articles, json_filename)
        
        return news_articles, json_filename
    
    def _display_summary(self, news_articles, json_filename):
        """Display extraction summary"""
        print(f"\n=== EXTRACTION SUMMARY ===")
        print(f"Total articles: {len(news_articles)}")
        print(f"Articles with images: {sum(1 for art in news_articles if art.get('first_image'))}")
        print(f"Articles without missing images: {sum(1 for art in news_articles if art.get('first_image'))}")
        print(f"Saved to: {json_filename}")

# --- Run the pipeline ---
if __name__ == "__main__":
    # Create and run the news extractor
    extractor = NewsExtractor()
    news_articles, json_filename = extractor.run()
    
    # Optional: Display individual articles (uncomment if needed)
    # for idx, art in enumerate(news_articles, 1):
    #     print(f"\n--- Article {idx} ---")
    #     print("Article title:", art["article_title"])
    #     print("Publisher URL:", art["publisher_url"])
    #     print("First Image:", art["first_image"] or "No image found")
    #     print("Summary:", art["summary"][:100] + "..." if len(art["summary"]) > 100 else art["summary"])