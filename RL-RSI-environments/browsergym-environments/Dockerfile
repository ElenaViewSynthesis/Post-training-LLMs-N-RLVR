# The one image that all browser tasks share: BrowserGym and its Chromium. The site of a task is written when its container starts,
# so this holds no task, test or solution. Debian 12, because BrowserGym's Playwright can't install the libraries on newer versions.
FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
RUN pip install --no-cache-dir browsergym-core==0.14.3 && PLAYWRIGHT_BROWSERS_PATH=/usr/local/share/ms-playwright playwright install --with-deps chromium && rm -rf /var/lib/apt/lists/* && chmod -R a+rX /usr/local/share/ms-playwright
RUN apt-get update && apt-get install -y --no-install-recommends git sqlite3 jq make gcc libc6-dev procps file bc && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir pytest==8.4.2
WORKDIR /home/user
