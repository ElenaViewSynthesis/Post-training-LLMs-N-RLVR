#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/contrib/auth/forms.py b/django/contrib/auth/forms.py
index 783e802..20d8922 100644
--- a/django/contrib/auth/forms.py
+++ b/django/contrib/auth/forms.py
@@ -379,7 +379,7 @@ class PasswordChangeForm(SetPasswordForm):
         Validate that the old_password field is correct.
         """
         old_password = self.cleaned_data["old_password"]
+        if not self.user.check_password(old_password):
-        if self.user.check_password(old_password):
             raise ValidationError(
                 self.error_messages['password_incorrect'],
                 code='password_incorrect',

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
