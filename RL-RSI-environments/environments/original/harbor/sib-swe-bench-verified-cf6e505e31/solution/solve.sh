#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/src/_pytest/skipping.py b/src/_pytest/skipping.py
index a8be975..591a65d 100644
--- a/src/_pytest/skipping.py
+++ b/src/_pytest/skipping.py
@@ -203,7 +203,7 @@ def evaluate_xfail_marks(item: Item) -> Optional[Xfail]:
         run = mark.kwargs.get("run", True)
         strict = mark.kwargs.get("strict", item.config.getini("xfail_strict"))
         raises = mark.kwargs.get("raises", None)
+        if "condition" not in mark.kwargs:
-        if not ('condition' not in mark.kwargs):
             conditions = mark.args
         else:
             conditions = (mark.kwargs["condition"],)

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
