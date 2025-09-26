from playwright.sync_api import sync_playwright
import json
import os

def save_session(context, filename="x_session.json"):
    """Save session cookies to a file"""
    storage_state = context.storage_state()
    with open(filename, "w") as f:
        json.dump(storage_state, f)

def load_session(filename="x_session.json"):
    """Load session cookies from a file"""
    if os.path.exists(filename):
        with open(filename, "r") as f:
            return json.load(f)
    return None

# def fetch_google_news_trending(page):
#     """Fetch trending headlines from Google News"""
#     page.goto("https://news.google.com/topstories?hl=en-IN&gl=IN&ceid=IN:en")
#     page.wait_for_selector("h3 a")

#     headlines = [h.inner_text() for h in page.query_selector_all("h3 a")]
#     return headlines[:10]  # top 10 headlines

def fetch_google_news_section(page, section="world"):
    """Fetch news from specific Google News section (world/local)"""
    page.goto("https://news.google.com/home?hl=en-IN&gl=IN&ceid=IN:en")
    page.wait_for_timeout(3000)

    # First find and click the menu button to expand sections
    menu_button = page.query_selector('button[aria-label="Main menu"]')
    if menu_button:
        menu_button.click()
        page.wait_for_timeout(1000)

    # Select the appropriate section
    section_text = "World" if section == "world" else "Your local news"
    sections = page.query_selector_all("a[role='menuitem']")
    
    for sect in sections:
        if section_text in sect.inner_text():
            sect.click()
            break
    
    # Wait for the new content to load
    page.wait_for_timeout(3000)
    page.wait_for_selector("article")
    
    # Get main article blocks
    articles = []
    main_articles = page.query_selector_all("article.IFHyqb")
    
    for article in main_articles:
        try:
            # Get article title
            title_element = article.query_selector("h4 a")
            if title_element:
                title = title_element.inner_text()
                main_href = title_element.get_attribute("href")
                
                # Get all sub-articles
                sub_articles = article.query_selector_all("article.UxLhBf")
                related = []
                
                # Add main article first
                if main_href:
                    article_url = "https://news.google.com" + main_href[1:]
                    time_element = article.query_selector("time")
                    source_element = article.query_selector("div[data-n-tid]")
                    
                    related.append({
                        "title": title,
                        "url": article_url,
                        "source": source_element.inner_text() if source_element else None,
                        "time": time_element.get_attribute("datetime") if time_element else None
                    })

                # Then get related articles
                for sub_article in sub_articles:
                    link = sub_article.query_selector("h4 a")
                    if link:
                        href = link.get_attribute("href")
                        if href:
                            article_url = "https://news.google.com" + href[1:]
                            time_element = sub_article.query_selector("time")
                            source_element = sub_article.query_selector("div[data-n-tid]")
                            
                            related.append({
                                "title": link.inner_text(),
                                "url": article_url,
                                "source": source_element.inner_text() if source_element else None,
                                "time": time_element.get_attribute("datetime") if time_element else None
                            })
                
                if title and related:
                    articles.append({
                        "topic": title,
                        "articles": related
                    })
                    
                    if len(articles) >= 10:  # get top 10 topics
                        break
                        
        except Exception as e:
            print(f"Error processing article: {e}")
            continue
            
    return articles

def fetch_google_news_trending(page):
    page.goto("https://news.google.com/topstories?hl=en-IN&gl=IN&ceid=IN:en")
    page.wait_for_selector("h3 a")

    # Grab all <a> under <h3>
    links = page.query_selector_all("h3 a")

    headlines = []
    for link in links:
        headlines.append({
            "title": link.inner_text(),
            "url": "https://news.google.com" + link.get_attribute("href")[1:]  # add base URL
        })

    return headlines[:10]  # top 10



def verify_x_session(page):
    """Verify if the X session is still valid"""
    try:
        page.goto("https://twitter.com/home")
        page.wait_for_selector('[data-testid="SideNav_NewTweet_Button"]', timeout=5000)
        return True
    except:
        return False

def fetch_x_news_topics(page):
    """Fetch news topics from X News tab"""
    page.goto("https://twitter.com/explore/tabs/news")
    page.wait_for_timeout(5000)  # wait for JS to load

    # Wait for the topics list to load
    page.wait_for_selector('[data-testid="cellInnerDiv"]', timeout=30000)
    
    # Get all topic items
    topics = page.query_selector_all('[data-testid="cellInnerDiv"]')
    news_topics = []
    
    for topic in topics:
        try:
            # Get topic title and text content
            article = topic.query_selector('[data-testid="tweet"]')
            if article:
                text_element = article.query_selector('[data-testid="tweetText"]')
                if text_element:
                    title = text_element.inner_text()
                    
                    # Get link to the full conversation
                    link_element = article.query_selector('time')
                    url = None
                    if link_element:
                        parent_link = link_element.evaluate('(element) => element.parentElement.href')
                        url = parent_link if parent_link else None
                
                    if title and not any(t['title'] == title for t in news_topics):
                        # Get engagement stats if available
                        stats = {}
                        stats_elements = article.query_selector_all('[role="group"] [data-testid$="-count"]')
                        for stat in stats_elements:
                            stat_type = stat.get_attribute('data-testid').replace('-count', '')
                            stats[stat_type] = stat.inner_text()
                        
                        news_topics.append({
                            'title': title,
                            'url': url,
                            'stats': stats
                        })
                        
                        if len(news_topics) >= 10:  # Limit to top 10 topics
                            break
                        
        except Exception as e:
            print(f"Error processing topic: {e}")
            continue
            
    return news_topics

def fetch_topic_news(page, topic_url):
    """Fetch news articles for a specific topic"""
    if not topic_url:
        return []
        
    page.goto(topic_url)
    page.wait_for_timeout(3000)  # wait for content to load
    
    # Wait for the news feed to load
    feed_selector = '[data-testid="cellInnerDiv"]'
    page.wait_for_selector(feed_selector, timeout=30000)
    
    # Get all news articles
    articles = page.query_selector_all('[data-testid="tweet"]')
    news_articles = []
    
    for article in articles:
        try:
            # Get article text
            text_element = article.query_selector('[data-testid="tweetText"]')
            if text_element:
                text = text_element.inner_text()
                
                # Get time if available
                time_element = article.query_selector('time')
                timestamp = time_element.get_attribute('datetime') if time_element else None
                
                # Get engagement stats if available
                stats = {}
                stats_elements = article.query_selector_all('[role="group"] [data-testid$="-count"]')
                for stat in stats_elements:
                    stat_type = stat.get_attribute('data-testid').replace('-count', '')
                    stats[stat_type] = stat.inner_text()
                
                if text and not any(item['text'] == text for item in news_articles):
                    news_articles.append({
                        'text': text,
                        'timestamp': timestamp,
                        'stats': stats
                    })
                    
                    if len(news_articles) >= 5:  # Limit to 5 top articles per topic
                        break
                        
        except Exception as e:
            print(f"Error processing article: {e}")
            continue

    return news_articles  # Return news articles


def fetch_google_news_articles(page, topic_url):
    """
    Open a Google News topic URL and fetch individual article links.
    """
    page.goto(topic_url)
    page.wait_for_selector("article a")

    articles = []
    links = page.query_selector_all("article a")

    for link in links:
        href = link.get_attribute("href")
        if href and href.startswith("./articles/"):  # only article links
            full_url = "https://news.google.com" + href[1:]  # remove leading "."
            articles.append({
                "title": link.inner_text(),
                "url": full_url
            })

    return articles[:10]  # get first


def x_login(page, username, password):
    """Login to X (Twitter) with provided credentials"""
    page.goto("https://twitter.com/login")
    page.wait_for_selector('input[autocomplete="username"]')
    
    # Enter username
    page.fill('input[autocomplete="username"]', username)
    page.click('[role="button"]:has-text("Next")')
    
    # Wait and enter password
    page.wait_for_selector('input[name="password"]')
    page.fill('input[name="password"]', password)
    
    # Click login button - updated selector
    page.click('[data-testid="LoginForm_Login_Button"]')
    
    # Additional check for login completion
    try:
        page.wait_for_selector('[data-testid="SideNav_NewTweet_Button"]', timeout=10000)
        print("Login successful")
    except:
        print("Login might have failed - check if 2FA is required")
        # You might need to handle 2FA here if enabled
    
    # Wait a moment for the page to stabilize
    page.wait_for_timeout(3000)


def main():
    # Add your X credentials here
    X_USERNAME = "k_raushan25122"
    X_PASSWORD = "Raushan@1234"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        
        # Try to load existing session
        session_data = load_session()
        if session_data:
            print("Using saved session...")
            context = browser.new_context(storage_state=session_data)
            page = context.new_page()
            
            # Verify if the session is still valid
            if not verify_x_session(page):
                print("Saved session expired. Logging in again...")
                context = browser.new_context()
                page = context.new_page()
                try:
                    x_login(page, X_USERNAME, X_PASSWORD)
                    print("Successfully logged into X")
                    save_session(context)
                    print("Session saved for future use")
                except Exception as e:
                    print(f"Failed to login to X: {e}")
                    browser.close()
                    return
        else:
            print("No saved session found. Logging in...")
            context = browser.new_context()
            page = context.new_page()
            try:
                x_login(page, X_USERNAME, X_PASSWORD)
                print("Successfully logged into X")
                # Save the session after successful login
                save_session(context)
                print("Session saved for future use")
            except Exception as e:
                print(f"Failed to login to X: {e}")
                browser.close()
                return
        
        print("\n=== X News Topics ===")
        news_topics = fetch_x_news_topics(page)
        for topic in news_topics:
            print(f"\nTopic: {topic['title']}")
            if topic['url']:
                print(f"Topic URL: {topic['url']}")
                # Fetch news for this topic
                topic_news = fetch_topic_news(page, topic['url'])
                print("\nTop Articles:")
                for article in topic_news:
                    print(f"\n- {article['text']}")
                    if article['timestamp']:
                        print(f"  Time: {article['timestamp']}")
                    if article['stats']:
                        print("  Engagement:", ", ".join([f"{k}: {v}" for k, v in article['stats'].items()]))
                    print("---")

        print("\n=== Google News World Section ===")
        world_news = fetch_google_news_section(page, "world")
        for topic in world_news:
            print(f"\nTopic: {topic['topic']}")
            print("Related Articles:")
            for article in topic['articles']:
                print(f"  • {article['title']}")
                if article['source']:
                    print(f"    Source: {article['source']}")
                if article['time']:
                    print(f"    Time: {article['time']}")
                print(f"    URL: {article['url']}")
            print()

        print("\n=== Google News Local Section ===")
        local_news = fetch_google_news_section(page, "local")
        for topic in local_news:
            print(f"\nTopic: {topic['topic']}")
            print("Related Articles:")
            for article in topic['articles']:
                print(f"  • {article['title']}")
                if article['source']:
                    print(f"    Source: {article['source']}")
                if article['time']:
                    print(f"    Time: {article['time']}")
                print(f"    URL: {article['url']}")
            print()


        # Wait for user input before closing
        input("\nPress Enter to close the browser...")
        browser.close()


if __name__ == "__main__":
    main()
