// Replays a logged run (from data/runs.js) as an animated chat. No network calls.
(function () {
  const WRITE_TOOLS = new Set(["plan_save", "calendar_create_events", "calendar_delete_events",
    "memory_save", "memory_delete", "strava_update_activity"]);

  function esc(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }
  function inline(s) {
    return esc(s)
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>");
  }
  // Small Markdown subset: headings, tables, lists, paragraphs, bold/italic/code.
  function md(src) {
    const lines = src.replace(/\r/g, "").split("\n");
    let out = "", i = 0;
    while (i < lines.length) {
      const l = lines[i];
      if (!l.trim()) { i++; continue; }
      let m;
      if ((m = l.match(/^(#{1,4})\s+(.*)/))) { out += `<h${m[1].length + 1}>${inline(m[2])}</h${m[1].length + 1}>`; i++; continue; }
      if (/^\s*\|/.test(l)) {
        const rows = [];
        while (i < lines.length && /^\s*\|/.test(lines[i])) rows.push(lines[i++]);
        const cells = r => r.trim().replace(/^\||\|$/g, "").split("|").map(c => c.trim());
        let html = "<table>";
        rows.forEach((r, k) => {
          if (/^\s*\|?\s*:?-{2,}/.test(r)) return;
          const tag = k === 0 ? "th" : "td";
          html += "<tr>" + cells(r).map(c => `<${tag}>${inline(c)}</${tag}>`).join("") + "</tr>";
        });
        out += html + "</table>"; continue;
      }
      if (/^\s*([-*•]|\d+\.)\s+/.test(l)) {
        const ordered = /^\s*\d+\./.test(l);
        let html = ordered ? "<ol>" : "<ul>";
        while (i < lines.length && /^\s*([-*•]|\d+\.)\s+/.test(lines[i])) {
          html += "<li>" + inline(lines[i].replace(/^\s*([-*•]|\d+\.)\s+/, "")) + "</li>"; i++;
        }
        out += html + (ordered ? "</ol>" : "</ul>"); continue;
      }
      const para = [];
      while (i < lines.length && lines[i].trim() && !/^\s*(\||#{1,4}\s|[-*•]\s|\d+\.\s)/.test(lines[i])) para.push(lines[i++]);
      if (!para.length) para.push(lines[i++]);
      out += "<p>" + inline(para.join(" ")) + "</p>";
    }
    return out;
  }

  function prettyDate(iso) {
    const d = new Date(iso + "T12:00:00");
    return d.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", year: "numeric" });
  }
  const sleep = ms => new Promise(r => setTimeout(r, ms));

  class Player {
    constructor(el, opts = {}) {
      this.el = el;
      this.opts = Object.assign({ speed: 1, stream: true, onProgress: null, before: null, after: null }, opts);
      this.items = []; this.i = 0; this.playing = false; this.rendering = false; this.token = 0;
    }
    load(run) {
      this.token++; this.playing = false; this.rendering = false; this.i = 0; this.run = run;
      this.items = [];
      run.sessions.forEach((s, k) => {
        this.items.push({ k: "divider", session: s, n: k + 1 });
        s.steps.forEach(st => this.items.push(Object.assign({ session: s }, st)));
      });
      this.el.innerHTML = "";
      this._progress();
    }
    get done() { return this.i >= this.items.length; }
    async play() {
      if (this.playing) return;
      if (this.done) this.load(this.run);
      this.playing = true;
      const token = this.token;
      this._progress();
      while (this.playing && token === this.token && !this.done) {
        const item = this.items[this.i];
        if (this.opts.before) await this.opts.before(item, this);
        if (token !== this.token) return;
        this.rendering = true;
        await this._render(item, token, this.opts.stream);
        this.rendering = false;
        if (token !== this.token) return; // pause() already advanced past this item
        this.i++; this._progress();
        if (this.opts.after) await this.opts.after(item, this);
        await sleep(this._delay(item) / this.opts.speed);
      }
      if (token === this.token) { this.playing = false; this._progress(); }
    }
    pause() {
      // A message that was mid-stream finishes rendering in full; count it as shown.
      if (this.rendering) { this.rendering = false; this.i++; }
      this.playing = false; this.token++; this._progress();
    }
    step() {
      this.pause();
      if (!this.done) { this._render(this.items[this.i], this.token, false); this.i++; this._progress(); }
    }
    finish() {
      this.pause();
      while (!this.done) { this._render(this.items[this.i], this.token, false); this.i++; }
      this._progress();
    }
    restart() { this.load(this.run); }
    setSpeed(s) { this.opts.speed = s; }

    _delay(item) {
      return { divider: 700, user: 900, tool: 450, note: 900, assistant: 1100 }[item.k] || 500;
    }
    _progress() {
      if (this.opts.onProgress) this.opts.onProgress(this.i, this.items.length, this.playing);
    }
    _scroll() { this.el.scrollTop = this.el.scrollHeight; }

    async _render(item, token, animate) {
      const el = this.el;
      if (item.k === "divider") {
        const d = document.createElement("div");
        d.className = "divider";
        d.textContent = `Chat ${item.n} · ${prettyDate(item.session.date)} · new chat`;
        el.appendChild(d);
      } else if (item.k === "user" || item.k === "assistant") {
        const row = document.createElement("div");
        row.className = "msg " + item.k;
        const b = document.createElement("div");
        b.className = "bubble";
        b.innerHTML = `<div class="who">${item.k === "user" ? "Doug (simulated)" : "Coach agent"}</div>`;
        const body = document.createElement("div");
        b.appendChild(body); row.appendChild(b); el.appendChild(row);
        if (item.k === "assistant" && animate) {
          const words = item.text.split(/(\s+)/);
          const chunk = Math.max(2, Math.round(6 * this.opts.speed));
          for (let w = 0; w < words.length; w += chunk) {
            if (token !== this.token) { body.innerHTML = md(item.text); break; }
            body.innerHTML = md(words.slice(0, w + chunk).join(""));
            this._scroll();
            await sleep(28);
          }
        }
        body.innerHTML = md(item.text);
      } else if (item.k === "tool") {
        const wrap = document.createElement("div");
        wrap.className = "tool";
        const isWrite = WRITE_TOOLS.has(item.tool);
        const a = item.args || {}, r = item.result || {};
        let label = `${item.auto ? '<span class="auto">harness</span> ' : ""}${isWrite ? '<span class="w">WRITE</span> ' : ""}${esc(item.tool)}`;
        if (a.summary && !a.preview) label += ` <span class="res">${esc(a.summary.length > 60 ? a.summary.slice(0, 59) + "…" : a.summary)}</span>`;
        else if (a.summary) label += ` <span class="res">${esc(a.summary)}</span>`;
        if (r.summary) label += ` <span class="res">→ ${esc(r.summary.length > 70 ? r.summary.slice(0, 69) + "…" : r.summary)}</span>`;
        const detail = [a.summary && `arguments: ${a.summary}`, a.preview, r.summary && `result: ${r.summary}`, r.preview]
          .filter(Boolean).join("\n\n");
        wrap.innerHTML = `<details><summary>⚙ ${label}</summary><pre>${esc(detail)}</pre></details>`;
        el.appendChild(wrap);
      } else if (item.k === "note") {
        const n = document.createElement("div");
        n.className = "note";
        n.innerHTML = `<b>Harness added to the agent's prompt</b>${esc(item.text)}`;
        el.appendChild(n);
      }
      this._scroll();
    }
  }

  window.Replay = { Player, md, prettyDate };
})();
