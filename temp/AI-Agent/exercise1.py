from playwright.sync_api import sync_playwright
import json
from collections import deque

# https://chatgpt.com/s/t_68a989f80f148191b71f05587f0424cc

SAMPLE_HTML = """
<!doctype html><html><body>
<nav><a href="#" id="home">Home</a><a href="#" id="search">Search</a></nav>
<main id="content">
  <section class="results">
    <div class="result" data-id="r1"><h3>Result One</h3><p class="desc">First item</p><button class="open">Open</button></div>
    <div class="result" data-id="r2"><h3>Result Two</h3><p class="desc">Second item</p><button class="open">Open</button></div>
  </section>
  <form id="search-form"><input name="q"/><button type="submit">Go</button></form>
</main>
</body></html>
"""


ALLOWED_ACTIONS = {"click", "type", "extract", "noop"}

def execute_action(page, action_obj):
    action = action_obj.get("action")
    if action not in ALLOWED_ACTIONS:
        raise ValueError("Action not allowed")

    selector = action_obj.get("selector")
    if action == "noop":
        return {"ok": True, "result": None}

    if not selector:
        raise ValueError("Selector required for this action")

    loc = page.locator(selector)
    count = loc.count()
    if count == 0:
        return {"ok": False, "error": "selector not found"}

    try:
        if action == "click":
            loc.first.click()
            return {"ok": True}
        elif action == "type":
            text = action_obj.get("text","")
            loc.first.fill(text)
            return {"ok": True}
        elif action == "extract":
            return {"ok": True, "result": loc.first.inner_text()}
    except Exception as e:
        return {"ok": False, "error": str(e)}


class Toolset:
    def __init__(self, page):
        self.page = page
    def click_selector(self, sel): return execute_action(self.page, {"action":"click","selector":sel})
    def type_text(self, sel, text): return execute_action(self.page, {"action":"type","selector":sel,"text":text})
    def extract(self, sel): return execute_action(self.page, {"action":"extract","selector":sel})
    def get_page_snapshot(self): return self.page.content()

class Agent:
    def __init__(self, tools):
        self.tools = tools
        self.memory_urls = deque(maxlen=5)
        self.memory_data = deque(maxlen=50)

    def observe(self):
        return self.tools.get_page_snapshot()

    def decide(self, observation):
        # could call LLM here. simple heuristic: if "Search" in page -> type something
        if "Search" in observation:
            return {"action":"type", "selector":"form#search-form input[name=q]", "text":"playwright"}
        return {"action":"noop"}

    def act(self, decision):
        res = None
        if decision["action"] == "type":
            self.tools.type_text(decision["selector"], decision["text"])
            self.tools.click_selector("form#search-form button[type=submit]")
            res = {"note":"search done"}
        return res

    def run_once(self):
        obs = self.observe()
        decision = self.decide(obs)
        out = self.act(decision)
        return out
    

MAX_STEPS = 10
with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    page = browser.new_page()
    page.set_content(SAMPLE_HTML)
    tools = Toolset(page)
    agent = Agent(tools)
    for step in range(MAX_STEPS):
        obs = agent.observe()
        # call LLM or use local decide:
        decision = agent.decide(obs)  # replace with LLM call if configured
        result = agent.act(decision)
        print("Step", step, "decision", decision, "result", result)
        if decision.get("action") == "noop":
            break
    browser.close()
