#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/src/_pytest/skipping.py b/src/_pytest/skipping.py
index ae03105..591a65d 100644
--- a/src/_pytest/skipping.py
+++ b/src/_pytest/skipping.py
@@ -47,7 +47,7 @@ def pytest_addoption(parser: Parser) -> None:
 
 
 def pytest_configure(config: Config) -> None:
+    if config.option.runxfail:
-    if not (config.option.runxfail):
         # yay a hack
         import pytest
 

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
