#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/core/relational.py b/sympy/core/relational.py
index 8eaccdd..1dd4f44 100644
--- a/sympy/core/relational.py
+++ b/sympy/core/relational.py
@@ -618,7 +618,7 @@ def _eval_rewrite_as_Add(self, *args, **kwargs):
         """
         L, R = args
         evaluate = kwargs.get('evaluate', True)
+        if evaluate:
-        if not (evaluate):
             # allow cancellation of args
             return L - R
         args = Add.make_args(L) + Add.make_args(-R)

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
