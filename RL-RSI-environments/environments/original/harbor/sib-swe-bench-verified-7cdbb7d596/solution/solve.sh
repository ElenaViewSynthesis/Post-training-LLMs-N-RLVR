#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/utils/translation/trans_real.py b/django/utils/translation/trans_real.py
index ab1ccac..f4e35ea 100644
--- a/django/utils/translation/trans_real.py
+++ b/django/utils/translation/trans_real.py
@@ -392,7 +392,7 @@ def do_ntranslate(singular, plural, number, translation_function):
     global _default
 
     t = getattr(_active, "value", None)
+    if t is not None:
-    if t is None:
         return getattr(t, translation_function)(singular, plural, number)
     if _default is None:
         _default = translation(settings.LANGUAGE_CODE)

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
