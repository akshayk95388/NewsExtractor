"""
playwright_langgraph_agent.py

Requirements:
  pip install openai pydantic playwright langgraph langchain langchain-openai
  playwright install
ENV:
  OPENAI_API_KEY required
"""

from __future__ import annotations
import json
import os
import re
import time
from typing import List, Dict, Any, Optional, Literal
from pydantic import BaseModel, Field, ValidationError, root_validator
from dotenv import load_dotenv

# LangGraph
from langgraph.graph import StateGraph, END

# Playwright sync API
from playwright.sync_api import sync_playwright, Page, Browser, TimeoutError as PWTimeout

# LangChain imports
from langchain.tools import StructuredTool
from langchain_openai import ChatOpenAI
from langchain.agents import initialize_agent, AgentType

# ---------- Configuration ----------
load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise RuntimeError("Set OPENAI_API_KEY in environment to use planner.")

PLAN_PATH = "saved_plan.json"
MODEL = "gpt-4o"  # or "gpt-4o-mini" if you prefer

# ---------- Pydantic schema for actions ----------

class GotoArgs(BaseModel):
    url: str

class ClickArgs(BaseModel):
    selector: str

class TypeArgs(BaseModel):
    selector: str
    value: str

class Action(BaseModel):
    action: Literal["goto", "click", "type"]
    args: dict

    @root_validator(pre=True)
    def validate_args_for_action(cls, values):
        act = values.get("action")
        args = values.get("args", {})
        if act == "goto":
            GotoArgs(**args)
        elif act == "click":
            ClickArgs(**args)
        elif act == "type":
            TypeArgs(**args)
        else:
            raise ValueError(f"Unsupported action: {act}")
        return values

# ---------- Playwright-backed BrowserTool ----------

class BrowserTool:
    """Simple Playwright wrapper. Keeps one page alive across steps."""
    def __init__(self, headless: bool = False, timeout: int = 30_000):
        self._pw = sync_playwright().start()
        self._browser: Browser = self._pw.chromium.launch(headless=headless)
        self._context = self._browser.new_context()
        self._page: Page = self._context.new_page()
        self._timeout = timeout

    def goto(self, url: str) -> str:
        try:
            self._page.goto(url, timeout=self._timeout)
            return json.dumps({"url": self._page.url, "title": self._page.title()})
        except PWTimeout as e:
            raise RuntimeError(f"Playwright timeout on goto {url}: {e}")

    def click(self, selector: str) -> str:
        try:
            self._page.click(selector, timeout=self._timeout)
            return "OK"
        except PWTimeout as e:
            raise RuntimeError(f"Playwright timeout/click error on {selector}: {e}")

    def type(self, selector: str, value: str) -> str:
        try:
            # Wait for the element to be visible and click it first
            self._page.wait_for_selector(selector, state="visible", timeout=self._timeout)
            self._page.click(selector, timeout=self._timeout)
            self._page.fill(selector, value, timeout=self._timeout)
            return "OK"
        except PWTimeout as e:
            raise RuntimeError(f"Playwright timeout/type error on {selector}: {e}")

    def snapshot_dom_snippet(self, selector: Optional[str] = None) -> str:
        try:
            if selector:
                el = self._page.query_selector(selector)
                return el.inner_text() if el else ""
            else:
                return self._page.title()
        except Exception:
            return ""

    def close(self):
        try:
            self._browser.close()
        finally:
            self._pw.stop()

# ---------- LangChain Tools for Browser Actions ----------

# Initialize browser tool (single instance reused across graph run)
browser_tool = BrowserTool(headless=False)

def browser_goto(url: str) -> str:
    return browser_tool.goto(url)

def browser_click(selector: str) -> str:
    return browser_tool.click(selector)

def browser_type(selector: str, value: str) -> str:
    return browser_tool.type(selector, value)

from pydantic import BaseModel

class BrowserActionInput(BaseModel):
    action: str
    args: dict = {}  # Make args optional with default empty dict

def browser_action(action: str, args: dict = None) -> str:
    if args is None:
        args = {}
    
    if action == "goto":
        if "url" not in args:
            return "Error: 'url' is required for goto action"
        return browser_tool.goto(**args)
    elif action == "click":
        if "selector" not in args:
            return "Error: 'selector' is required for click action"
        return browser_tool.click(**args)
    elif action == "type":
        if "selector" not in args:
            return "Error: 'selector' is required for type action"
        # Accept both 'value' and 'text' for robustness
        if "text" in args and "value" not in args:
            args["value"] = args.pop("text")
        if "value" not in args:
            return "Error: 'value' or 'text' is required for type action"
        return browser_tool.type(**args)
    else:
        return f"Unknown action: {action}"

browser_tool_lc = StructuredTool.from_function(
    func=browser_action,
    name="browser_action",
    description="Perform a browser action. 'action' must be 'goto', 'click', or 'type'. 'args' must contain: for goto: {'url': '...'}, for click: {'selector': '...'}, for type: {'selector': '...', 'value': '...'}. For Google search, use selector 'textarea[name=\"q\"]' or '[name=\"q\"]' for the search box.",
    args_schema=BrowserActionInput
)
tools = [browser_tool_lc]

# ---------- LangChain LLM Model ----------

llm = ChatOpenAI(model=MODEL, temperature=0)

# ---------- LangChain Agent ----------

agent = initialize_agent(
    tools,
    llm,
    agent=AgentType.OPENAI_FUNCTIONS,
    verbose=True  # Enables logging and transparency
)

# ---------- Plan save/load ----------

def save_plan(steps: List[Dict[str, Any]], path: str = PLAN_PATH):
    with open(path, "w") as f:
        json.dump(steps, f, indent=2)
    print(f"[PLAN] saved {len(steps)} steps to {path}")

def load_plan(path: str = PLAN_PATH) -> Optional[List[Dict[str, Any]]]:
    if not os.path.exists(path):
        return None
    with open(path, "r") as f:
        return json.load(f)

# ---------- Helper Functions ----------

def extract_action_from_output(output: str):
    """Extract structured action from agent output."""
    # Try to extract JSON code block from output
    match = re.search(r"```json\s*([\s\S]+?)```", output)
    if match:
        try:
            action = json.loads(match.group(1))
            return action
        except Exception:
            pass
    # Fallback: try to parse any JSON in the output
    match = re.search(r"({\s*\"action\"[\s\S]+})", output)
    if match:
        try:
            action = json.loads(match.group(1))
            return action
        except Exception:
            pass
    return None

# ---------- Agent state, nodes, and graph (LangGraph) ----------

from typing import TypedDict

class AgentState(TypedDict, total=False):
    goal: str
    replay_mode: bool
    plan: List[Dict[str, Any]]
    step_i: int
    steps_taken: List[Dict[str, Any]]
    observation: str
    done: bool
    memory: List[str]
    error_count: int  # Add error counter

def init_state_node(state: AgentState) -> AgentState:
    st = dict(state)
    print(f"[INIT_NODE] Starting with replay_mode: {st.get('replay_mode')}")
    st.setdefault("steps_taken", [])
    st.setdefault("memory", [])
    st.setdefault("step_i", 0)
    st.setdefault("error_count", 0)  # Initialize error count
    if st.get("replay_mode"):
        loaded = load_plan()
        if loaded:
            st["plan"] = loaded
            st["memory"].append(f"Loaded plan with {len(loaded)} steps")
            print(f"[INIT_NODE] Loaded plan with {len(loaded)} steps")
        else:
            st["memory"].append("No saved plan found; switching to LLM mode")
            st["replay_mode"] = False
            st["plan"] = []
            print("[INIT_NODE] No saved plan found; switching to LLM mode")
    else:
        st.setdefault("plan", [])
        print("[INIT_NODE] LLM mode activated")
    return st

def decide_and_act_node(state: AgentState) -> AgentState:
    st = dict(state)
    if st.get("replay_mode"):
        plan = st.get("plan", [])
        i = st.get("step_i", 0)
        print(f"[AGENT_NODE] Replay mode: step {i}/{len(plan)}")
        if i < len(plan):
            act = plan[i]
            st["memory"].append(f"Replaying step {i+1}/{len(plan)}: {act}")
            st["step_i"] = i + 1
            # Execute the action using the browser_action function (which handles 'text' vs 'value')
            try:
                result = browser_action(act["action"], act["args"])
                st["observation"] = str(result)
                st["memory"].append(f"Action OK: {result}")
                st["steps_taken"].append(act)
            except Exception as e:
                st["observation"] = f"error:{e}"
                st["memory"].append(f"Action FAILED: {e}")
                print(f"[AGENT_NODE] Action failed: {e}")
                st["replay_mode"] = False
                st["memory"].append("Replay failed; switching to LLM mode")
        else:
            st["memory"].append("Replay plan exhausted")
    else:
        goal = st.get("goal", "")
        obs = st.get("observation", "")
        prompt = (
            "You MUST call the browser_action tool to perform the next browser action. "
            "Do not just describe what to do - actually call the tool! "
            "Available actions: 'goto', 'click', 'type'. "
            "For Google search box, try selectors: 'textarea[name=\"q\"]', '[name=\"q\"]', or '#APjFqb'. "
            f"Goal: {goal}\nCurrent observation: {obs}\n"
            "Call the browser_action tool now to perform the next step."
        )
        try:
            # Use invoke instead of run to get tool calls
            result = agent.invoke({"input": prompt})
            output_text = result.get("output", "")
            st["observation"] = str(output_text)
            st["memory"].append(f"Agent result: {output_text}")
            
            # The actual action should have been executed by the tool call
            # Parse any action from the output for saving the plan
            action = extract_action_from_output(output_text)
            if action and "action" in action and "args" in action:
                st["steps_taken"].append(action)
            else:
                # If we can't parse, try to extract from intermediate steps
                intermediate_steps = result.get("intermediate_steps", [])
                if intermediate_steps:
                    # Get the last tool call
                    last_step = intermediate_steps[-1]
                    if len(last_step) >= 2:
                        tool_input = last_step[0].tool_input if hasattr(last_step[0], 'tool_input') else {}
                        if tool_input:
                            st["steps_taken"].append(tool_input)
                        else:
                            st["steps_taken"].append({"action": "unknown", "args": {"raw": output_text}})
                else:
                    st["steps_taken"].append({"action": "unknown", "args": {"raw": output_text}})
            
            print(f"[AGENT_NODE] Agent result: {output_text}")
        except Exception as e:
            st["memory"].append(f"Agent error: {e}")
            print(f"[AGENT_NODE] Agent error: {e}")
            st["error_count"] = st.get("error_count", 0) + 1
            if st["error_count"] >= 3:  # Stop after 3 consecutive errors
                st["done"] = True
                st["memory"].append("Too many errors, stopping agent")
                print("[AGENT_NODE] Too many errors, stopping agent")
    return st

def check_done_node(state: AgentState) -> AgentState:
    st = dict(state)
    obs = st.get("observation", "")
    steps_taken = len(st.get("steps_taken", []))
    memory = st.get("memory", [])
    print(f"[CHECK_NODE] obs: {obs}, steps_taken: {steps_taken}")

    # Check for successful completion - need both navigation AND search
    has_visited_google = "google.com" in obs.lower()
    has_searched_openai = "OpenAI" in obs or "openai" in obs.lower()
    has_typed_search = "typed:" in obs or "type" in obs.lower()

    # More specific success indicators - require actual search completion
    success_indicators = [
        has_visited_google and has_searched_openai and has_typed_search,
        "title:OpenAI" in obs,
        "search?q=" in obs and "OpenAI" in str(memory),
    ]

    replay_done = (st.get("replay_mode") and st.get("step_i", 0) >= len(st.get("plan", [])))
    max_steps_reached = steps_taken >= 10

    if any(success_indicators):
        st["done"] = True
        st["memory"].append(f"Checker: done=True (search workflow completed)")
        print("[CHECK_NODE] Setting done=True (search workflow completed)")
    elif replay_done:
        st["done"] = True
        st["memory"].append(f"Checker: done=True (replay complete)")
        print("[CHECK_NODE] Setting done=True (replay complete)")
    elif max_steps_reached:
        st["done"] = True
        st["memory"].append(f"Checker: done=True (max steps {steps_taken} reached)")
        print("[CHECK_NODE] Setting done=True (max steps reached)")
    else:
        st["done"] = False
        st["memory"].append(f"Checker: done=False (step {steps_taken}/10, google:{has_visited_google}, search:{has_searched_openai})")
        print(f"[CHECK_NODE] Setting done=False (step {steps_taken}/10)")
    return st

def save_plan_node(state: AgentState) -> AgentState:
    st = dict(state)
    if st.get("done") and not st.get("replay_mode"):
        steps = st.get("steps_taken", [])
        if steps:
            save_plan(steps)
            st["memory"].append(f"Saved plan with {len(steps)} steps")
    return st

# ---------- LangGraph Wiring ----------

g = StateGraph(AgentState)
g.add_node("init", init_state_node)
g.add_node("decide_and_act", decide_and_act_node)
g.add_node("check", check_done_node)
g.add_node("save", save_plan_node)
g.set_entry_point("init")

def route_after_init(state: AgentState):
    return "decide_and_act"

g.add_conditional_edges("init", route_after_init, {"decide_and_act": "decide_and_act"})
g.add_edge("decide_and_act", "check")

def route_after_check(state: AgentState):
    if state.get("done"):
        route = "save"
    else:
        route = "decide_and_act"
    print(f"[ROUTING] after_check: done={state.get('done')}, replay_mode={state.get('replay_mode')} -> {route}")
    return route

g.add_conditional_edges("check", route_after_check, {"save": "save", "decide_and_act": "decide_and_act"})
g.add_edge("save", END)

app = g.compile()

# ---------- Demo helpers and main ----------
def run_learning_demo():
    print("\n=== FIRST RUN: Learn plan using LLM planner ===")
    state: AgentState = {
        "goal": "Navigate to Google.com and search for 'OpenAI'",
        "replay_mode": False,
        "observation": "",
        "steps_taken": [],
        "memory": []
    }
    print(f"Starting with goal: {state['goal']}")
    out = app.invoke(state)
    print("\nFINAL:", {k: v for k, v in out.items() if k in ("done", "observation", "step_i")})
    print(f"Steps taken: {len(out.get('steps_taken', []))}")
    print("MEMORY:")
    for m in out["memory"][-10:]:
        print(" -", m)
    if out.get("steps_taken"):
        print("\nSTEPS TAKEN:")
        for i, step in enumerate(out["steps_taken"], 1):
            print(f"  {i}. {step}")

def run_replay_demo():
    print("\n=== SECOND RUN: Replay saved plan without LLM ===")
    state: AgentState = {
        "goal": "Navigate to Google.com and search for 'OpenAI'",
        "replay_mode": True,
        "observation": "",
        "steps_taken": [],
        "memory": []
    }
    out = app.invoke(state)
    print("\nFINAL:", {k: v for k, v in out.items() if k in ("done", "observation", "step_i")})
    print("MEMORY:")
    for m in out["memory"][-10:]:
        print(" -", m)

if __name__ == "__main__":
    try:
        run_learning_demo()
        time.sleep(1)
        run_replay_demo()
    finally:
        browser_tool.close()