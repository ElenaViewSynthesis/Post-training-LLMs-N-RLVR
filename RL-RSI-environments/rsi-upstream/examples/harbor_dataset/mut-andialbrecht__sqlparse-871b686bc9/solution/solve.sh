#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sqlparse/tokens.py b/sqlparse/tokens.py
index 1c35704..143f66b 100644
--- a/sqlparse/tokens.py
+++ b/sqlparse/tokens.py
@@ -20,6 +20,8 @@ class _TokenType(tuple):
 
     def __getattr__(self, name):
         # don't mess with dunder
+        if name.startswith('__'):
+            return super().__getattr__(self, name)
         new = _TokenType(self + (name,))
         setattr(self, name, new)
         new.parent = self

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
