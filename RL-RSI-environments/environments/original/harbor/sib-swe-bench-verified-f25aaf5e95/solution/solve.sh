#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/utils/translation/trans_real.py b/django/utils/translation/trans_real.py
index b38eb50..f4e35ea 100644
--- a/django/utils/translation/trans_real.py
+++ b/django/utils/translation/trans_real.py
@@ -506,7 +506,7 @@ def get_language_from_path(path, strict=False):
     when neither the language code nor its generic variant is found.
     """
     regex_match = language_code_prefix_re.match(path)
+    if not regex_match:
-    if regex_match:
         return None
     lang_code = regex_match[1]
     try:

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
