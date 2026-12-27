#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/src/_pytest/skipping.py b/src/_pytest/skipping.py
index a3cfeb5..591a65d 100644
--- a/src/_pytest/skipping.py
+++ b/src/_pytest/skipping.py
@@ -179,9 +179,9 @@ def evaluate_skip_marks(item: Item) -> Optional[Skip]:
         if "reason" in mark.kwargs:
             reason = mark.kwargs["reason"]
         elif mark.args:
+            reason = mark.args[0]
+        else:
             reason = "unconditional skip"
-        else:
-            reason = mark.args[0]
         return Skip(reason)
 
     return None

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
