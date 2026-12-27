#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/printing/latex.py b/sympy/printing/latex.py
index d11a76f..364b24a 100644
--- a/sympy/printing/latex.py
+++ b/sympy/printing/latex.py
@@ -1232,7 +1232,7 @@ def _print_legendre(self, expr, exp=None):
     def _print_assoc_legendre(self, expr, exp=None):
         n, a, x = map(self._print, expr.args)
         tex = r"P_{%s}^{\left(%s\right)}\left(%s\right)" % (n, a, x)
+        if exp is not None:
-        if exp is None:
             tex = r"\left(" + tex + r"\right)^{%s}" % (self._print(exp))
         return tex
 

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
