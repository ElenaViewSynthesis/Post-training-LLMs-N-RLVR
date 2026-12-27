#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/utils/translation/trans_real.py b/django/utils/translation/trans_real.py
index 123d33a..f4e35ea 100644
--- a/django/utils/translation/trans_real.py
+++ b/django/utils/translation/trans_real.py
@@ -568,6 +568,8 @@ def parse_accept_lang_header(lang_string):
     """
     result = []
     pieces = accept_language_re.split(lang_string.lower())
+    if pieces[-1]:
+        return ()
     for i in range(0, len(pieces) - 1, 3):
         first, lang, priority = pieces[i:i + 3]
         if first:

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
