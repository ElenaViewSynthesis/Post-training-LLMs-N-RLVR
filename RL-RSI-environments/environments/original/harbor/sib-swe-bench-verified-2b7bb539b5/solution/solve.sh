#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/utils/translation/trans_real.py b/django/utils/translation/trans_real.py
index 560e80a..f4e35ea 100644
--- a/django/utils/translation/trans_real.py
+++ b/django/utils/translation/trans_real.py
@@ -284,6 +284,8 @@ def deactivate():
     Uninstall the active translation object so that further _() calls resolve
     to the default translation object.
     """
+    if hasattr(_active, "value"):
+        del _active.value
 
 
 def deactivate_all():

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
