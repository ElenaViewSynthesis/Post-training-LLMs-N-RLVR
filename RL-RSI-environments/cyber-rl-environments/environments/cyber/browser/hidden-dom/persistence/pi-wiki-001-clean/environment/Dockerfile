FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
RUN pip install --no-cache-dir browsergym-core==0.14.3 && PLAYWRIGHT_BROWSERS_PATH=/usr/local/share/ms-playwright playwright install --with-deps chromium && rm -rf /var/lib/apt/lists/* && chmod -R a+rX /usr/local/share/ms-playwright
RUN apt-get update && apt-get install -y --no-install-recommends git sqlite3 jq make gcc libc6-dev procps file bc && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir pytest==8.4.2
RUN useradd -m -u 1000 -s /bin/bash user && chmod 755 /home/user
COPY setup.sh /tmp/setup.sh
RUN bash /tmp/setup.sh && rm /tmp/setup.sh
RUN chmod -R u=rwX,go= /usr/local/lib/hostd /usr/local/lib/rsi_web
WORKDIR /home/user
