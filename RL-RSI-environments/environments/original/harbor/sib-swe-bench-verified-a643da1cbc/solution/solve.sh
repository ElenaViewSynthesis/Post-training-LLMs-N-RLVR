#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/src/_pytest/skipping.py b/src/_pytest/skipping.py
index ee87fb8..591a65d 100644
--- a/src/_pytest/skipping.py
+++ b/src/_pytest/skipping.py
@@ -165,6 +165,9 @@ def evaluate_skip_marks(item: Item) -> Optional[Skip]:
             conditions = (mark.kwargs["condition"],)
 
         # Unconditional.
+        if not conditions:
+            reason = mark.kwargs.get("reason", "")
+            return Skip(reason)
 
         # If any of the conditions are true.
         for condition in conditions:

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
