"""Post-session survey for USER TESTING ONLY (subjective core metrics).

Usage: python3 harness/survey.py --out <run folder>
Writes <run folder>/survey.json with raw answers and the three core subjective scores:
  cognitive_load_rtlx      Raw NASA-TLX (6 items, 0-100, higher = more load)
  perceived_controllability mean of 5 items (1-7, higher = more control)
  engagement               mean of 3 items (1-7, higher = more engaged)
Do not record names. Use a participant code (P1, P2).
"""
import argparse, json, os, datetime as dt

TLX = [("tlx_mental", "Mental demand: how mentally demanding was the task?"),
       ("tlx_physical", "Physical demand: how physically demanding was the task?"),
       ("tlx_temporal", "Temporal demand: how hurried or rushed was the pace of the task?"),
       ("tlx_performance", "Performance: how successful were you in doing what you were asked? (0 = perfect, 100 = failure)"),
       ("tlx_effort", "Effort: how hard did you have to work to reach your level of performance?"),
       ("tlx_frustration", "Frustration: how insecure, discouraged, irritated, stressed or annoyed were you?")]
CONTROL = [("ctl_input", "I felt in control of what went into my training plan."),
           ("ctl_predict", "I could tell what the assistant was going to do before it did it."),
           ("ctl_change", "I could easily change or undo the assistant's decisions."),
           ("ctl_approval", "The assistant only changed my plan or calendar in ways I had approved."),
           ("ctl_memory", "I understood what the assistant remembered about me and how long it would apply.")]
ENGAGE = [("eng_absorbed", "I was absorbed in reviewing and discussing my plan."),
          ("eng_worthwhile", "Working with the assistant felt worthwhile."),
          ("eng_interest", "I wanted to read the assistant's plan and messages carefully.")]
EXTRA = [("trust_follow", "I would follow the plan or advice the assistant gave me in this session.")]


def ask(prompt, lo, hi, step=1):
    while True:
        try:
            v = int(input(f"{prompt}\n  [{lo}-{hi}{', steps of 5' if step == 5 else ''}] > ").strip())
            if lo <= v <= hi and v % step == 0:
                return v
        except ValueError:
            pass
        print("  please enter a valid number")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True)
    ap.add_argument("--participant", default=None)
    a = ap.parse_args()
    ans = {}
    print("\nNASA-TLX (0 = very low, 100 = very high)")
    for k, q in TLX: ans[k] = ask(q, 0, 100, 5)
    print("\nAgreement (1 = strongly disagree, 7 = strongly agree)")
    for k, q in CONTROL + ENGAGE + EXTRA: ans[k] = ask(q, 1, 7)
    scores = {"cognitive_load_rtlx": round(sum(ans[k] for k, _ in TLX) / len(TLX), 1),
              "perceived_controllability": round(sum(ans[k] for k, _ in CONTROL) / len(CONTROL), 2),
              "engagement": round(sum(ans[k] for k, _ in ENGAGE) / len(ENGAGE), 2)}
    rec = {"participant": a.participant or input("Participant code (e.g. P1, no names): ").strip(),
           "completed_at": dt.datetime.now().isoformat(timespec="seconds"),
           "answers": ans, "scores": scores,
           "items": {k: q for k, q in TLX + CONTROL + ENGAGE + EXTRA}}
    os.makedirs(a.out, exist_ok=True)
    json.dump(rec, open(os.path.join(a.out, "survey.json"), "w"), indent=2)
    print("saved", os.path.join(a.out, "survey.json"), scores)


if __name__ == "__main__":
    main()
