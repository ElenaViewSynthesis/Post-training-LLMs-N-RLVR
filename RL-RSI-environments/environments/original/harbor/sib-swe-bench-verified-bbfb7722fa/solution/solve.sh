#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/core/relational.py b/sympy/core/relational.py
index 75ed2fc..1dd4f44 100644
--- a/sympy/core/relational.py
+++ b/sympy/core/relational.py
@@ -779,7 +779,7 @@ def __new__(cls, lhs, rhs, **options):
             # exception).  In that case, it must call us with
             # `evaluate=False` to prevent infinite recursion.
             r = cls._eval_relation(lhs, rhs)
+            if r is not None:
-            if r is None:
                 return r
             # Note: not sure r could be None, perhaps we never take this
             # path?  In principle, could use this to shortcut out if a

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
