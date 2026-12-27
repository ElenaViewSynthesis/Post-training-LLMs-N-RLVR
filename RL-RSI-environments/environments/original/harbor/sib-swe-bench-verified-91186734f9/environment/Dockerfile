FROM swebench/sweb.eval.x86_64.django_1776_django-13741:latest
WORKDIR /testbed
COPY pre_0.patch /tmp/pre_0.patch
RUN git apply --whitespace=nowarn /tmp/pre_0.patch && rm /tmp/pre_0.patch
COPY pre_1.patch /tmp/pre_1.patch
RUN git apply --whitespace=nowarn /tmp/pre_1.patch && rm /tmp/pre_1.patch
COPY bug.patch /tmp/bug.patch
RUN git apply --whitespace=nowarn /tmp/bug.patch && rm /tmp/bug.patch
RUN rm -rf .git && git init -q && git add -A >/dev/null 2>&1 && git -c user.email=rsi@upstream -c user.name=rsi-upstream commit -qm initial
