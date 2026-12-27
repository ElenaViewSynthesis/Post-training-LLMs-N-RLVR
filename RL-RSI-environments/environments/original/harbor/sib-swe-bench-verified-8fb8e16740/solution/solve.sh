#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/core/relational.py b/sympy/core/relational.py
index f498a2f..1dd4f44 100644
--- a/sympy/core/relational.py
+++ b/sympy/core/relational.py
@@ -356,7 +356,7 @@ def _eval_simplify(self, **kwargs):
                             r = r.func(newexpr, -constant/scale)
                         else:
                             # keep first term on lhs
+                            lhsterm = nzm[0][0]*nzm[0][1]
-                            lhsterm = nzm[0][0]*nzm[0][0]
                             del nzm[0]
                             newexpr = Add(*[i*j for i, j in nzm])
                             r = r.func(lhsterm, -newexpr)

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
