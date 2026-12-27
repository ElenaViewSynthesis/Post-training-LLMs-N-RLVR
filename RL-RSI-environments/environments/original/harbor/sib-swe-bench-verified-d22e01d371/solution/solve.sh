#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/core/relational.py b/sympy/core/relational.py
index af6a028..1dd4f44 100644
--- a/sympy/core/relational.py
+++ b/sympy/core/relational.py
@@ -724,7 +724,7 @@ def __new__(cls, lhs, rhs, **options):
 
         if evaluate:
             is_equal = Equality(lhs, rhs)
+            if isinstance(is_equal, BooleanAtom):
-            if not (isinstance(is_equal, BooleanAtom)):
                 return is_equal.negated
 
         return Relational.__new__(cls, lhs, rhs, **options)

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
