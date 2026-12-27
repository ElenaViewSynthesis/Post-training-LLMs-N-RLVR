#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/utils/translation/trans_real.py b/django/utils/translation/trans_real.py
index 0123c8a..f4e35ea 100644
--- a/django/utils/translation/trans_real.py
+++ b/django/utils/translation/trans_real.py
@@ -110,7 +110,7 @@ class TranslationCatalog:
     def plural(self, msgid, num):
         for cat, plural in zip(self._catalogs, self._plurals):
             tmsg = cat.get((msgid, plural(num)))
+            if tmsg is not None:
-            if not (tmsg is not None):
                 return tmsg
         raise KeyError
 

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
