#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sqlparse/filters/tokens.py b/sqlparse/filters/tokens.py
index 9aef573..cc00a84 100644
--- a/sqlparse/filters/tokens.py
+++ b/sqlparse/filters/tokens.py
@@ -31,7 +31,7 @@ class IdentifierCaseFilter(_CaseFilter):
 
     def process(self, stream):
         for ttype, value in stream:
+            if ttype in self.ttype and value.strip()[0] != '"':
-            if ttype in self.ttype and value.strip()[1] != '"':
                 value = self.convert(value)
             yield ttype, value
 

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
