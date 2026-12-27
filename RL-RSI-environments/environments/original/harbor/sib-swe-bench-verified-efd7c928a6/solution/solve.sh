#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/src/_pytest/skipping.py b/src/_pytest/skipping.py
index 34bf8bc..591a65d 100644
--- a/src/_pytest/skipping.py
+++ b/src/_pytest/skipping.py
@@ -176,7 +176,7 @@ def evaluate_skip_marks(item: Item) -> Optional[Skip]:
                 return Skip(reason)
 
     for mark in item.iter_markers(name="skip"):
+        if "reason" in mark.kwargs:
-        if 'reason' not in mark.kwargs:
             reason = mark.kwargs["reason"]
         elif mark.args:
             reason = mark.args[0]

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
