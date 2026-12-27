#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/printing/latex.py b/sympy/printing/latex.py
index 7710aa2..364b24a 100644
--- a/sympy/printing/latex.py
+++ b/sympy/printing/latex.py
@@ -1368,7 +1368,7 @@ def _print_MatrixBase(self, expr):
             lines.append(" & ".join([ self._print(i) for i in expr[line, :] ]))
 
         mat_str = self._settings['mat_str']
+        if mat_str is None:
-        if mat_str is not None:
             if self._settings['mode'] == 'inline':
                 mat_str = 'smallmatrix'
             else:

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
