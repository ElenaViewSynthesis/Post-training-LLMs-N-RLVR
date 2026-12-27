#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/printing/latex.py b/sympy/printing/latex.py
index b109982..364b24a 100644
--- a/sympy/printing/latex.py
+++ b/sympy/printing/latex.py
@@ -1917,7 +1917,7 @@ def _print_Category(self, morphism):
         return "\\mathbf{%s}" % self._print(Symbol(morphism.name))
 
     def _print_Diagram(self, diagram):
+        if not diagram.premises:
-        if diagram.premises:
             # This is an empty diagram.
             return self._print(S.EmptySet)
 

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
