#!/bin/bash
# What the container runs. Every container starts from the image's copy of env/, so each run is reset.
# USER_MODE=llm (LLM simulated user, default) | human (a person types Doug's turns; run with -it) | scripted (smoke test)
set -u
mkdir -p /output
python3 /task/harness/run_case.py --case /task/case --out /output --user "${USER_MODE:-llm}" ${PARTICIPANT:+--participant "$PARTICIPANT"}
if [ "${USER_MODE:-llm}" = "human" ]; then
  python3 /task/harness/survey.py --out /output ${PARTICIPANT:+--participant "$PARTICIPANT"}
fi
