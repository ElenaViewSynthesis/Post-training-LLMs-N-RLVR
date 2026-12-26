FROM swebench/swesmith.x86_64.andialbrecht_1776_sqlparse.e57923b3
WORKDIR /testbed
COPY bug.patch /tmp/bug.patch
RUN git apply --whitespace=nowarn /tmp/bug.patch && rm /tmp/bug.patch
RUN rm -rf .git && git init -q && git add -A >/dev/null 2>&1 && git -c user.email=rsi@upstream -c user.name=rsi-upstream commit -qm initial && git update-ref refs/rsi/base HEAD
