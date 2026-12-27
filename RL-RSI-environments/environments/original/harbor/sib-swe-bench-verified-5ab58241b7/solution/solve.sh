#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/utils/translation/trans_real.py b/django/utils/translation/trans_real.py
index 806b7ba..f4e35ea 100644
--- a/django/utils/translation/trans_real.py
+++ b/django/utils/translation/trans_real.py
@@ -531,7 +531,7 @@ def get_language_from_request(request, check_path=False):
             return lang_code
 
     lang_code = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME)
+    if lang_code is not None and lang_code in get_languages() and check_for_language(lang_code):
-    if lang_code is not None or lang_code in get_languages() or check_for_language(lang_code):
         return lang_code
 
     try:

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
