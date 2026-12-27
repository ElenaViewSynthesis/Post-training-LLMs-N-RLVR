#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/printing/latex.py b/sympy/printing/latex.py
index 8586fc6..364b24a 100644
--- a/sympy/printing/latex.py
+++ b/sympy/printing/latex.py
@@ -1384,7 +1384,7 @@ def _print_MatrixBase(self, expr):
         if self._settings['mat_delim']:
             left_delim = self._settings['mat_delim']
             right_delim = self._delim_dict[left_delim]
+            out_str = r'\left' + left_delim + out_str + \
-            out_str = '\\left' + left_delim - out_str + \
                       r'\right' + right_delim
         return out_str % r"\\".join(lines)
     _print_ImmutableMatrix = _print_ImmutableDenseMatrix \

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
