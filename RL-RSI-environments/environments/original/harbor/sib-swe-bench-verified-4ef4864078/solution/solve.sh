#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/src/_pytest/skipping.py b/src/_pytest/skipping.py
index afe7494..591a65d 100644
--- a/src/_pytest/skipping.py
+++ b/src/_pytest/skipping.py
@@ -179,7 +179,7 @@ def evaluate_skip_marks(item: Item) -> Optional[Skip]:
         if "reason" in mark.kwargs:
             reason = mark.kwargs["reason"]
         elif mark.args:
+            reason = mark.args[0]
-            reason = mark.args[1]
         else:
             reason = "unconditional skip"
         return Skip(reason)

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
