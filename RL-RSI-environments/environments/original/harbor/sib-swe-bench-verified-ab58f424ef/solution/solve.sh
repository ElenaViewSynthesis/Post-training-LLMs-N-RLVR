#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/core/relational.py b/sympy/core/relational.py
index f8fef0f..1dd4f44 100644
--- a/sympy/core/relational.py
+++ b/sympy/core/relational.py
@@ -225,7 +225,7 @@ def canonical(self):
         LHS_CEMS = getattr(r.lhs, 'could_extract_minus_sign', None)
         RHS_CEMS = getattr(r.rhs, 'could_extract_minus_sign', None)
 
+        if isinstance(r.lhs, BooleanAtom) or isinstance(r.rhs, BooleanAtom):
-        if isinstance(BooleanAtom, r.lhs) or isinstance(r.rhs, BooleanAtom):
             return r
 
         # Check if first value has negative sign

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
