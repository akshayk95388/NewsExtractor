from playwright.sync_api import sync_playwright

def fetch_section_articles(page, section_name, browser):
    """Fetch articles from a specific section (World/Local)"""
    # Click menu and navigate to section
    menu_button = page.query_selector('button[aria-label="Main menu"]')
    if menu_button:
        menu_button.click()
        page.wait_for_timeout(1000)

    # Find and click section link
    section_text = "World" if section_name.lower() == "world" else "Your local news"
    sections = page.query_selector_all("a[role='menuitem']")
    for sect in sections:
        if section_text in sect.inner_text():
            sect.click()
            break
    
    # Wait for content to load
    page.wait_for_timeout(2000)
    # page.wait_for_selector("article")
    
    # Get all main article blocks
    article_data = []
    main_articles = page.query_selector_all("article.UwIKyb")

    for article in main_articles:
            try:
                article_id = article.get_attribute("jsdata")  # or jslog if you prefer
                title_el = article.query_selector("a.gPFEn")
                title = title_el.inner_text() if title_el else None
                link = "https://news.google.com" + title_el.get_attribute("href")[1:] if title_el else None
                
                article_data.append({
                    "article_id": article_id,
                    "title": title,
                    "link": link
                })
            except Exception as e:
                print(f"Error processing article: {e}")
                continue
            
    return article_data

def fetch_local_world_news():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)  # headless=True in production
        page = browser.new_page()
        page.goto("https://news.google.com")
        page.wait_for_timeout(2000)

        sections = {}
        for section in ["world", "local"]:
            sections[section] = fetch_section_articles(page, section, browser)
            page.wait_for_timeout(1000)  # Wait between section changes

        browser.close()
        return sections

def main():
    news = fetch_local_world_news()
    
    for section_name, articles in news.items():
        print(f"\n=== {section_name.upper()} NEWS ===")
        for article_group in articles:
            # Print main article
            main = article_group['main_article']
            print(f"\nMain Story: {main['title']}")
            if main['source']:
                print(f"Source: {main['source']}")
            if main['time']:
                print(f"Time: {main['time']}")
            print(f"URL: {main['url']}")
            
            # Print related articles
            if article_group['related_articles']:
                print("\nRelated Articles:")
                for related in article_group['related_articles']:
                    print(f"  • {related['title']}")
                    if related['source']:
                        print(f"    Source: {related['source']}")
                    if related['time']:
                        print(f"    Time: {related['time']}")
                    print(f"    URL: {related['url']}")
            print("-" * 80)

if __name__ == "__main__":
    main()



# from playwright.sync_api import sync_playwright

# with sync_playwright() as p:
#     browser = p.chromium.launch(headless=False)  # headless=False to see it open
#     page = browser.new_page()
#     page.goto("https://news.google.com/topstories?hl=en-IN&gl=IN&ceid=IN:en")
#     print("Page title:", page.title())
#     browser.close()
