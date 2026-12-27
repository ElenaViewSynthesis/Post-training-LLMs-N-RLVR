#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/utils/translation/trans_real.py b/django/utils/translation/trans_real.py
index e9a9ca6..f4e35ea 100644
--- a/django/utils/translation/trans_real.py
+++ b/django/utils/translation/trans_real.py
@@ -97,6 +97,7 @@ class TranslationCatalog:
                 break
         else:
             self._catalogs.insert(0, trans._catalog.copy())
+            self._plurals.insert(0, trans.plural)
 
     def get(self, key, default=None):
         missing = object()

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
