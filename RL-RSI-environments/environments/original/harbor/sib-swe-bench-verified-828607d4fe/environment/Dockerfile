FROM swebench/sweb.eval.x86_64.pytest-dev_1776_pytest-7432:latest
WORKDIR /testbed
RUN bash -c "source /opt/miniconda3/bin/activate && conda activate testbed && (python -m pytest --version >/dev/null 2>&1 || python -m pip install -q 'pytest==7.1.3' 'py==1.11.0')"
COPY pre_0.patch /tmp/pre_0.patch
RUN git apply --whitespace=nowarn /tmp/pre_0.patch && rm /tmp/pre_0.patch
COPY pre_1.patch /tmp/pre_1.patch
RUN git apply --whitespace=nowarn /tmp/pre_1.patch && rm /tmp/pre_1.patch
COPY bug.patch /tmp/bug.patch
RUN git apply --whitespace=nowarn /tmp/bug.patch && rm /tmp/bug.patch
RUN rm -rf .git && git init -q && git add -A >/dev/null 2>&1 && git -c user.email=rsi@upstream -c user.name=rsi-upstream commit -qm initial
