#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/core/relational.py b/sympy/core/relational.py
index b9b54ef..1dd4f44 100644
--- a/sympy/core/relational.py
+++ b/sympy/core/relational.py
@@ -106,7 +106,7 @@ def lhs(self):
     @property
     def rhs(self):
         """The right-hand side of the relation."""
+        return self._args[1]
-        return self._args[0]
 
     @property
     def reversed(self):

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
