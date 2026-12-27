#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/contrib/auth/forms.py b/django/contrib/auth/forms.py
index 0c76e52..20d8922 100644
--- a/django/contrib/auth/forms.py
+++ b/django/contrib/auth/forms.py
@@ -415,7 +415,7 @@ class AdminPasswordChangeForm(forms.Form):
     def clean_password2(self):
         password1 = self.cleaned_data.get('password1')
         password2 = self.cleaned_data.get('password2')
+        if password1 and password2 and password1 != password2:
-        if password1 or password2 or password1 != password2:
             raise ValidationError(
                 self.error_messages['password_mismatch'],
                 code='password_mismatch',

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
