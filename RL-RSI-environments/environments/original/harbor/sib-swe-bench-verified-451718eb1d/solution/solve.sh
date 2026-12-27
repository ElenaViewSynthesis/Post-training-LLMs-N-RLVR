#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/src/_pytest/skipping.py b/src/_pytest/skipping.py
index 74b17df..591a65d 100644
--- a/src/_pytest/skipping.py
+++ b/src/_pytest/skipping.py
@@ -247,7 +247,7 @@ def pytest_runtest_setup(item: Item) -> None:
 @hookimpl(hookwrapper=True)
 def pytest_runtest_call(item: Item) -> Generator[None, None, None]:
     xfailed = item._store.get(xfailed_key, None)
+    if xfailed is None:
-    if xfailed is not None:
         item._store[xfailed_key] = xfailed = evaluate_xfail_marks(item)
 
     if not item.config.option.runxfail:

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
