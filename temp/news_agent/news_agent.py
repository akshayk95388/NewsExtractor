"""
Minimal AI Browser Agent (Python + Playwright)
------------------------------------------------
What this does:
- Opens a real Chromium browser with Playwright
- Runs an agent loop (observe -> plan -> act) powered by an LLM
- Exposes safe tools: goto, type, click, press, wait_for, extract_text, screenshot, scroll
- Stops when the LLM calls finish()

Quick start
-----------
1) Python 3.10+
2) Install deps:
   pip install playwright openai python-dotenv
   playwright install chromium --with-deps

3) Set your model API key in .env (same folder):
   OPENAI_API_KEY=sk-...

4) Run:
   python ai_browser_agent.py "Search for OpenAI blog and read the latest post title"

Notes
-----
- Model is set to "gpt-4o-mini" by default. Change to what you have access to.
- Headless=False so you can watch it work. Flip to True for CI.
- Add your own domain allowlist/denylist in SAFETY_CONFIG.
"""

import os
import sys
import json
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from openai import OpenAI
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout


# =========================
# Safety & Config
# =========================
@dataclass
class SafetyConfig:
    step_budget: int = 20
    headless: bool = False
    navigation_timeout_ms: int = 8000  # moderate timeout for navigation
    action_timeout_ms: int = 5000      # moderate timeout for actions
    # Optional: restrict domains the agent may visit
    allow_domains: Optional[List[str]] = None   # e.g., ["google.com", "openai.com"]


SAFETY_CONFIG = SafetyConfig(
    step_budget=20,
    headless=False,
    allow_domains=None,
)

MODEL_NAME = os.getenv("BROWSER_AGENT_MODEL", "gpt-3.5-turbo")


# =========================
# Browser Tooling
# =========================
class BrowserTool:
    def __init__(self, headless: bool = True):
        self.pw = sync_playwright().start()
        self.browser = self.pw.chromium.launch(
            headless=headless,
            args=[
                '--disable-gpu',
                '--disable-dev-shm-usage',
                '--disable-setuid-sandbox',
                '--no-sandbox',
                '--disable-web-security',  # Disable CORS and other restrictions
                '--disable-features=IsolateOrigins,site-per-process',  # Disable site isolation
            ],
        )
        self.page = self.browser.new_page(
            viewport={"width": 1280, "height": 900},
            bypass_csp=True,  # Bypass Content Security Policy
            ignore_https_errors=True  # Ignore HTTPS errors
        )
        self.page.set_default_navigation_timeout(SAFETY_CONFIG.navigation_timeout_ms)
        self.page.set_default_timeout(SAFETY_CONFIG.action_timeout_ms)
        self.max_retries = 8  # Maximum number of retries for any operation

    def _check_domain(self, url: str):
        if not SAFETY_CONFIG.allow_domains:
            return
        from urllib.parse import urlparse
        netloc = urlparse(url).netloc
        allowed = any(netloc.endswith(d) for d in SAFETY_CONFIG.allow_domains)
        if not allowed:
            raise PermissionError(f"Blocked domain: {netloc}")

    # ---- Tools exposed to the LLM ----
    def retry_action(self, action, error_msg):
        """Retry an action with exponential backoff"""
        for attempt in range(self.max_retries):
            try:
                return action()
            except Exception as e:
                if attempt == self.max_retries - 1:
                    raise TimeoutError(f"{error_msg}. Error: {str(e)}")
                time.sleep(0.5 * (attempt + 1))  # Exponential backoff
                continue

    def goto(self, url: str) -> str:
        self._check_domain(url)
        def nav(): 
            self.page.goto(url, wait_until="networkidle")
            self.page.wait_for_load_state("domcontentloaded")
        self.retry_action(nav, f"Failed to navigate to {url}")
        return f"navigated:{self.page.url}"

    def type(self, selector: str, text: str, press_enter: bool = False) -> str:
        selectors = [
            selector,
            "input[type='text']",
            "input[type='search']",
            "input:not([type='hidden'])",
            "textarea",
            "[contenteditable='true']",
            "[role='searchbox']",
            "[role='textbox']"
        ]

        def try_type(sel):
            # Ensure element is ready
            self.page.wait_for_selector(sel, state="visible")
            # Force element into view and ensure it's interactable
            self.page.evaluate(f'''(sel) => {{
                const el = document.querySelector(sel);
                if (el) {{
                    el.scrollIntoView({{behavior: 'smooth', block: 'center'}});
                    el.focus();
                }}
            }}''', sel)
            # Try the interaction
            self.page.click(sel, force=True)
            self.page.fill(sel, text)
            if press_enter:
                self.page.keyboard.press("Enter")
            return "typed"

        for sel in selectors:
            try:
                return self.retry_action(lambda: try_type(sel), f"Failed to type using selector {sel}")
            except Exception:
                continue

        raise TimeoutError(f"Could not find input element with any selectors")

    def click(self, selector: str) -> str:
        def try_click():
            try:
                # First try normal click
                self.page.wait_for_selector(selector, state="visible")
                self.page.click(selector, force=True)
                return "clicked"
            except Exception:
                # Then try by text content
                text_content = selector.replace("button:has-text('", "").replace("')", "")
                self.page.evaluate(f'''() => {{
                    const elements = Array.from(document.querySelectorAll('*'));
                    const element = elements.find(el => 
                        el.textContent.includes("{text_content}") && 
                        (getComputedStyle(el).display !== 'none') &&
                        (getComputedStyle(el).visibility !== 'hidden')
                    );
                    if (element) {{
                        element.scrollIntoView({{behavior: 'smooth', block: 'center'}});
                        element.click();
                    }}
                }}''')
                return "clicked"

        return self.retry_action(try_click, f"Failed to click element with selector/text {selector}")

    def press(self, key: str) -> str:
        self.page.keyboard.press(key)
        return "pressed"

    def wait_for(self, selector: str, state: str = "visible", timeout_ms: Optional[int] = None) -> str:
        self.page.wait_for_selector(selector, state=state, timeout=timeout_ms)
        return "ready"

    def extract_text(self, selector: str) -> str:
        return self.page.inner_text(selector)

    def screenshot(self, path: str = "screen.png") -> str:
        self.page.screenshot(path=path, full_page=True)
        return f"screenshot:{path}"

    def scroll(self, px: int = 800) -> str:
        self.page.mouse.wheel(0, px)
        return "scrolled"

    # ---- Observation helpers ----
    def observe(self) -> Dict[str, Any]:
        title = self.page.title()
        url = self.page.url
        try:
            body_text = self.page.inner_text("body")
        except PlaywrightTimeout:
            body_text = ""
        # limit context to keep prompts small
        snippet = body_text[:4000]
        return {"url": url, "title": title, "text_snippet": snippet}

    def close(self):
        try:
            self.browser.close()
        finally:
            self.pw.stop()


# =========================
# LLM Planner
# =========================
TOOL_SPEC = [
    {
        "type": "function",
        "function": {
            "name": "goto",
            "description": "Navigate the browser to a URL.",
            "parameters": {
                "type": "object",
                "properties": {"url": {"type": "string"}},
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "type",
            "description": "Fill an input by CSS selector. Optionally press Enter after typing.",
            "parameters": {
                "type": "object",
                "properties": {
                    "selector": {"type": "string"},
                    "text": {"type": "string"},
                    "press_enter": {"type": "boolean"},
                },
                "required": ["selector", "text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "click",
            "description": "Click an element by CSS selector.",
            "parameters": {
                "type": "object",
                "properties": {"selector": {"type": "string"}},
                "required": ["selector"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "wait_for",
            "description": "Wait for a selector to be in a state (visible/attached/hidden/detached).",
            "parameters": {
                "type": "object",
                "properties": {
                    "selector": {"type": "string"},
                    "state": {"type": "string"},
                    "timeout_ms": {"type": "number"},
                },
                "required": ["selector"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "extract_text",
            "description": "Extract innerText from a selector.",
            "parameters": {
                "type": "object",
                "properties": {"selector": {"type": "string"}},
                "required": ["selector"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "screenshot",
            "description": "Take a full-page screenshot to a path.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "scroll",
            "description": "Scroll the page by a number of pixels vertically.",
            "parameters": {
                "type": "object",
                "properties": {"px": {"type": "number"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "finish",
            "description": "Finish the task and return the final result to the user.",
            "parameters": {
                "type": "object",
                "properties": {"result": {"type": "string"}},
                "required": ["result"],
            },
        },
    },
]

SYSTEM_PROMPT = (
    "You are a careful browser agent. You MUST use only the provided functions. "
    "Always: (1) read current observation (url, title, text_snippet), "
    "(2) plan next step, (3) call a function. Use CSS selectors that are likely to exist. "
    "Prefer role/selectors like input[name='q'], button:has-text('Search'), a:has-text('...'). "
    "Stop by calling finish(result=...) when the user goal is complete."
)


def call_llm(client: OpenAI, messages: List[Dict[str, str]]):
    """Call the model with tool calling enabled and return the top tool call or final text."""
    print('calling LLM with messages:')
    for msg in messages:
        print(f"  {msg['role']}: {msg['content']}")
    resp = client.chat.completions.create(
        model=MODEL_NAME,
        messages=messages,
        tools=TOOL_SPEC,
        tool_choice="auto",
        temperature=0.2,
    )
    choice = resp.choices[0]
    print(f"LLM response: {choice.message.content or '<no content>'}")
    return choice


# =========================
# Agent Loop
# =========================
class BrowserAgent:
    def __init__(self, task: str):
        load_dotenv()
        self.client = OpenAI()
        self.tool = BrowserTool(headless=SAFETY_CONFIG.headless)
        self.messages: List[Dict[str, str]] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": task},
        ]
        self.start_time = time.time()

    def step(self) -> Optional[str]:
        obs = self.tool.observe()
        
        # Add observation as user message
        observation = f"Current page state:\nURL: {obs['url']}\nTITLE: {obs['title']}\nSNIPPET:\n{obs['text_snippet']}\n\nWhat action should be taken next?"
        self.messages.append({"role": "user", "content": observation})

        # Get AI's response
        choice = call_llm(self.client, self.messages)
        msg = choice.message
        
        # Add AI's response to messages
        self.messages.append({"role": "assistant", "content": msg.content or "", "tool_calls": msg.tool_calls or []})

        # Handle tool calls
        if msg.tool_calls:
            for tc in msg.tool_calls:
                name = tc.function.name
                args = json.loads(tc.function.arguments or "{}")

                try:
                    if name == "goto":
                        result = self.tool.goto(args["url"])
                    elif name == "type":
                        result = self.tool.type(args["selector"], args["text"], args.get("press_enter", False))
                    elif name == "click":
                        result = self.tool.click(args["selector"])
                    elif name == "wait_for":
                        result = self.tool.wait_for(args["selector"], args.get("state", "visible"), args.get("timeout_ms"))
                    elif name == "extract_text":
                        result = self.tool.extract_text(args["selector"])
                    elif name == "screenshot":
                        result = self.tool.screenshot(args.get("path", "screen.png"))
                    elif name == "scroll":
                        result = self.tool.scroll(args.get("px", 800))
                    elif name == "finish":
                        return args["result"]
                    else:
                        result = f"unknown_tool:{name}"

                except Exception as e:
                    result = f"error:{name}:{type(e).__name__}:{str(e)[:200]}"

                # Send tool result back to the model
                self.messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result,
                })

        return None

    def run(self, budget: int) -> str:
        outcome: Optional[str] = None
        for step in range(budget):
            outcome = self.step()
            if outcome is not None:
                break
        return outcome or "Stopped without explicit finish. Consider increasing step budget or improving prompts."

    def close(self):
        self.tool.close()


# =========================
# Entry Point
# =========================
if __name__ == "__main__":
    task = sys.argv[1] if len(sys.argv) > 1 else "Go to google.com, search for OpenAI blog, open it, and return the latest post title."
    agent = BrowserAgent(task)
    try:
        final = agent.run(SAFETY_CONFIG.step_budget)
        print("\n=== FINAL RESULT ===\n" + final)
    finally:
        agent.close()
