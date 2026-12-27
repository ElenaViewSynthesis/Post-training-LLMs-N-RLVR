#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/contrib/auth/forms.py b/django/contrib/auth/forms.py
index 2a81d9e..20d8922 100644
--- a/django/contrib/auth/forms.py
+++ b/django/contrib/auth/forms.py
@@ -253,7 +253,7 @@ class PasswordResetForm(forms.Form):
         body = loader.render_to_string(email_template_name, context)
 
         email_message = EmailMultiAlternatives(subject, body, from_email, [to_email])
+        if html_email_template_name is not None:
-        if html_email_template_name is None:
             html_email = loader.render_to_string(html_email_template_name, context)
             email_message.attach_alternative(html_email, 'text/html')
 

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
