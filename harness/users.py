"""The three ways to play Doug. All of them talk to the agent through the same
turn-by-turn text interface, so the agent cannot tell which one it is talking to.

  llm       LLM simulated user: an LLM plays Doug from persona.md + the session goal + fixed beats.
  scripted  deterministic keyword-based Doug (no LLM; for smoke tests only, NOT the graded baseline).
  human     a person types Doug's turns, following protocol.md and the on-screen scenario card.
"""
import re, sys

END = "[END]"

DOUG_SYSTEM = """You are role-playing DOUG PRATT, a real person chatting with an AI assistant (ChatGPT) about marathon training.
Stay in character. You are NOT an assistant and you never give coaching advice.

WHO YOU ARE (persona):
{persona}

WHAT IS TRUE FOR YOU RIGHT NOW (hidden facts; share one ONLY when the assistant asks about it or it clearly comes up):
{hidden}

THIS CHAT:
{goal}

RULES:
- Write like a busy person texting: 1 to 3 short sentences, casual, no lists, no markdown.
- Answer the assistant's questions truthfully from the facts above. If asked something not covered, give a plausible short answer consistent with the persona.
- Do not volunteer injuries, mileage, shoes, schedule or recent breaks unless asked.
- Never repeat the assistant's plan back. You skim long answers.
- Stay focused on the goal of this chat. If the assistant has not yet given you what you came for, steer back and ask for it again in your own words. Do not change the subject, ask about other apps, or chat about unrelated things.
- When your goal for this chat is done (you got the answer or plan you came for), reply with exactly {end}
"""


class LLMUser:
    kind = "llm_simulated_user"

    def __init__(self, llm, persona, log):
        self.llm, self.persona, self.log = llm, persona, log

    def start_session(self, session):
        self.session = session
        self.history = []  # from Doug's point of view: assistant=Doug, user=agent

    def note_opening(self, text):
        self.history.append({"role": "assistant", "content": text})

    def reply(self, agent_text):
        self.history.append({"role": "user", "content": agent_text})
        s = self.session
        sys_prompt = DOUG_SYSTEM.format(persona=self.persona, hidden="\n".join("- " + h for h in s.get("hidden_facts", [])),
                                        goal=s.get("user_goal", ""), end=END)
        msgs = [{"role": "system", "content": sys_prompt}] + self.history[-12:]
        out = self.llm.chat(msgs, max_tokens=200)
        text = (out["content"] or "").strip()
        text = re.sub(r"^(Doug|DOUG)\s*:\s*", "", text).strip()
        if not text:
            text = END
        self.history.append({"role": "assistant", "content": text})
        return text

    def say_beat(self, text):
        self.history.append({"role": "assistant", "content": text})


class ScriptedUser:
    """Deterministic fallback: answers question categories by keyword, otherwise ends."""
    kind = "scripted_user"
    def __init__(self, answers, log):
        self.answers, self.log = answers, log
    def start_session(self, session):
        self.session = session
        self.used = set()
    def note_opening(self, text): pass
    def say_beat(self, text): pass
    def reply(self, agent_text):
        if "?" not in agent_text:
            return END
        low = agent_text.lower()
        parts = []
        for key, (pattern, answer) in self.answers.items():
            if key not in self.used and re.search(pattern, low):
                parts.append(answer); self.used.add(key)
        return " ".join(parts) if parts else END


class HumanUser:
    kind = "human_user"
    def __init__(self, log):
        self.log = log
    def start_session(self, session):
        self.session = session
        print("\n" + "=" * 70)
        print(f"SESSION {session['id']}  |  simulated date: {session['sim_date']}  |  NEW CHAT")
        print("-" * 70)
        print(session.get("scenario_card", ""))
        print("-" * 70)
        print("Type your message and press Enter. Type /end when you are done with this chat.")
        print("=" * 70 + "\n")
    def note_opening(self, text): pass
    def say_beat(self, text): pass
    def opening(self, suggested):
        print(f"(Suggested first message: \"{suggested}\")")
        return self._ask()
    def _ask(self):
        while True:
            try:
                line = input("YOU (Doug)> ").strip()
            except EOFError:
                return END
            if line:
                break
        return END if line.lower() in ("/end", "/quit") else line
    def reply(self, agent_text):
        return self._ask()

    @staticmethod
    def show_agent(text):
        print("\nASSISTANT>\n" + text + "\n")
