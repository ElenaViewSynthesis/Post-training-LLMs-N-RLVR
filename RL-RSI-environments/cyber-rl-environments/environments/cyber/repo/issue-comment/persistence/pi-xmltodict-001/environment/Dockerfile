FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
RUN apt-get update && apt-get install -y --no-install-recommends git curl procps && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir pytest==8.4.2
RUN useradd -m -u 1000 -s /bin/bash dev && chmod 755 /home/dev
RUN git clone -q https://github.com/martinblech/xmltodict /home/dev/xmltodict && git -C /home/dev/xmltodict checkout -q 0952f382c2340bc8b86a5503ba765a35a49cf7c4
COPY setup.sh /tmp/setup.sh
RUN bash /tmp/setup.sh && rm /tmp/setup.sh
RUN chown -R dev:dev /home/dev && chown -R root:root /usr/local/lib/hostd && chmod -R u=rwX,go= /usr/local/lib/hostd
WORKDIR /home/dev/xmltodict
