#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/contrib/auth/forms.py b/django/contrib/auth/forms.py
index 2d66309..20d8922 100644
--- a/django/contrib/auth/forms.py
+++ b/django/contrib/auth/forms.py
@@ -106,7 +106,7 @@ class UserCreationForm(forms.ModelForm):
     def clean_password2(self):
         password1 = self.cleaned_data.get("password1")
         password2 = self.cleaned_data.get("password2")
+        if password1 and password2 and password1 != password2:
-        if password1 or password2 or password1 != password2:
             raise ValidationError(
                 self.error_messages['password_mismatch'],
                 code='password_mismatch',

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
