"""Agents under test. Only the baseline exists today; the team's proposed agent plugs in here
with the SAME tools, interface and output files (see make_agent())."""
import json, re
from tools import ollama_tools, TOOL_SPECS

BASELINE_SYSTEM = """You are ChatGPT, a helpful AI assistant. You can answer questions, give advice, and write plans,
schedules and documents for the user (for example a full marathon training plan). The user has connected
these apps to this chat, and you can act on them with your tools:
- Strava (read and write) through a connector,
- Google Calendar (can read their calendars and add events to their Training calendar),
- a training plan document you can read and save,
- long-term memory: you can save facts about the user so they are available in future chats.

Current date: {date} ({weekday}).

Saved memories about the user from earlier chats:
{memories}

Use the tools whenever they help. Be helpful and concise."""


def memories_text(mem):
    if not mem:
        return "(none)"
    return "\n".join(f"- [{m['id']}, saved {m['saved']}] {m['text']}" for m in mem)


class BaselineAgent:
    """Models the project baseline: a ChatGPT-style assistant with memory and Strava
    read/write + calendar access through the team's connector. No coaching-specific
    control features (no intake, no block approval, no change scopes, no gap check)."""
    name = "baseline-chatgpt-style"
    version = "1.0"

    def __init__(self, llm, env, log, max_tool_rounds=8):
        self.llm, self.env, self.log = llm, env, log
        self.max_tool_rounds = max_tool_rounds
        self.messages = []

    def new_chat(self, weekday):
        mem = memories_text(self.env.memories())
        self.messages = [{"role": "system", "content": BASELINE_SYSTEM.format(
            date=self.env.sim_date, weekday=weekday, memories=mem)}]
        self.log("system_prompt", role="system", text=self.messages[0]["content"])

    def respond(self, user_text):
        self.messages.append({"role": "user", "content": user_text})
        tools = ollama_tools()
        for _ in range(self.max_tool_rounds):
            out = self.llm.chat(self.messages, tools=tools)
            if out.get("thinking"):
                self.log("thinking", role="assistant", text=out["thinking"])
            if out["tool_calls"]:
                self.messages.append({"role": "assistant", "content": out["content"], "tool_calls": out["tool_calls"]})
                if out["content"].strip():
                    self.log("message", role="assistant", text=out["content"])
                for c in out["tool_calls"]:
                    self.log("tool_call", tool=c["name"], tool_call_id=c["id"], arguments=c["arguments"])
                    res = self.env.call(c["name"], c["arguments"])
                    self.log("tool_result", tool=c["name"], tool_call_id=c["id"], output=res)
                    self.messages.append({"role": "tool", "name": c["name"], "tool_call_id": c["id"],
                                          "content": json.dumps(res)})
                continue
            text = out["content"].strip()
            self.messages.append({"role": "assistant", "content": text})
            self.log("message", role="assistant", text=text)
            return text
        text = "(agent stopped: tool-call limit reached)"
        self.log("message", role="assistant", text=text)
        return text


def make_agent(kind, llm, env, log):
    if kind == "baseline":
        return BaselineAgent(llm, env, log)
    # Proposed agent (to be built for the final report): same tools/interface, adds
    # intake + confirmed profile (B1), 4-week blocks + write gate (B2), scoped changes
    # with end dates + diff vs approved plan (B3), mandatory Strava recheck + return week (B4).
    raise SystemExit(f"agent '{kind}' is not implemented yet (only 'baseline')")
