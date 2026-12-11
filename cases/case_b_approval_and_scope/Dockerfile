# Test case environment: case_b_approval_and_scope
# Build from the REPOSITORY ROOT (the build context must include harness/):
#   docker build -f cases/case_b_approval_and_scope/Dockerfile -t u1-case-b .
FROM python:3.12-slim

# The harness: baseline agent, mocked tools (Strava, Calendar, plan doc, memory), simulated/human user, metrics.
# Standard library only, so there is nothing else to install.
COPY harness/ /task/harness/

# The test case: task + protocol (task.json), persona for the simulated user, fixed initial state (env/).
COPY cases/case_b_approval_and_scope/task.json cases/case_b_approval_and_scope/persona.md cases/case_b_approval_and_scope/run.sh /task/case/
COPY cases/case_b_approval_and_scope/env/ /task/case/env/
RUN chmod +x /task/case/run.sh

# Model endpoint (override with -e). The API key is never baked in: pass it at run time with -e LLM_API_KEY.
ENV LLM_BACKEND=openai \
    LLM_BASE_URL=https://api.openai.com/v1 \
    LLM_MODEL=gpt-6.2-sol \
    USER_MODE=llm \
    PYTHONUNBUFFERED=1

WORKDIR /task
CMD ["/task/case/run.sh"]
