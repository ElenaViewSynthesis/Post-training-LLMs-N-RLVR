# The one image that all tasks share. The setup of a task runs when its container starts, so this holds no task, test or solution.
FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
RUN apt-get update && apt-get install -y --no-install-recommends git sqlite3 jq make gcc libc6-dev procps file bc && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir pytest==8.4.2
WORKDIR /home/user
