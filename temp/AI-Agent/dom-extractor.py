from playwright.sync_api import sync_playwright
import json
import math

def get_minimal_dom(url: str, max_text_len=50, max_nodes=200):
    """Extract a minimal JSON representation of a webpage's DOM."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page()
        page.goto(url)
        page.wait_for_load_state("domcontentloaded")

        dom_summary = page.evaluate(f"""
        () => {{
            function walk(node) {{
                if (!node || !node.tagName) return null;
                const tag = node.tagName.toLowerCase();
                if (["script","style","noscript","meta","link"].includes(tag)) return null;

                const text = (node.innerText || "").trim();
                let shortText = text.length > {max_text_len} ? text.slice(0, {max_text_len}) + "..." : text;

                let children = [];
                for (let child of node.children) {{
                    let childData = walk(child);
                    if (childData) children.push(childData);
                    if (children.length >= {max_nodes}) break;
                }}

                return {{
                    tag,
                    text: shortText || undefined,
                    id: node.id || undefined,
                    class: node.className || undefined,
                    children: children.length ? children : undefined
                }};
            }}

            return walk(document.body) || walk(document.documentElement);
        }}
        """)

        browser.close()
        return dom_summary

def approximate_token_length(text: str) -> int:
    """Approximate token count assuming ~4 chars per token."""
    return math.ceil(len(text) / 4)

if __name__ == "__main__":
    # url = "https://wikipedia.org"  # Use a simple static site first
    url = "https://chatgpt.com/"
    summary = get_minimal_dom(url)
    # print(json.dumps(summary, indent=2))
    json_str = json.dumps(summary, separators=(",",":"))  # no spaces

    print("Approximate token count:", approximate_token_length(json_str))
