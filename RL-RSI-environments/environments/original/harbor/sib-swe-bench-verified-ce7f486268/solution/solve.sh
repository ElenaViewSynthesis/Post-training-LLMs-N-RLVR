#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/core/relational.py b/sympy/core/relational.py
index 08cb8cd..1dd4f44 100644
--- a/sympy/core/relational.py
+++ b/sympy/core/relational.py
@@ -71,7 +71,7 @@ def __new__(cls, lhs, rhs, rop=None, **assumptions):
         # If called directly with an operator, look up the subclass
         # corresponding to that operator and delegate to it
         cls = cls.ValidRelationOperator.get(rop, None)
+        if cls is None:
-        if not (cls is None):
             raise ValueError("Invalid relational operator symbol: %r" % rop)
 
         # XXX: Why should the below be removed when Py2 is not supported?

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
