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

def fetch_x_trending(page):
    """Fetch trending topics from X (Twitter Explore)"""
    page.goto("https://twitter.com/explore/tabs/trending")
    page.wait_for_timeout(5000)  # wait for JS to load

    # Updated selectors to target trending topics and their text content
    trends_selector = '[data-testid="trend"]'
    page.wait_for_selector(trends_selector)
    
    # Get all trend items
    trends = page.query_selector_all(trends_selector)
    
    trending = []
    for trend in trends:
        # Look for the text content within specific elements
        trend_text = trend.query_selector('[data-testid="trendTitle"]')
        if trend_text:
            text = trend_text.inner_text()
            if text and text not in trending and not text.isspace():
                trending.append(text)
        
        # If no trend title, try alternate text content
        if not trend_text:
            trend_text = trend.evaluate('(element) => element.textContent')
            if trend_text and trend_text not in trending and not trend_text.isspace():
                trending.append(trend_text)

    return trending[:10]  # top 10 trending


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
        
        print("\n=== X Trending ===")
        x_trends = fetch_x_trending(page)
        for x in x_trends:
            print("-", x)


        print("\n=== Google News Trending ===")
        news = fetch_google_news_trending(page)
        for n in news:
            print(f"- {n['title']}")  # Print just the title instead of whole dict
            articles = fetch_google_news_articles(page, n['url'])
            print("  Related articles:")
            for article in articles:
                print(f"  • {article['title']}")
                print(f"    {article['url']}")  # Print URL on new line for readability
            print()


        # Wait for user input before closing
        input("\nPress Enter to close the browser...")
        browser.close()


if __name__ == "__main__":
    main()
