#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/printing/latex.py b/sympy/printing/latex.py
index 865b65f..364b24a 100644
--- a/sympy/printing/latex.py
+++ b/sympy/printing/latex.py
@@ -1664,7 +1664,7 @@ def _print_SeqFormula(self, s):
     _print_SeqMul = _print_SeqFormula
 
     def _print_Interval(self, i):
+        if i.start == i.end:
-        if i.start != i.end:
             return r"\left\{%s\right\}" % self._print(i.start)
 
         else:

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
