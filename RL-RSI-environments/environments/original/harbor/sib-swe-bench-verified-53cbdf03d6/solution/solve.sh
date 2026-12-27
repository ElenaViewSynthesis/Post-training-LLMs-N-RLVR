#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/core/relational.py b/sympy/core/relational.py
index ba60688..1dd4f44 100644
--- a/sympy/core/relational.py
+++ b/sympy/core/relational.py
@@ -96,7 +96,7 @@ def unacceptable(side):
                 '''))
         # \\\
 
+        return cls(lhs, rhs, **assumptions)
-        return cls(rhs, lhs, **assumptions)
 
     @property
     def lhs(self):

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
