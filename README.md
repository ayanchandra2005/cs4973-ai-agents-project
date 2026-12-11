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

## Folders

- cases/: one folder per case (Dockerfile, run.sh, task.json, persona.md, env/) and runs/baseline-run-01 to 05. Each run has trajectory.json, reward.json, config.json and transcript.md, a readable version of the chat.
- harness/: the baseline agent, mocked tools, simulated and human user, metrics and survey.
- documents/: Document A, B and C (one per test case) and Team Shared (metrics, survey, interview questions, participant briefing, who created and tested each case).
