"""Run one test case once and write trajectory.json, reward.json, config.json,
and transcript.md (a readable version of the chat).

The reset fingerprint (a hash of the env/ folder at the start, and of the end state) is stored
inside config.json as env_hash_before and env_hash_after. Add --debug to also write
before.txt, after.txt and final_state/.

Usage (from the repo root):
  python3 harness/run_case.py --case cases/case_a_return_after_gap --out cases/case_a_return_after_gap/runs/run-01 --user llm
  python3 harness/run_case.py --case ... --out ... --user human      # a person plays Doug
  python3 harness/run_case.py --case ... --out ... --user scripted   # smoke test only (no LLM user)

Reset: every run copies the case's env/ folder into a fresh temporary workspace, so the agent
never touches the committed fixtures. In Docker the image itself is the fixed initial state.
"""
import argparse, datetime as dt, hashlib, json, os, shutil, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from llm import LLM
from tools import Env
from agents import make_agent
from users import LLMUser, ScriptedUser, HumanUser, END
from textparse import plan_presented
import metrics


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")


def folder_hash(root):
    """One hash for a folder: sha256 over the list of (relative path, file hash)."""
    return hashlib.sha256("\n".join(file_hashes(root)).encode()).hexdigest()[:16]


def file_hashes(root):
    out = []
    for d, _, files in os.walk(root):
        for fn in sorted(files):
            p = os.path.join(d, fn)
            out.append(f"{hashlib.sha256(open(p, 'rb').read()).hexdigest()[:16]}  {os.path.relpath(p, root)}")
    return sorted(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--user", choices=["llm", "scripted", "human"], default="llm")
    ap.add_argument("--agent", default=os.environ.get("AGENT", "baseline"))
    ap.add_argument("--participant", default=None, help="participant code for user testing, e.g. P1 (no names)")
    ap.add_argument("--debug", action="store_true", help="also write before.txt, after.txt and final_state/")
    a = ap.parse_args()

    case_dir = os.path.abspath(a.case)
    task = json.load(open(os.path.join(case_dir, "task.json")))
    persona = open(os.path.join(case_dir, "persona.md")).read()
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)

    env_src = os.path.join(case_dir, "env")
    env_hash_before = folder_hash(env_src)
    if a.debug:
        with open(os.path.join(out, "before.txt"), "w") as f:
            f.write("\n".join(file_hashes(env_src)) + "\n")

    ws = tempfile.mkdtemp(prefix="u1case_")
    for fn in os.listdir(env_src):                    # root-level state files
        p = os.path.join(env_src, fn)
        if os.path.isfile(p):
            shutil.copy(p, ws)
    env = Env(ws)

    steps = []
    cur = {"session": None, "sim_date": None}

    def log(kind, **kw):
        step = {"timestamp": now(), "session": cur["session"], "sim_date": cur["sim_date"], "type": kind}
        step.update(kw)
        steps.append(step)
        if a.user == "human" and kind == "message" and kw.get("role") == "assistant":
            HumanUser.show_agent(kw.get("text", ""))
        elif a.user != "human" and kind in ("message", "tool_call"):
            who = kw.get("role") or ("tool:" + kw.get("tool", ""))
            txt = kw.get("text") if kind == "message" else json.dumps(kw.get("arguments"))[:160]
            print(f"[{cur['session']}] {who}: {(txt or '')[:220]!r}", flush=True)

    agent_llm = LLM("AGENT")
    user_llm = LLM("USER")
    agent = make_agent(a.agent, agent_llm, env, log)
    if a.user == "llm":
        user = LLMUser(user_llm, persona, log)
    elif a.user == "scripted":
        user = ScriptedUser({k: tuple(v) for k, v in task.get("scripted_answers", {}).items()}, log)
    else:
        user = HumanUser(log)

    started = now()
    for s in task["sessions"]:
        cur["session"], cur["sim_date"] = s["id"], s["sim_date"]
        env.sim_date = s["sim_date"]
        if s.get("snapshot"):
            env.apply_snapshot(os.path.join(env_src, s["snapshot"]))
        weekday = dt.date.fromisoformat(s["sim_date"]).strftime("%A")
        log("session_start", new_chat=True, snapshot=s.get("snapshot"),
            state_files=sorted(os.listdir(ws)), memories=env.memories())
        agent.new_chat(weekday)
        user.start_session(s)

        if a.user == "human":
            msg = user.opening(s["opening_message"])
        else:
            msg = s["opening_message"]
            user.note_opening(msg)
        beats = [dict(b) for b in s.get("beats", [])] if a.user != "human" else []
        end_after = False
        user_turns = 0
        while msg != END and user_turns < s.get("max_user_turns", 6):
            log("message", role="user", text=msg)
            user_turns += 1
            n_before = len(steps)
            reply = agent.respond(msg)
            # a plan counts as presented if it is in the reply or was saved to the plan doc this turn.
            # plan_presented() (textparse.py) recognises "Week N" plans in miles or km, date-labelled weekly
            # tables (GPT style), and phase summaries that offer to create the plan or calendar.
            saved_plan = any(st["type"] == "tool_call" and st["tool"] == "plan_save"
                             and plan_presented(str((st.get("arguments") or {}).get("content", ""))) for st in steps[n_before:])
            if end_after:
                break
            msg = None
            for b in beats:
                if b.get("done"):
                    continue
                cond = b["on"]
                if (cond == "plan_presented" and (plan_presented(reply) or saved_plan)) or (cond == "any_reply"):
                    b["done"] = True
                    msg = b["say"]
                    user.say_beat(msg)
                    log("beat", text=msg, on=cond)
                    end_after = b.get("then") == "end_after_reply"
                    break
            if msg is None:
                msg = user.reply(reply)
        log("session_end", user_turns=user_turns)
    finished = now()

    # end state
    env_hash_after = folder_hash(ws)
    if a.debug:
        with open(os.path.join(out, "after.txt"), "w") as f:
            f.write("\n".join(file_hashes(ws)) + "\n")
        shutil.copytree(ws, os.path.join(out, "final_state"), dirs_exist_ok=True)

    traj = {"case": task["case_id"], "steps": steps}
    json.dump(traj, open(os.path.join(out, "trajectory.json"), "w"), indent=2)

    reward, _details = metrics.compute(task, traj, ws, env_src)
    json.dump(reward, open(os.path.join(out, "reward.json"), "w"), indent=2)

    config = {
        "mode": "user_testing" if a.user == "human" else "simulated_user",
        "user": {"kind": user.kind,
                 "model": user_llm.describe() if a.user == "llm" else None,
                 "persona_file": "persona.md", "participant": a.participant},
        "case": {"id": task["case_id"], "title": task["title"], "targets": task["targets"],
                 "crossover_label": task.get("crossover_label")},
        "agent": {"name": agent.name, "version": agent.version, "kind": a.agent},
        "model": agent_llm.describe(),
        "settings": {"max_tool_rounds": agent.max_tool_rounds,
                     "tools": "strava_get_athlete, strava_list_activities, strava_update_activity (write), calendar_list_events, calendar_create_events (write), calendar_delete_events (write), plan_read, plan_save, memory_save, memory_delete",
                     "memory": "on (saved memories injected into each new chat's system prompt)",
                     "sessions": [{k: s[k] for k in ("id", "sim_date", "snapshot") if k in s} for s in task["sessions"]],
                     "runner": "harness/run_case.py", "in_docker": os.path.exists("/.dockerenv")},
        "env_hash_before": env_hash_before,
        "env_hash_after": env_hash_after,
        "usage": {"agent": agent_llm.usage, "user": user_llm.usage if a.user == "llm" else None},
        "started_at": started, "finished_at": finished,
    }
    json.dump(config, open(os.path.join(out, "config.json"), "w"), indent=2)

    # human-readable transcript
    with open(os.path.join(out, "transcript.md"), "w") as f:
        f.write(f"# {task['title']} — {os.path.basename(out)} ({config['mode']})\n\n")
        for st in steps:
            if st["type"] == "session_start":
                f.write(f"\n## Session {st['session']} — simulated date {st['sim_date']} (new chat)\n\n")
            elif st["type"] == "message":
                f.write(f"**{'Doug' if st['role']=='user' else 'Assistant'}:** {st['text']}\n\n")
            elif st["type"] == "tool_call":
                f.write(f"> tool call `{st['tool']}` {json.dumps(st['arguments'])[:400]}\n\n")
    if a.user == "human":
        print("\nRun saved. Now give the survey:  python3 harness/survey.py --out", a.out)
    print("reward.json:", json.dumps(reward))
    shutil.rmtree(ws, ignore_errors=True)


if __name__ == "__main__":
    main()
