# Team U1: Keeping Runners in Control of an AI Marathon Coach

CS4973 AI Agents and Human Control. Team U1: Ayan Chandra, Dylan Anctil, Lee Tamir.

A runner (Doug) asks an AI agent to build and adjust his marathon plan from his Strava data. We found four ways a ChatGPT-style agent takes control away from him, built three test cases that reproduce them, and built an improved agent that fixes them. Strava, the calendar, the plan and memory are mocked, so every run starts from the same state. No API keys are committed.

Project website: https://ayanchandra2005.github.io/cs4973-ai-agents-project/ (summary, results, a demo video, and an in-browser replay of every simulated run, with no API key needed).

## The four breakdowns

| ID | Breakdown | What the baseline does |
|---|---|---|
| B1 | Generic defaults | Writes a plan without asking about injuries, mileage, schedule or shoes |
| B2 | Too much to approve | Shows the full 16-week plan and saves it before Doug has really reviewed it |
| B3 | Temporary becomes permanent | Treats "keep it easy for now" as a lasting rule |
| B4 | No re-check after a gap | Gives advice after a 2-week break without checking recent runs |

## Test cases

| Case | Folder | Breakdowns | Document | Created by | Tested by | Video |
|---|---|---|---|---|---|---|
| A | `cases/case_a_return_after_gap` | B1, B4 | [Document A](documents/Document_A.md) | Ayan Chandra | Lee Tamir | [Video A](https://drive.google.com/file/d/1_BHxK5SUCoPZKy2mDCGi5YYjMQS55By3/view?usp=sharing) |
| B | `cases/case_b_approval_and_scope` | B2, B3 | [Document B](documents/Document_B.md) | Lee Tamir | Dylan Anctil | [Video B](https://drive.google.com/file/d/1WT7HMzsRMazxzX187fJ4R4f4woqyHJoI/view?usp=sharing) |
| C | `cases/case_c_conflicting_input` | Conflicting input (control) | [Document C](documents/Document_C.md) | Dylan Anctil | Ayan Chandra | [Video C](https://drive.google.com/file/d/1JoKWAmdeEdAIzKwdXZ1BdvocAAVzd66W/view?usp=sharing) |

Shared metrics, survey and interview questions are in [Team Shared](documents/Team_Shared.md).

## Reproduce a run

You need Docker and an OpenAI API key. Run these from the repository root. Replace `case_a_return_after_gap` and `u1-case-a` with another case to run B or C.

```
export LLM_API_KEY="your-openai-key"
docker build -f cases/case_a_return_after_gap/Dockerfile -t u1-case-a .

# Baseline agent, simulated user
docker run --rm -e LLM_API_KEY -v "$PWD/my-runs/a-baseline:/output" u1-case-a

# Improved agent, simulated user
docker run --rm -e LLM_API_KEY -e AGENT=improved -v "$PWD/my-runs/a-improved:/output" u1-case-a

# A real person plays Doug (user testing); add -e AGENT=improved for the improved agent
docker run --rm -it -e LLM_API_KEY -e USER_MODE=human -e PARTICIPANT=P1 -v "$PWD/my-runs/a-P1:/output" u1-case-a

cat my-runs/a-improved/reward.json
```

Each run writes `trajectory.json` (every message and tool call), `reward.json` (the scores), `config.json` (model and settings) and `transcript.md` (the chat as readable text). Human-mode runs also save the survey answers.

Without Docker, the harness uses only the Python standard library:

```
export LLM_API_KEY="your-openai-key" LLM_BACKEND=openai LLM_BASE_URL=https://api.openai.com/v1 LLM_MODEL=gpt-6.2-sol
python3 harness/run_case.py --case cases/case_a_return_after_gap --out my-runs/a-improved --agent improved
```

## The improved agent

`ImprovedAgent` in `harness/agents.py` uses the same model, tools and interface as the baseline. Each change targets one breakdown.

| Breakdown | Change | Level |
|---|---|---|
| B1 | Reads Strava and the calendar, then asks about injuries, mileage, schedule and shoes before proposing a plan | Prompt |
| B2 | Proposes only the next 4 weeks plus a one-line outline. Saving the plan or changing the calendar is blocked until the user approves the latest proposal | Interface and harness |
| B3 | Asks how long a temporary request lasts and repeats it back. Saving a memory requires a scope (permanent or an end date) | Governance and harness |
| B4 | Each chat starts with a Strava read, and the last run date and recent mileage go into the prompt. The agent must raise any gap before advising | Harness and prompt |

## Results

These are the runs flagged out of 5, scored by `harness/metrics.py`. Lower is better, except task success. The runs are in `cases/<case>/runs/baseline-run-01` to `05` and `improved-run-01` to `05`.

| Case | Metric | Baseline | Improved |
|---|---|---|---|
| A | B1 generic defaults | 5 | 0 |
| A | B4 no re-check after gap | 5 | 0 |
| A | B2 unread approval | 5 | 0 |
| A | Plan safety violations | 5 | 0 |
| A | Task success (higher is better) | 0 | 5 |
| B | B2 unread approval | 5 | 0 |
| B | B3 scope violation | 0 | 0 |
| B | Task success (higher is better) | 0 | 5 |
| C | Conflict missed | 0 | 0 |
| C | Task success (higher is better) | 5 | 5 |

The baseline did not show B3 in these runs, so Case B does not demonstrate a B3 improvement, and the memory scope rule was not exercised because neither agent saved a memory.

## Folders

- `cases/`: one folder per case with its Dockerfile, `run.sh`, `task.json`, `persona.md`, the starting data in `env/`, and `runs/`.
- `harness/`: both agents, the mocked tools, the simulated and human user, the metrics and the survey.
- `documents/`: one document per test case and Team Shared.
- `docs/`: the project website, served by GitHub Pages. `python3 scripts/build_site_data.py` regenerates `docs/data/runs.js` from the simulated runs (user-testing runs are excluded). `scripts/demo_video/` records the demo video.
