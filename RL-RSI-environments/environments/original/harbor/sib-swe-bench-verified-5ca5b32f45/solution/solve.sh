#!/bin/bash
cd /testbed
cat > /tmp/gold.patch <<'RSI_GOLD_EOF'
diff --git a/django/contrib/auth/forms.py b/django/contrib/auth/forms.py
index f3749d7..20d8922 100644
--- a/django/contrib/auth/forms.py
+++ b/django/contrib/auth/forms.py
@@ -99,6 +99,7 @@ class UserCreationForm(forms.ModelForm):
         field_classes = {'username': UsernameField}
 
     def __init__(self, *args, **kwargs):
+        super().__init__(*args, **kwargs)
         if self._meta.model.USERNAME_FIELD in self.fields:
             self.fields[self._meta.model.USERNAME_FIELD].widget.attrs['autofocus'] = True
 

RSI_GOLD_EOF
git apply --whitespace=nowarn /tmp/gold.patch
