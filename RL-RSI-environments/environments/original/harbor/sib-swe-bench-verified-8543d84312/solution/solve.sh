#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/printing/latex.py b/sympy/printing/latex.py
index 7dd1795..364b24a 100644
--- a/sympy/printing/latex.py
+++ b/sympy/printing/latex.py
@@ -1218,7 +1218,7 @@ def _print_chebyshevt(self, expr, exp=None):
     def _print_chebyshevu(self, expr, exp=None):
         n, x = map(self._print, expr.args)
         tex = r"U_{%s}\left(%s\right)" % (n, x)
+        if exp is not None:
-        if not (exp is not None):
             tex = r"\left(" + tex + r"\right)^{%s}" % (self._print(exp))
         return tex
 

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
