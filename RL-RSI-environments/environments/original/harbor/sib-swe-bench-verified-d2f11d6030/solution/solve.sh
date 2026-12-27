#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/contrib/auth/forms.py b/django/contrib/auth/forms.py
index 4b39725..20d8922 100644
--- a/django/contrib/auth/forms.py
+++ b/django/contrib/auth/forms.py
@@ -426,6 +426,7 @@ class AdminPasswordChangeForm(forms.Form):
     def save(self, commit=True):
         """Save the new password."""
         password = self.cleaned_data["password1"]
+        self.user.set_password(password)
         if commit:
             self.user.save()
         return self.user

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
