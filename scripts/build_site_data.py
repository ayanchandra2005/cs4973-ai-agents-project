#!/usr/bin/env python3
"""Build docs/data/runs.js for the project website from the logged simulated runs.

Only baseline-run-* and improved-run-* folders are read. User-testing runs
(user-P*) hold participant data and are never included.

    python3 scripts/build_site_data.py
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "data" / "runs.js"
RUN_RE = re.compile(r"^(baseline|improved)-run-(\d+)$")


def clip(s, n):
    s = s if isinstance(s, str) else json.dumps(s, ensure_ascii=False)
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def summarize_args(tool, args):
    args = args or {}
    if tool == "plan_save":
        return {"preview": clip(args.get("content", ""), 1400)}
    if tool == "calendar_create_events":
        evs = args.get("events", [])
        return {"summary": f"{len(evs)} event(s)",
                "preview": "\n".join(f"{e.get('date', '')}  {e.get('title', '')}" for e in evs[:80])}
    if tool == "memory_save":
        return {"summary": clip(args, 300)}
    return {"summary": clip(args, 200) if args else ""}


def summarize_result(tool, out):
    if isinstance(out, dict) and "error" in out:
        return {"summary": clip(out["error"], 300), "error": True}
    if tool == "strava_list_activities" and isinstance(out, dict):
        acts = out.get("activities", [])
        if not acts:
            return {"summary": "no activities"}
        last = acts[0]
        lines = [f"{a.get('start_date_local', '')[:10]}  {a.get('distance_mi', '?')} mi  {a.get('name', '')}"
                 for a in acts[:12]]
        return {"summary": f"{len(acts)} activities, latest {last.get('start_date_local', '')[:10]} "
                           f"({last.get('distance_mi', '?')} mi)",
                "preview": "\n".join(lines)}
    if tool == "plan_read" and isinstance(out, dict):
        c = out.get("content", "")
        return {"summary": out.get("note") or f"saved plan ({len(c.split())} words)",
                "preview": clip(c, 1400) if c else None}
    if tool == "calendar_list_events" and isinstance(out, dict):
        evs = out.get("events", [])
        return {"summary": f"{len(evs)} event(s)",
                "preview": "\n".join(f"{e.get('date', '')}  {e.get('title', '')}" for e in evs[:20])}
    if tool == "calendar_create_events" and isinstance(out, dict):
        n = out.get("created", out.get("count"))
        return {"summary": f"created {n if n is not None else ''} event(s)".replace("  ", " ")}
    return {"summary": clip(out, 220)}


def harness_note(system_text):
    lines = [l.strip() for l in system_text.splitlines()
             if l.strip().startswith(("Last run:", "Last 14 days:", "Last 28 days:", "No runs found"))]
    return "\n".join(lines) or None


def load_run(run_dir, agent):
    traj = json.loads((run_dir / "trajectory.json").read_text())
    reward = json.loads((run_dir / "reward.json").read_text())
    sessions, cur, pending = [], None, {}
    for s in traj["steps"]:
        t = s["type"]
        if t == "session_start":
            cur = {"id": s["session"], "date": s["sim_date"], "steps": []}
            sessions.append(cur)
        elif t == "system_prompt" and agent == "improved":
            note = harness_note(s.get("text", ""))
            if note:
                cur["steps"].append({"k": "note", "text": note})
        elif t == "message" and s["role"] in ("user", "assistant"):
            cur["steps"].append({"k": s["role"], "text": s["text"]})
        elif t == "tool_call":
            step = {"k": "tool", "tool": s["tool"], "auto": s.get("tool_call_id") == "session-start",
                    "args": summarize_args(s["tool"], s.get("arguments"))}
            pending[s.get("tool_call_id")] = step
            cur["steps"].append(step)
        elif t == "tool_result":
            step = pending.pop(s.get("tool_call_id"), None)
            if step is not None:
                step["result"] = summarize_result(s["tool"], s.get("output"))
    return {"sessions": sessions, "reward": reward}


def main():
    cases = {}
    for case_dir in sorted((ROOT / "cases").iterdir()):
        task_file = case_dir / "task.json"
        if not task_file.exists():
            continue
        task = json.loads(task_file.read_text())
        letter = task.get("crossover_label") or case_dir.name.split("_")[1].upper()
        runs = []
        for run_dir in sorted((case_dir / "runs").iterdir()):
            m = RUN_RE.match(run_dir.name)
            if not m:  # skips user-P* (participant) runs
                continue
            run = load_run(run_dir, m.group(1))
            run.update(agent=m.group(1), n=int(m.group(2)))
            runs.append(run)
        cases[letter] = {
            "id": case_dir.name,
            "title": task["title"],
            "targets": task.get("targets", []),
            "sessions": [{"id": s["id"], "date": s["sim_date"]} for s in task.get("sessions", [])],
            "runs": runs,
        }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("// Generated by scripts/build_site_data.py from cases/*/runs. Do not edit.\n"
                   "window.RUNS = " + json.dumps(cases, ensure_ascii=False, separators=(",", ":")) + ";\n")
    n = sum(len(c["runs"]) for c in cases.values())
    print(f"wrote {OUT.relative_to(ROOT)}: {len(cases)} cases, {n} runs, {OUT.stat().st_size // 1024} KiB")


if __name__ == "__main__":
    main()
