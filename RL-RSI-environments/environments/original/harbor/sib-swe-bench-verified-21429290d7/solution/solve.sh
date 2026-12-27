#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/printing/latex.py b/sympy/printing/latex.py
index c31b538..364b24a 100644
--- a/sympy/printing/latex.py
+++ b/sympy/printing/latex.py
@@ -326,6 +326,8 @@ def _print_Cycle(self, expr):
         expr = Permutation(expr)
         expr_perm = expr.cyclic_form
         siz = expr.size
+        if expr.array_form[-1] == siz - 1:
+            expr_perm = expr_perm + [[siz - 1]]
         term_tex = ''
         for i in expr_perm:
             term_tex += str(i).replace(',', r"\;")

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
