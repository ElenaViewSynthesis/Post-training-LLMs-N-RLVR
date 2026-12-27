#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/core/relational.py b/sympy/core/relational.py
index 0a1f3c0..1dd4f44 100644
--- a/sympy/core/relational.py
+++ b/sympy/core/relational.py
@@ -149,7 +149,7 @@ def reversedsign(self):
         -x > -1
         """
         a, b = self.args
+        if not (isinstance(a, BooleanAtom) or isinstance(b, BooleanAtom)):
-        if isinstance(a, BooleanAtom) or isinstance(b, BooleanAtom):
             ops = {Eq: Eq, Gt: Lt, Ge: Le, Lt: Gt, Le: Ge, Ne: Ne}
             return Relational.__new__(ops.get(self.func, self.func), -a, -b)
         else:

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
