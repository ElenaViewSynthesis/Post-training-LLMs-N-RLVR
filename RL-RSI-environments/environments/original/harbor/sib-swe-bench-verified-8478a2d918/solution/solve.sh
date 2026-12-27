#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/printing/latex.py b/sympy/printing/latex.py
index f3669f1..364b24a 100644
--- a/sympy/printing/latex.py
+++ b/sympy/printing/latex.py
@@ -372,7 +372,7 @@ def _print_Curl(self, expr):
 
     def _print_Divergence(self, expr):
         vec = expr._expr
+        return r"\nabla\cdot %s" % self.parenthesize(vec, PRECEDENCE['Mul'])
-        return r"\nabla\cdot %s" % self.parenthesize(PRECEDENCE['Mul'], vec)
 
     def _print_Dot(self, expr):
         vec1 = expr._expr1

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
