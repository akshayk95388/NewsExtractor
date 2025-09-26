from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
from bs4 import BeautifulSoup


def extract_action_items(url: str, headless: bool = True, wait_selector: str = None, wait_time: int = 2000):
    """
    Robust extraction of actionable items from any website.
    Works for static and JS-heavy pages without getting stuck.
    """
    action_items = []

    with sync_playwright() as p:
        # browser = p.chromium.launch(channel="chrome", headless=False)
        browser = p.chromium.connect_over_cdp("http://localhost:9222")
        page = browser.contexts[0].pages[0]  # get the first tab
        # page = browser.new_page()   
        
        # Navigate with a timeout
        try:
            page.goto(url, timeout=10000)  # 10s max
        except PlaywrightTimeoutError:
            print("Navigation timed out, continuing...")

        # Wait for either a specific selector or fallback short timeout
        try:
            if wait_selector:
                page.wait_for_selector(wait_selector, timeout=5000)
            else:
                page.wait_for_timeout(wait_time)
        except PlaywrightTimeoutError:
            print("Wait for selector timed out, proceeding anyway...")

        # Get fully rendered HTML
        html = page.content()
        browser.close()

    # Parse DOM
    soup = BeautifulSoup(html, "lxml")

    # --- Links ---
    for a_tag in soup.find_all("a"):
        text = a_tag.get_text(strip=True)
        href = a_tag.get("href")
        if text or href:
            action_items.append({
                "type": "link",
                "text": text if text else "(no text)",
                "href": href,
                "description": f"Link pointing to {href}" if href else "Link with no href"
            })

    # --- Buttons ---
    for btn in soup.find_all(["button", "input"]):
        btn_type = btn.get("type", "").lower()
        if btn.name == "button" or btn_type in ["button", "submit"]:
            text = btn.get_text(strip=True) or btn.get("value", "")
            action_items.append({
                "type": "button",
                "text": text if text else "(no text)",
                "description": f"Button: {text}" if text else "Button with no text"
            })

    # --- Text inputs / textareas ---
    for inp in soup.find_all(["input", "textarea"]):
        inp_type = inp.get("type", "text").lower()
        if inp_type in ["text", "email", "password"] or inp.name == "textarea":
            placeholder = inp.get("placeholder", "")
            action_items.append({
                "type": "input",
                "name": inp.get("name", ""),
                "placeholder": placeholder,
                "description": f"Input field ({inp_type}) with placeholder '{placeholder}'"
            })

    return action_items

# -------------------------
# Example usage
url = "https://chatgpt.com/"  # Works with almost any website
items = extract_action_items(url)

for i, item in enumerate(items, 1):
    print(f"{i}. [{item['type']}] {item['description']}")
