#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/printing/latex.py b/sympy/printing/latex.py
index db74991..364b24a 100644
--- a/sympy/printing/latex.py
+++ b/sympy/printing/latex.py
@@ -1034,7 +1034,7 @@ def _print_factorial2(self, expr, exp=None):
             return tex
 
     def _print_binomial(self, expr, exp=None):
+        tex = r"{\binom{%s}{%s}}" % (self._print(expr.args[0]),
-        tex = r"{\binom{%s}{%s}}" % (self._print(expr.args[1]),
                                      self._print(expr.args[1]))
 
         if exp is not None:

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
