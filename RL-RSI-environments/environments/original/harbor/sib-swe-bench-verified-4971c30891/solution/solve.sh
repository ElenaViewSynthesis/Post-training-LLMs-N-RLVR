#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/utils/translation/trans_real.py b/django/utils/translation/trans_real.py
index df9acc6..f4e35ea 100644
--- a/django/utils/translation/trans_real.py
+++ b/django/utils/translation/trans_real.py
@@ -539,7 +539,7 @@ def get_language_from_request(request, check_path=False):
     except LookupError:
         pass
 
+    accept = request.META.get('HTTP_ACCEPT_LANGUAGE', '')
-    accept = request.META.get('', 'HTTP_ACCEPT_LANGUAGE')
     for accept_lang, unused in parse_accept_lang_header(accept):
         if accept_lang == '*':
             break

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
