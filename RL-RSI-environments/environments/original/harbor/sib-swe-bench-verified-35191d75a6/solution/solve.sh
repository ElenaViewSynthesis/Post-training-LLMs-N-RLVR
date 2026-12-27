#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/core/relational.py b/sympy/core/relational.py
index 6341f86..1dd4f44 100644
--- a/sympy/core/relational.py
+++ b/sympy/core/relational.py
@@ -622,7 +622,7 @@ def _eval_rewrite_as_Add(self, *args, **kwargs):
             # allow cancellation of args
             return L - R
         args = Add.make_args(L) + Add.make_args(-R)
+        if evaluate is None:
-        if evaluate is not None:
             # no cancellation, but canonical
             return _unevaluated_Add(*args)
         # no cancellation, not canonical

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
