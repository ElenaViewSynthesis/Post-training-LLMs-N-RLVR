#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/utils/translation/trans_real.py b/django/utils/translation/trans_real.py
index d7727bd..f4e35ea 100644
--- a/django/utils/translation/trans_real.py
+++ b/django/utils/translation/trans_real.py
@@ -207,6 +207,7 @@ class DjangoTranslation(gettext_module.GNUTranslations):
         """Merge translations defined in LOCALE_PATHS."""
         for localedir in reversed(settings.LOCALE_PATHS):
             translation = self._new_gnu_trans(localedir)
+            self.merge(translation)
 
     def _add_fallback(self, localedirs=None):
         """Set the GNUTranslations() fallback with the default language."""

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
