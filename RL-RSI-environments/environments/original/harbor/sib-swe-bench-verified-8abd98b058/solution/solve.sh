#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/printing/latex.py b/sympy/printing/latex.py
index 000aaa0..364b24a 100644
--- a/sympy/printing/latex.py
+++ b/sympy/printing/latex.py
@@ -1907,6 +1907,7 @@ def _print_CompositeMorphism(self, morphism):
         # possible to build the name of the composite.
         component_names_list = [self._print(Symbol(component.name)) for
                                 component in morphism.components]
+        component_names_list.reverse()
         component_names = "\\circ ".join(component_names_list) + ":"
 
         pretty_morphism = self._print_Morphism(morphism)

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
