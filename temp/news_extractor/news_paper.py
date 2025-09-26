from playwright.sync_api import sync_playwright

url = "https://www.theguardian.com/world/2025/aug/14/timbuktu-manuscripts-taken-to-bamako-to-protect-them-from-jihadist-militants-returned"
# article = Article(url)
# article.download()
# article.parse()

# print(article.title)
# print(article.text[:500])  
with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)  # False for debugging
    page = browser.new_page()
    page.goto(url)
    page.wait_for_timeout(1000)

    # Get all paragraphs
    paragraphs = page.eval_on_selector_all("p", "elements => elements.map(el => el.innerText)")
    single_paragraph = " ".join(paragraphs)  # Combine into one paragraph
    print(single_paragraph)  # Print first 500 characters