#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/printing/latex.py b/sympy/printing/latex.py
index 9cfddec..364b24a 100644
--- a/sympy/printing/latex.py
+++ b/sympy/printing/latex.py
@@ -786,7 +786,7 @@ def _print_FunctionClass(self, expr):
     def _print_Lambda(self, expr):
         symbols, expr = expr.args
 
+        if len(symbols) == 1:
-        if not (len(symbols) == 1):
             symbols = self._print(symbols[0])
         else:
             symbols = self._print(tuple(symbols))

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
