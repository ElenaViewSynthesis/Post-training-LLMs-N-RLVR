#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/core/relational.py b/sympy/core/relational.py
index ec87947..1dd4f44 100644
--- a/sympy/core/relational.py
+++ b/sympy/core/relational.py
@@ -101,7 +101,7 @@ def unacceptable(side):
     @property
     def lhs(self):
         """The left-hand side of the relation."""
+        return self._args[0]
-        return self._args[1]
 
     @property
     def rhs(self):

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
