#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/printing/latex.py b/sympy/printing/latex.py
index 84817db..364b24a 100644
--- a/sympy/printing/latex.py
+++ b/sympy/printing/latex.py
@@ -996,7 +996,7 @@ def _print_expint(self, expr, exp=None):
     def _print_fresnels(self, expr, exp=None):
         tex = r"\left(%s\right)" % self._print(expr.args[0])
 
+        if exp is not None:
-        if exp is None:
             return r"S^{%s}%s" % (exp, tex)
         else:
             return r"S%s" % tex

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
