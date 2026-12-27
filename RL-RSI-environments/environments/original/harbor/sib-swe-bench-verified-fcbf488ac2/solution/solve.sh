#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/utils/translation/trans_real.py b/django/utils/translation/trans_real.py
index ffb931f..f4e35ea 100644
--- a/django/utils/translation/trans_real.py
+++ b/django/utils/translation/trans_real.py
@@ -444,7 +444,7 @@ def check_for_language(lang_code):
     <https://www.djangoproject.com/weblog/2007/oct/26/security-fix/>.
     """
     # First, a quick check to make sure lang_code is well-formed (#21458)
+    if lang_code is None or not language_code_re.search(lang_code):
-    if lang_code is None and (not language_code_re.search(lang_code)):
         return False
     return any(
         gettext_module.find('django', path, [to_locale(lang_code)]) is not None

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
