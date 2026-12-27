#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/contrib/auth/forms.py b/django/contrib/auth/forms.py
index 8632dcd..20d8922 100644
--- a/django/contrib/auth/forms.py
+++ b/django/contrib/auth/forms.py
@@ -428,7 +428,7 @@ class AdminPasswordChangeForm(forms.Form):
         password = self.cleaned_data["password1"]
         self.user.set_password(password)
         if commit:
+            self.user.save()
-            pass
         return self.user
 
     @property

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
