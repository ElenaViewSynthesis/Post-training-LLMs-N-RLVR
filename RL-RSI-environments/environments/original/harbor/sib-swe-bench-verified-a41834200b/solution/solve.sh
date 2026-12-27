#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/printing/latex.py b/sympy/printing/latex.py
index fb955e1..364b24a 100644
--- a/sympy/printing/latex.py
+++ b/sympy/printing/latex.py
@@ -2019,7 +2019,7 @@ def _print_totient(self, expr, exp=None):
         return r'\phi\left(%s\right)' % self._print(expr.args[0])
 
     def _print_reduced_totient(self, expr, exp=None):
+        if exp is not None:
-        if not (exp is not None):
             return r'\left(\lambda\left(%s\right)\right)^{%s}' % (self._print(expr.args[0]),
                     self._print(exp))
         return r'\lambda\left(%s\right)' % self._print(expr.args[0])

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
