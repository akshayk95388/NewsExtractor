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

def verify_x_session(page):
    """Verify if the X session is still valid"""
    try:
        page.goto("https://twitter.com/home")
        page.wait_for_selector('[data-testid="SideNav_NewTweet_Button"]', timeout=5000)
        return True
    except:
        return False

def get_tweet_data(tweet_element, page):
    """Extract tweet data from a tweet element"""
    try:
        # Get tweet URL
        tweet_link = tweet_element.query_selector('a[href*="/status/"]')
        tweet_url = f"https://twitter.com{tweet_link.get_attribute('href')}" if tweet_link else ""
        
        # Get tweet text
        text_element = tweet_element.query_selector('[data-testid="tweetText"]')
        text = text_element.inner_text() if text_element else ""
        
        # Get username
        username_element = tweet_element.query_selector('[data-testid="User-Name"]')
        username = username_element.inner_text() if username_element else ""
        
        # Get time
        time_element = tweet_element.query_selector('time')
        timestamp = time_element.get_attribute('datetime') if time_element else ""
        
        # Get stats
        stats = {
            "replies": "0",
            "retweets": "0",
            "likes": "0",
            "views": "0"  
        }
        
        # Get replies count
        replies_element = tweet_element.query_selector('[data-testid="reply"]')
        if replies_element:
            replies_text = replies_element.evaluate('(element) => element.textContent')
            stats["replies"] = replies_text.strip() if replies_text else "0"
            
        # Get retweets count
        retweets_element = tweet_element.query_selector('[data-testid="retweet"]')
        if retweets_element:
            retweets_text = retweets_element.evaluate('(element) => element.textContent')
            stats["retweets"] = retweets_text.strip() if retweets_text else "0"
            
        # Get likes count
        likes_element = tweet_element.query_selector('[data-testid="like"]')
        if likes_element:
            likes_text = likes_element.evaluate('(element) => element.textContent')
            stats["likes"] = likes_text.strip() if likes_text else "0"
            
        # Get views count
        views_element = tweet_element.query_selector('[data-testid="app-text-transition-container"]')
        if views_element:
            views_text = views_element.evaluate('(element) => element.textContent')
            stats["views"] = views_text.strip() if views_text else "0"
        
        # Convert stats to numbers and handle K (thousands) and M (millions)
        try:
            def convert_stat(value):
                if not value:
                    return 0
                value = value.strip().replace(",", "")
                if value[-1].upper() == 'K':
                    return int(float(value[:-1]) * 1000)
                elif value[-1].upper() == 'M':
                    return int(float(value[:-1]) * 1000000)
                return int(value)
                
            numeric_stats = {
                "replies": convert_stat(stats["replies"]),
                "retweets": convert_stat(stats["retweets"]),
                "likes": convert_stat(stats["likes"]),
                "views": convert_stat(stats["views"])
            }
            
            interaction_score = (
                numeric_stats["likes"] * 1 +
                numeric_stats["retweets"] * 2 +
                numeric_stats["replies"] * 3 
                # + numeric_stats["views"] * 1
            )
        except ValueError:
            numeric_stats = stats
            interaction_score = 0
            
        return {
            "username": username,
            "text": text,
            "timestamp": timestamp,
            "stats": stats,
            "numeric_stats": numeric_stats,
            "interaction_score": interaction_score,
            "url": tweet_url
        }
    except Exception as e:
        print(f"Error extracting tweet data: {e}")
        return None

def fetch_x_trending(page):
    """Fetch trending topics from X (Twitter Explore) and get tweets from first trend"""
    page.goto("https://twitter.com/explore/tabs/news")
    page.wait_for_timeout(5000)  # wait for JS to load

    # Updated selectors to target trending topics
    trends_selector = '[data-testid="trend"]'
    page.wait_for_selector(trends_selector)
    
    # Get all trend items
    trends = page.query_selector_all(trends_selector)
    
    trending = []
    first_trend_element = None
    
    # Get the first trend and all trends text
    for trend in trends:
        # Get text directly from the element
        text = trend.evaluate('(element) => element.textContent')
        if text and text not in trending and not text.isspace():
            trending.append(text.strip())
            # Store the first trend element for clicking
            if not first_trend_element:
                first_trend_element = trend

    # Click the first trend
    if first_trend_element:
        first_trend_element.click()
        page.wait_for_timeout(3000)  # Wait for tweets to load
        
        # Get tweets
        tweets_selector = '[data-testid="tweet"]'
        page.wait_for_selector(tweets_selector)
        tweets = page.query_selector_all(tweets_selector)
        
        # Extract data from first 3 tweets
        tweet_data = []
        for tweet in tweets[:3]:
            data = get_tweet_data(tweet, page)
            if data:
                tweet_data.append(data)
        
        return {
            "trends": trending[:10],
            "tweets": tweet_data
        }
    
    return {
        "trends": trending[:10],
        "tweets": []
    }

def get_tweet_embed_code(page, tweet_url):
    """Get the embed code for a tweet"""
    try:
        # Go to the tweet
        page.goto(tweet_url)
        page.wait_for_timeout(2000)
        
        # Click three dots menu button
        more_button = page.query_selector('[data-testid="tweet"] [data-testid="caret"]')
        if more_button:
            more_button.click()
        
        # Wait for context menu and click "Embed Post"    
        page.wait_for_selector('[role="menuitem"] span:text("Embed Post")')
        
        # Create a promise to wait for new page
        with page.context.expect_page() as new_page_info:
            page.get_by_role("menuitem").filter(has_text="Embed Post").click()
        
        # Get the new page that was opened
        embed_page = new_page_info.value
        embed_page.wait_for_load_state('networkidle')
        
        # Now work with the embed page
        embed_page.wait_for_timeout(2000)
        
        # Click "Embedded Post" using the exact HTML structure
        embedded_post_selector = 'li.WidgetsSelector-item:has-text("Embedded Post")'
        embed_page.wait_for_selector(embedded_post_selector)
        embed_page.click(embedded_post_selector)
        
        # Wait for and click "Copy Code" button
        embed_page.wait_for_selector('button:has-text("Copy Code")')
        copy_button = embed_page.get_by_text("Copy Code")

         # Set up permission handling before clicking
        context = page.context
        context.grant_permissions(['clipboard-read', 'clipboard-write'])
        
        copy_button.click()
        embed_page.wait_for_timeout(1000)
        
        # Get the copied code from clipboard
        embed_code = embed_page.evaluate('() => navigator.clipboard.readText()')
        
        # Close the embed page
        embed_page.close()
        
        return embed_code
        
    except Exception as e:
        print(f"Error getting embed code: {e}")
        return None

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
    
    # Click login button
    page.click('[data-testid="LoginForm_Login_Button"]')
    
    # Check for login completion
    try:
        page.wait_for_selector('[data-testid="SideNav_NewTweet_Button"]', timeout=10000)
        print("Login successful")
    except:
        print("Login might have failed - check if 2FA is required")
    
    # Wait for page to stabilize
    page.wait_for_timeout(3000)

def main():
    # Add your X credentials here
    X_USERNAME = "k_raushan25122"  # Replace with your X username
    X_PASSWORD = "Raushan@1234"  # Replace with your X password

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        
        # Try to load existing session
        session_data = load_session()
        if session_data:
            print("Using saved session...")
            context = browser.new_context(storage_state=session_data)
            page = context.new_page()
            
            # Verify if session is still valid
            if not verify_x_session(page):
                print("Saved session expired. Logging in again...")
                context = browser.new_context()
                page = context.new_page()
                try:
                    x_login(page, X_USERNAME, X_PASSWORD)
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
                save_session(context)
                print("Session saved for future use")
            except Exception as e:
                print(f"Failed to login to X: {e}")
                browser.close()
                return
        
        print("\n=== X Trending Topics ===")
        result = fetch_x_trending(page)
        
        # Print trends
        for i, trend in enumerate(result["trends"], 1):
            print(f"{i}. {trend}")
        
        # Print tweets from first trend
        if result["tweets"]:
            print(f"\n=== Top 3 Tweets for '{result['trends'][0]}' (Sorted by Interaction Score) ===")
            
            # Sort tweets by interaction score
            sorted_tweets = sorted(result["tweets"], key=lambda x: x["interaction_score"], reverse=True)
            
            for i, tweet in enumerate(sorted_tweets, 1):
                is_highest = i == 1
                print(f"\n{'🏆 HIGHEST ENGAGEMENT ' if is_highest else ''}Tweet {i}:")
                print(f"User: {tweet['username']}")
                print(f"Text: {tweet['text']}")
                print(f"Time: {tweet['timestamp']}")
                print("\nEngagement Stats:")
                print(f"💬 Replies: {tweet['stats']['replies']}")
                print(f"🔄 Retweets: {tweet['stats']['retweets']}")
                print(f"❤️ Likes: {tweet['stats']['likes']}")
                print(f"👁️ Views: {tweet['stats']['views']}")
                print(f"🎯 Interaction Score: {tweet['interaction_score']:,}")
                print("-" * 50)
                
                # Get embed code for the highest scoring tweet
                if is_highest:
                    print("\nGetting embed code for the highest engagement tweet...")
                    embed_code = get_tweet_embed_code(page, tweet['url'])
                    if embed_code:
                        print("\n=== Embed Code for Highest Engagement Tweet ===")
                        print(embed_code)
                        print("\nYou can now use this code to embed the tweet in your website!")

        # Wait for user input before closing
        input("\nPress Enter to close the browser...")
        browser.close()

if __name__ == "__main__":
    main()
