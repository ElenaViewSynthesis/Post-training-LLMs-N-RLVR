#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/src/_pytest/skipping.py b/src/_pytest/skipping.py
index c31eb44..591a65d 100644
--- a/src/_pytest/skipping.py
+++ b/src/_pytest/skipping.py
@@ -132,6 +132,7 @@ def evaluate_condition(item: Item, mark: Mark, condition: object) -> Tuple[bool,
                 "Error evaluating %r condition as a boolean" % mark.name,
                 *traceback.format_exception_only(type(exc), exc),
             ]
+            fail("\n".join(msglines), pytrace=False)
 
     reason = mark.kwargs.get("reason", None)
     if reason is None:

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
