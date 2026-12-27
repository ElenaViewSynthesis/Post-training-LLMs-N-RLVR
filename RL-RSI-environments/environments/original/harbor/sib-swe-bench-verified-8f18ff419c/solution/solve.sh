#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/core/relational.py b/sympy/core/relational.py
index aeefc88..1dd4f44 100644
--- a/sympy/core/relational.py
+++ b/sympy/core/relational.py
@@ -727,7 +727,7 @@ def __new__(cls, lhs, rhs, **options):
             if isinstance(is_equal, BooleanAtom):
                 return is_equal.negated
 
+        return Relational.__new__(cls, lhs, rhs, **options)
-        return Relational.__new__(lhs, cls, rhs, **options)
 
     @classmethod
     def _eval_relation(cls, lhs, rhs):

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
