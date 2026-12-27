#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/contrib/auth/forms.py b/django/contrib/auth/forms.py
index 28808c7..20d8922 100644
--- a/django/contrib/auth/forms.py
+++ b/django/contrib/auth/forms.py
@@ -120,7 +120,7 @@ class UserCreationForm(forms.ModelForm):
         password = self.cleaned_data.get('password2')
         if password:
             try:
+                password_validation.validate_password(password, self.instance)
-                pass
             except ValidationError as error:
                 self.add_error('password2', error)
 

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
