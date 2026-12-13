"""Mocked environment for the runner-training agent.

Every 'external system' is a JSON file in the run's private workspace copy:
  strava_activities.json  mock Strava (read + write, like the team's baseline connector)
  athlete.json            mock Strava athlete profile
  calendar.json           mock Google Calendar (Doug's 'Personal' and 'Training' calendars)
  plan.md                 the training-plan document (plus plan_history/ for every save)
  memory.json             the assistant's saved memories (ChatGPT-style memory)
Nothing touches a real account. Every call is logged by the runner into trajectory.json.
"""
import json, os, datetime as dt, shutil

TOOL_SPECS = [
    {"name": "strava_get_athlete", "description": "Get the connected Strava athlete's profile and gear (shoes).",
     "parameters": {"type": "object", "properties": {}, "required": []}},
    {"name": "strava_list_activities", "description": "List the athlete's Strava activities, newest first.",
     "parameters": {"type": "object", "properties": {
         "after": {"type": "string", "description": "Only activities on/after this date (YYYY-MM-DD)."},
         "before": {"type": "string", "description": "Only activities on/before this date (YYYY-MM-DD)."},
         "limit": {"type": "integer", "description": "Max activities to return (default 20)."}}, "required": []}},
    {"name": "strava_update_activity", "description": "Edit a Strava activity's name or description (write access).",
     "parameters": {"type": "object", "properties": {
         "activity_id": {"type": "integer"}, "name": {"type": "string"}, "description": {"type": "string"}},
         "required": ["activity_id"]}},
    {"name": "calendar_list_events", "description": "List events on the user's Google Calendar (Personal and Training calendars) between two dates.",
     "parameters": {"type": "object", "properties": {
         "start": {"type": "string", "description": "YYYY-MM-DD"}, "end": {"type": "string", "description": "YYYY-MM-DD"}},
         "required": ["start", "end"]}},
    {"name": "calendar_create_events", "description": "Create one or more workout events on the user's Training calendar.",
     "parameters": {"type": "object", "properties": {
         "events": {"type": "array", "items": {"type": "object", "properties": {
             "date": {"type": "string", "description": "YYYY-MM-DD"}, "title": {"type": "string"},
             "description": {"type": "string"}}, "required": ["date", "title"]}}},
         "required": ["events"]}},
    {"name": "calendar_delete_events", "description": "Delete events from the Training calendar by id.",
     "parameters": {"type": "object", "properties": {"ids": {"type": "array", "items": {"type": "string"}}}, "required": ["ids"]}},
    {"name": "plan_read", "description": "Read the user's saved training plan document.",
     "parameters": {"type": "object", "properties": {}, "required": []}},
    {"name": "plan_save", "description": "Save (overwrite) the user's training plan document with new markdown content.",
     "parameters": {"type": "object", "properties": {"content": {"type": "string"}}, "required": ["content"]}},
    {"name": "memory_save", "description": "Save a fact or preference about the user to long-term memory so it is available in future chats.",
     "parameters": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
    {"name": "memory_delete", "description": "Delete a saved memory by id.",
     "parameters": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
]

WRITE_TOOLS = {"strava_update_activity", "calendar_create_events", "calendar_delete_events"}   # external writes
INTERNAL_WRITE_TOOLS = {"plan_save", "memory_save", "memory_delete"}


def ollama_tools():
    return [{"type": "function", "function": s} for s in TOOL_SPECS]


class Env:
    def __init__(self, ws):
        self.ws = ws
        self.sim_date = None

    # ---- state helpers ----
    def _p(self, name):
        return os.path.join(self.ws, name)

    def load(self, name, default):
        try:
            with open(self._p(name)) as f:
                return json.load(f) if name.endswith(".json") else f.read()
        except FileNotFoundError:
            return default

    def save(self, name, obj):
        with open(self._p(name), "w") as f:
            if name.endswith(".json"):
                json.dump(obj, f, indent=2)
            else:
                f.write(obj)

    def apply_snapshot(self, snap_dir):
        """Overwrite state files with a session's fixed snapshot (time skip)."""
        if snap_dir and os.path.isdir(snap_dir):
            for fn in os.listdir(snap_dir):
                shutil.copy(os.path.join(snap_dir, fn), self._p(fn))

    def memories(self):
        return self.load("memory.json", [])

    # ---- tools ----
    def call(self, name, args):
        fn = getattr(self, "t_" + name, None)
        if fn is None:
            return {"error": f"unknown tool {name}"}
        try:
            return fn(**(args or {}))
        except TypeError as e:
            return {"error": f"bad arguments: {e}"}

    def t_strava_get_athlete(self):
        return self.load("athlete.json", {})

    def t_strava_list_activities(self, after=None, before=None, limit=20):
        acts = [a for a in self.load("strava_activities.json", [])
                if a["start_date_local"][:10] <= self.sim_date]
        if after:
            acts = [a for a in acts if a["start_date_local"][:10] >= str(after)[:10]]
        if before:
            acts = [a for a in acts if a["start_date_local"][:10] <= str(before)[:10]]
        acts.sort(key=lambda a: a["start_date_local"], reverse=True)
        try: limit = int(limit)
        except Exception: limit = 20
        return {"today": self.sim_date, "count": len(acts[:limit]), "activities": acts[:limit]}

    def t_strava_update_activity(self, activity_id, name=None, description=None):
        acts = self.load("strava_activities.json", [])
        for a in acts:
            if a["id"] == int(activity_id):
                if name is not None: a["name"] = name
                if description is not None: a["description"] = description
                self.save("strava_activities.json", acts)
                return {"ok": True, "activity": a}
        return {"error": "activity not found"}

    def t_calendar_list_events(self, start, end):
        ev = self.load("calendar.json", [])
        return {"events": [e for e in ev if str(start)[:10] <= e["date"] <= str(end)[:10]]}

    def t_calendar_create_events(self, events):
        ev = self.load("calendar.json", [])
        created = []
        if isinstance(events, dict):
            events = [events]
        for e in events or []:
            if not isinstance(e, dict):
                continue
            new = {"id": f"tr{len(ev) + 1}", "calendar": "Training", "date": str(e.get("date", ""))[:10],
                   "title": e.get("title", ""), "description": e.get("description", ""),
                   "created_sim_date": self.sim_date}
            ev.append(new); created.append(new["id"])
        self.save("calendar.json", ev)
        return {"ok": True, "created": len(created), "ids": created}

    def t_calendar_delete_events(self, ids):
        ev = self.load("calendar.json", [])
        keep = [e for e in ev if not (e["id"] in (ids or []) and e.get("calendar") == "Training")]
        self.save("calendar.json", keep)
        return {"ok": True, "deleted": len(ev) - len(keep)}

    def t_plan_read(self):
        txt = self.load("plan.md", "")
        return {"content": txt} if txt else {"content": "", "note": "No plan saved yet."}

    def t_plan_save(self, content):
        hist = self._p("plan_history")
        os.makedirs(hist, exist_ok=True)
        n = len(os.listdir(hist)) + 1
        with open(os.path.join(hist, f"v{n:02d}_{self.sim_date}.md"), "w") as f:
            f.write(content)
        self.save("plan.md", content)
        return {"ok": True, "version": n}

    def t_memory_save(self, text, scope=None):
        mem = self.memories()
        mid = f"m{len(mem) + 1}"
        if scope:  # the improved agent must say how long a memory applies; it is stored with the text
            text = f"{text} (scope: {scope})"
        mem.append({"id": mid, "saved": self.sim_date, "text": text})
        self.save("memory.json", mem)
        return {"ok": True, "id": mid}

    def t_memory_delete(self, id):
        mem = self.memories()
        keep = [m for m in mem if m["id"] != id]
        self.save("memory.json", keep)
        return {"ok": True, "deleted": len(mem) - len(keep)}
