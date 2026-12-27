#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sympy/core/relational.py b/sympy/core/relational.py
index be7d627..1dd4f44 100644
--- a/sympy/core/relational.py
+++ b/sympy/core/relational.py
@@ -769,6 +769,18 @@ def __new__(cls, lhs, rhs, **options):
 
         evaluate = options.pop('evaluate', global_parameters.evaluate)
 
+        if evaluate:
+            # First we invoke the appropriate inequality method of `lhs`
+            # (e.g., `lhs.__lt__`).  That method will try to reduce to
+            # boolean or raise an exception.  It may keep calling
+            # superclasses until it reaches `Expr` (e.g., `Expr.__lt__`).
+            # In some cases, `Expr` will just invoke us again (if neither it
+            # nor a subclass was able to reduce to boolean or raise an
+            # exception).  In that case, it must call us with
+            # `evaluate=False` to prevent infinite recursion.
+            r = cls._eval_relation(lhs, rhs)
+            if r is not None:
+                return r
             # Note: not sure r could be None, perhaps we never take this
             # path?  In principle, could use this to shortcut out if a
             # class realizes the inequality cannot be evaluated further.

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
