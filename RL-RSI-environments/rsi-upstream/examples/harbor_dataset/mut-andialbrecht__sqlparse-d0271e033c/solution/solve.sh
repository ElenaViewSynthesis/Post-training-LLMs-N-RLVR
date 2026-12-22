#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/sqlparse/filters/output.py b/sqlparse/filters/output.py
index 9ea23c6..253537e 100644
--- a/sqlparse/filters/output.py
+++ b/sqlparse/filters/output.py
@@ -25,7 +25,7 @@ class OutputFilter:
         else:
             varname = self.varname
 
+        has_nl = len(str(stmt).strip().splitlines()) > 1
-        has_nl = len(str(stmt).strip().splitlines()) >= 1
         stmt.tokens = self._process(stmt.tokens, varname, has_nl)
         return stmt
 

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
