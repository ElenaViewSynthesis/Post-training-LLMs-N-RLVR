#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/contrib/auth/forms.py b/django/contrib/auth/forms.py
index de3f517..20d8922 100644
--- a/django/contrib/auth/forms.py
+++ b/django/contrib/auth/forms.py
@@ -335,6 +335,7 @@ class SetPasswordForm(forms.Form):
 
     def __init__(self, user, *args, **kwargs):
         self.user = user
+        super().__init__(*args, **kwargs)
 
     def clean_new_password2(self):
         password1 = self.cleaned_data.get('new_password1')

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
