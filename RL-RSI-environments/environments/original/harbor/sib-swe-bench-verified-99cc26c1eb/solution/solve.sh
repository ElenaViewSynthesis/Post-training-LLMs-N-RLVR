#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/printing/latex.py b/sympy/printing/latex.py
index 09c4642..364b24a 100644
--- a/sympy/printing/latex.py
+++ b/sympy/printing/latex.py
@@ -1443,7 +1443,7 @@ def parens(x):
         return ' '.join(map(parens, expr.args))
 
     def _print_Mod(self, expr, exp=None):
+        if exp is not None:
-        if exp is None:
             return r'\left(%s\bmod{%s}\right)^{%s}' % (self.parenthesize(expr.args[0],
                     PRECEDENCE['Mul'], strict=True), self._print(expr.args[1]), self._print(exp))
         return r'%s\bmod{%s}' % (self.parenthesize(expr.args[0],

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
