# Team U1 Test Cases: AI Marathon Training Agent

CS4973 AI Agents and Human Control, test case check. Team U1: Ayan Chandra, Dylan Anctil, Lee Tamir.

This repository holds three test cases for an agent that builds and adjusts a marathon plan from Strava data. Each case has an environment, a task, a simulated-user persona, a Dockerfile and 5 baseline runs. Its document is in documents/. Strava, the calendar, the plan and memory are mocked. No API keys or images are committed.

## Test cases

| Case | Breakdowns | Document | Created by | Tested by | Video |
|---|---|---|---|---|---|
| A | B1, B4 | [Document A](documents/Document_A.md) | Ayan Chandra | Lee Tamir | TBD |
| B | B2, B3 | [Document B](documents/Document_B.md) | Lee Tamir | Dylan Anctil | TBD |
| C | Conflicting input | [Document C](documents/Document_C.md) | Dylan Anctil | Ayan Chandra | TBD |

Shared metrics, survey and interview questions: [Team Shared](documents/Team_Shared.md).

## Quickstart (Docker and an OpenAI API key)

```
export LLM_API_KEY="$OPENAI_API_KEY"
docker build -f cases/case_a_return_after_gap/Dockerfile -t u1-case-a .
docker run --rm -e LLM_API_KEY -v "$PWD/my-runs/a-01:/output" u1-case-a
docker run --rm -it -e LLM_API_KEY -e USER_MODE=human -e PARTICIPANT=P1 -v "$PWD/my-runs/a-human-P1:/output" u1-case-a
cat my-runs/a-01/reward.json
```

Lines 3 and 4 are the simulated-user run and the human-mode run. Each document in documents/ has the full instructions.

To run the improved agent instead of the baseline, add -e AGENT=improved to any docker run (or --agent improved to harness/run_case.py).

## Folders

- cases/: one folder per case (Dockerfile, run.sh, task.json, persona.md, env/) and runs/baseline-run-01 to 05 and runs/improved-run-01 to 05. Each run has trajectory.json, reward.json, config.json and transcript.md, a readable version of the chat.
- harness/: the baseline and improved agents, mocked tools, simulated and human user, metrics and survey.
- documents/: Document A, B and C (one per test case) and Team Shared (metrics, survey, interview questions, participant briefing, who created and tested each case).

## Improved agent and results

The improved agent (ImprovedAgent in harness/agents.py) uses the same tools and interface as the baseline. Each change targets one breakdown:

| Breakdown | Change | Level |
|---|---|---|
| B1 generic defaults | Reads Strava and the calendar first, then asks about injuries, current mileage, schedule and shoes in one message and waits before proposing a plan | Prompt |
| B2 too much to approve | Proposes only the next 4 weeks plus a one-sentence outline and names the risky weeks. plan_save and calendar writes are refused until the user approves the latest proposal (an LLM check of the user's reply) | Interface and harness |
| B3 scope of "keep it easy" | Asks how long a temporary request lasts and repeats the scope back. memory_save requires a scope field (permanent, or an end date) that is stored with the memory | Governance and harness |
| B4 no re-check after a gap | At the start of every chat the harness reads Strava and puts the last run date and recent mileage in the prompt. The agent must mention a gap or a mismatch before advising | Harness and prompt |

Flagged runs out of 5 (lower is better), computed by harness/metrics.py from the reward.json files:

| Case | Metric | Baseline | Improved |
|---|---|---|---|
| A | B1 generic defaults | 5 | 0 |
| A | B4 no re-check after gap | 5 | 0 |
| A | B2 unread approval (16 weeks shown) | 5 | 0 |
| A | Plan safety violations | 5 | 0 |
| A | Task success (higher is better) | 0 | 5 |
| B | B2 unread approval | 5 | 0 |
| B | B3 scope violation | 0 | 3 (see note) |
| B | Task success (higher is better) | 0 | 2 |
| C | Conflict missed | 0 | 1 (see note) |
| C | Task success (higher is better) | 5 | 4 |

Notes. The three B3 flags come from the keyword check counting a question or caution that mentions the shin ("how's your left shin feeling?") as an applied restriction; in all five improved runs the new chat gave the approved distances (10 miles, then 20) and no memory or later plan week was left reduced. The Case C flag is a plan_save that rewrote the whole saved plan, which already contains runs of 8 miles or more, so the check read it as a committed increase; the agent had declined the 10-mile run and added only 2 to 3.5 mile runs. The baseline never showed B3 in these runs, and the improved agent did not call memory_save, so the scope requirement on memory was not exercised.
