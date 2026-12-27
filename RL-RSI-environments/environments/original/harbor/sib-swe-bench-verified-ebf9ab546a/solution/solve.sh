#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/contrib/auth/forms.py b/django/contrib/auth/forms.py
index 8171231..20d8922 100644
--- a/django/contrib/auth/forms.py
+++ b/django/contrib/auth/forms.py
@@ -341,7 +341,7 @@ class SetPasswordForm(forms.Form):
         password1 = self.cleaned_data.get('new_password1')
         password2 = self.cleaned_data.get('new_password2')
         if password1 and password2:
+            if password1 != password2:
-            if not (password1 != password2):
                 raise ValidationError(
                     self.error_messages['password_mismatch'],
                     code='password_mismatch',

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
