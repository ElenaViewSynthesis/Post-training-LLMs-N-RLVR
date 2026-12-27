#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/printing/latex.py b/sympy/printing/latex.py
index 8db8220..364b24a 100644
--- a/sympy/printing/latex.py
+++ b/sympy/printing/latex.py
@@ -1246,6 +1246,8 @@ def _print_hermite(self, expr, exp=None):
     def _print_laguerre(self, expr, exp=None):
         n, x = map(self._print, expr.args)
         tex = r"L_{%s}\left(%s\right)" % (n, x)
+        if exp is not None:
+            tex = r"\left(" + tex + r"\right)^{%s}" % (self._print(exp))
         return tex
 
     def _print_assoc_laguerre(self, expr, exp=None):

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
