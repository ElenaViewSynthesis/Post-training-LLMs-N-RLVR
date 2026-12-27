#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/utils/translation/trans_real.py b/django/utils/translation/trans_real.py
index 15b41d9..f4e35ea 100644
--- a/django/utils/translation/trans_real.py
+++ b/django/utils/translation/trans_real.py
@@ -370,7 +370,7 @@ def gettext(message):
 def pgettext(context, message):
     msg_with_ctxt = "%s%s%s" % (context, CONTEXT_SEPARATOR, message)
     result = gettext(msg_with_ctxt)
+    if CONTEXT_SEPARATOR in result:
-    if CONTEXT_SEPARATOR not in result:
         # Translation not found
         result = message
     elif isinstance(message, SafeData):

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
