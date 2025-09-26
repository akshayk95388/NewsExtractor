"""
playwright_langgraph_agent.py

Requirements:
  pip install openai pydantic playwright langgraph
  playwright install
ENV:
  OPENAI_API_KEY required
"""

from __future__ import annotations
import json
import os
import time
from typing import List, Dict, Any, Optional, Literal
from pydantic import BaseModel, Field, ValidationError, root_validator
import openai
from dotenv import load_dotenv

# LangGraph
from langgraph.graph import StateGraph, END

# Playwright sync API
from playwright.sync_api import sync_playwright, Page, Browser, TimeoutError as PWTimeout

# ---------- Configuration ----------
load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise RuntimeError("Set OPENAI_API_KEY in environment to use planner.")

# Initialize OpenAI client (new v1.0+ syntax)
from openai import OpenAI
client = OpenAI(api_key=OPENAI_API_KEY)

PLAN_PATH = "saved_plan.json"
MODEL = "gpt-4o-mini"  # change if needed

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
            # simple observation: return current url + title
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
            self._page.fill(selector, value, timeout=self._timeout)
            return "OK"
        except PWTimeout as e:
            raise RuntimeError(f"Playwright timeout/type error on {selector}: {e}")

    def snapshot_dom_snippet(self, selector: Optional[str] = None) -> str:
        # Small helper to return text content or title if selector absent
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

# ---------- Planner: OpenAI function-calling ----------

# JSON Schema for the function to present to the model.
FUNCTIONS = [
    {
        "name": "plan_action",
        "description": "Return the single next browser action (goto/click/type) the agent should take. Respond with valid JSON matching the schema.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["goto", "click", "type"],
                    "description": "Type of browser action to perform."
                },
                "args": {
                    "type": "object",
                    "description": "Arguments for the action.",
                    "oneOf": [
                        {
                            "properties": {
                                "url": {"type": "string"}
                            },
                            "required": ["url"]
                        },
                        {
                            "properties": {
                                "selector": {"type": "string"}
                            },
                            "required": ["selector"]
                        },
                        {
                            "properties": {
                                "selector": {"type": "string"},
                                "value": {"type": "string"}
                            },
                            "required": ["selector", "value"]
                        }
                    ]
                }
            },
            "required": ["action", "args"]
        }
    }
]

def call_planner_function(goal: str, observation: str, history: List[str]) -> Action:
    """
    Calls OpenAI ChatCompletion with a function schema and returns a validated Action.
    - goal: high level goal (string)
    - observation: last observation text (small DOM snippets)
    - history: simple list of prior steps or notes
    """
    system = (
        "You are a deterministic planning assistant that returns EXACTLY one next browser action "
        "encoded as a JSON object (action + args). The allowed actions are: goto, click, type. "
        "Use 'goto' with a url, 'click' with a selector, 'type' with selector+value. "
        "Do NOT include commentary—use the function calling feature. "
        "For Google searches: 1) goto google.com, 2) click search box (selector: 'textarea[name=\"q\"]' or 'input[name=\"q\"]'), 3) type the search term. "
        "Make decisions step by step - don't skip the intermediate steps."
    )

    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": f"Goal: {goal}\nObservation: {observation}\nHistory: {json.dumps(history[-10:])}"}
    ]

    # New OpenAI v1.0+ syntax
    resp = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=[{
            "type": "function",
            "function": FUNCTIONS[0]
        }],
        tool_choice={"type": "function", "function": {"name": "plan_action"}},
        temperature=0.0,
        max_tokens=200
    )

    choice = resp.choices[0]
    
    # Check for tool calls (new v1.0+ format)
    if choice.message.tool_calls:
        tool_call = choice.message.tool_calls[0]
        if tool_call.function.name == "plan_action":
            try:
                parsed = json.loads(tool_call.function.arguments)
                action = Action(**parsed)
                return action
            except (json.JSONDecodeError, ValidationError) as e:
                raise RuntimeError(f"Failed to parse tool call: {e}\nArgs: {tool_call.function.arguments}")
    
    # Fallback: try to parse from content
    raw = choice.message.content or ""
    return parse_action_from_text(raw)

def parse_action_from_text(text: str) -> Action:
    """Attempt to extract JSON blob from text and validate."""
    try:
        # find first { ... } in text
        start = text.find("{")
        if start == -1:
            raise ValueError("No JSON found")
        sub = text[start:]
        parsed = json.loads(sub)
        return Action(**parsed)
    except Exception as e:
        raise RuntimeError(f"Failed to parse planner output: {e}\nText was: {text}")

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

# ---------- Agent state, nodes, and graph (LangGraph) ----------

from typing import TypedDict
from dotenv import load_dotenv

class AgentState(TypedDict, total=False):
    goal: str
    replay_mode: bool
    plan: List[Dict[str, Any]]
    step_i: int
    steps_taken: List[Dict[str, Any]]
    observation: str
    done: bool
    memory: List[str]
    next_action: Dict[str, Any]  # Add this field explicitly

# Initialize browser tool (single instance reused across graph run)
# NOTE: We open Playwright browser when the script runs and close at the end.
browser_tool = BrowserTool(headless=False)

def init_state_node(state: AgentState) -> AgentState:
    st = dict(state)
    print(f"[INIT_NODE] Starting with replay_mode: {st.get('replay_mode')}")
    st.setdefault("steps_taken", [])
    st.setdefault("memory", [])
    st.setdefault("step_i", 0)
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

def decide_next_node(state: AgentState) -> AgentState:
    st = dict(state)
    print(f"[DECIDE_NODE] Called with replay_mode: {st.get('replay_mode')}")
    
    # Use the function-calling planner to get the next action
    if st.get("replay_mode"):
        st["memory"].append("decide_next_node skipped due to replay_mode")
        print("[DECIDE_NODE] Skipping due to replay_mode")
        return st
    
    goal = st.get("goal", "")
    obs = st.get("observation", "")
    history = st.get("memory", [])
    
    print(f"[DECIDE_NODE] Planning with goal: {goal}")
    print(f"[DECIDE_NODE] Current observation: {obs}")
    
    try:
        action = call_planner_function(goal=goal, observation=obs, history=history)
        st["next_action"] = action.model_dump()  # Fixed deprecation warning
        st["memory"].append(f"Planner returned: {st['next_action']}")
        print(f"[DECIDE_NODE] Action planned: {st['next_action']}")
    except Exception as e:
        st["memory"].append(f"Planner error: {e}")
        print(f"[DECIDE_NODE] Planner error: {e}")
        # fallback: mark done to avoid infinite loop
        st["done"] = True
    return st

def act_node(state: AgentState) -> AgentState:
    st = dict(state)
    act = None
    
    print(f"[ACT_NODE] replay_mode: {st.get('replay_mode')}, step_i: {st.get('step_i', 0)}")
    
    if st.get("replay_mode"):
        plan = st.get("plan", [])
        i = st.get("step_i", 0)
        print(f"[ACT_NODE] Replay mode: step {i}/{len(plan)}")
        if i < len(plan):
            act = plan[i]
            st["memory"].append(f"Replaying step {i+1}/{len(plan)}: {act}")
            st["step_i"] = i + 1
        else:
            st["memory"].append("Replay plan exhausted")
            act = None
    else:
        na = st.get("next_action")
        print(f"[ACT_NODE] LLM mode: next_action = {na}")
        if na:
            act = na
            st["steps_taken"] = st.get("steps_taken", []) + [act]
            st["memory"].append(f"Recorded new step: {act}")

    if not act:
        print("[ACT_NODE] No action to perform")
        st["observation"] = st.get("observation", "") + " | no_action"
        return st

    print(f"[ACT_NODE] Executing action: {act}")
    
    # Validate the action using Pydantic to ensure safe args
    try:
        validated = Action(**act)
    except ValidationError as e:
        st["memory"].append(f"Action validation failed: {e}")
        # if validation fails during replay, switch off replay and try LLM later
        if st.get("replay_mode"):
            st["replay_mode"] = False
            st["memory"].append("Switching to LLM due to invalid replay action")
        return st

    # Execute action via Playwright-backed tool
    try:
        name = validated.action
        args = validated.args
        result = None
        if name == "goto":
            result = browser_tool.goto(**args)  # args contains 'url'
        elif name == "click":
            result = browser_tool.click(**args)
        elif name == "type":
            result = browser_tool.type(**args)
        else:
            raise RuntimeError(f"Unsupported action at runtime: {name}")

        # Update observation with small DOM snapshot (title or selector text)
        obs_snapshot = ""
        if name == "goto":
            # browser_tool.goto returned JSON with url & title
            try:
                j = json.loads(result)
                obs_snapshot = f"visited:{j.get('url')}|title:{j.get('title')}"
            except Exception:
                obs_snapshot = f"visited:{result}"
        elif name == "click":
            obs_snapshot = f"click:{args.get('selector')}"
        elif name == "type":
            obs_snapshot = f"typed:{args.get('selector')}"
        st["observation"] = obs_snapshot
        st["memory"].append(f"Action OK: {obs_snapshot}")
        print(f"[ACT_NODE] Action successful: {obs_snapshot}")
    except Exception as e:
        st["observation"] = f"error:{e}"
        st["memory"].append(f"Action FAILED: {e}")
        print(f"[ACT_NODE] Action failed: {e}")
        # If replay failed, switch to LLM next iteration
        if st.get("replay_mode"):
            st["replay_mode"] = False
            st["memory"].append("Replay failed; switching to LLM mode")
    return st

def check_done_node(state: AgentState) -> AgentState:
    st = dict(state)
    obs = st.get("observation", "")
    steps_taken = len(st.get("steps_taken", []))
    memory = st.get("memory", [])
    
    print(f"[CHECK_NODE] obs: {obs}, steps_taken: {steps_taken}")
    
    # Check for successful completion - need both navigation AND search
    has_visited_google = any("visited:" in mem and "google.com" in mem.lower() for mem in memory)
    has_searched_openai = any("OpenAI" in mem for mem in memory)
    has_typed_search = any("typed:" in mem for mem in memory)
    
    # More specific success indicators - require actual search completion
    success_indicators = [
        has_visited_google and has_searched_openai and has_typed_search,  # Complete workflow
        "title:OpenAI" in obs,  # Reached OpenAI search results
        "search?q=" in obs and "OpenAI" in str(memory),  # On search results page
    ]
    
    # Replay mode completion check
    replay_done = (st.get("replay_mode") and st.get("step_i", 0) >= len(st.get("plan", [])))
    
    # Fallback: stop after 10 steps to avoid infinite loop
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

# Graph wiring
g = StateGraph(AgentState)
g.add_node("init", init_state_node)
g.add_node("decide", decide_next_node)
g.add_node("act", act_node)
g.add_node("check", check_done_node)
g.add_node("save", save_plan_node)
g.set_entry_point("init")

# Conditional routing
def route_after_init(state: AgentState):
    route = "act" if state.get("replay_mode") else "decide"
    print(f"[ROUTING] after_init: replay_mode={state.get('replay_mode')} -> {route}")
    return route

g.add_conditional_edges("init", route_after_init, {"act": "act", "decide": "decide"})
g.add_edge("decide", "act")
g.add_edge("act", "check")

def route_after_check(state: AgentState):
    if state.get("done"):
        route = "save"
    else:
        route = "act" if state.get("replay_mode") else "decide"
    print(f"[ROUTING] after_check: done={state.get('done')}, replay_mode={state.get('replay_mode')} -> {route}")
    return route

g.add_conditional_edges("check", route_after_check, {"save": "save", "decide": "decide", "act": "act"})
g.add_edge("save", END)

app = g.compile()

# ---------- Demo helpers and main ----------
def run_learning_demo():
    print("\n=== FIRST RUN: Learn plan using LLM planner ===")
    state: AgentState = {
        # "goal": "Navigate to Google.com and search for 'OpenAI'",
        "goal": "Navigate to Twitter(x) and try to log in using 'xyz' as both username and password and then press the submit button",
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
    for m in out["memory"][-10:]:  # Show last 10 memory items
        print(" -", m)
    
    # Show the steps that were taken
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
    for m in out["memory"][-10:]:  # Show last 10 memory items
        print(" -", m)

if __name__ == "__main__":
    try:
        run_learning_demo()
        # small delay to ensure browser stability
        time.sleep(1)
        run_replay_demo()
    finally:
        # cleanup playwright browser
        browser_tool.close()
