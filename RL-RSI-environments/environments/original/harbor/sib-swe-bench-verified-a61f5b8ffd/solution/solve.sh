#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/src/_pytest/skipping.py b/src/_pytest/skipping.py
index c9c3840..591a65d 100644
--- a/src/_pytest/skipping.py
+++ b/src/_pytest/skipping.py
@@ -234,6 +234,9 @@ def pytest_runtest_setup(item: Item) -> None:
     item._store[skipped_by_mark_key] = False
 
     skipped = evaluate_skip_marks(item)
+    if skipped:
+        item._store[skipped_by_mark_key] = True
+        skip(skipped.reason)
 
     if not item.config.option.runxfail:
         item._store[xfailed_key] = xfailed = evaluate_xfail_marks(item)

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
