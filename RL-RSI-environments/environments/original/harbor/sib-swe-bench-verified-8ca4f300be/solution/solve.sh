#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/utils/translation/trans_real.py b/django/utils/translation/trans_real.py
index 0f520fb..f4e35ea 100644
--- a/django/utils/translation/trans_real.py
+++ b/django/utils/translation/trans_real.py
@@ -412,7 +412,7 @@ def npgettext(context, singular, plural, number):
                       "%s%s%s" % (context, CONTEXT_SEPARATOR, plural),
                       number)
     result = ngettext(*msgs_with_ctxt)
+    if CONTEXT_SEPARATOR in result:
-    if CONTEXT_SEPARATOR not in result:
         # Translation not found
         result = ngettext(singular, plural, number)
     return result

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
