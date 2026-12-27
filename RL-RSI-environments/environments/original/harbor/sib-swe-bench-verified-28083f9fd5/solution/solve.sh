#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/src/_pytest/skipping.py b/src/_pytest/skipping.py
index 9ac472a..591a65d 100644
--- a/src/_pytest/skipping.py
+++ b/src/_pytest/skipping.py
@@ -216,7 +216,7 @@ def evaluate_xfail_marks(item: Item) -> Optional[Xfail]:
         # If any of the conditions are true.
         for condition in conditions:
             result, reason = evaluate_condition(item, mark, condition)
+            if result:
-            if not (result):
                 return Xfail(reason, run, strict, raises)
 
     return None

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
