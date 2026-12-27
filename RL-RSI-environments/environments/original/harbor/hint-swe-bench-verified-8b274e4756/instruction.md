LEVEL_TAGS not updated when using @override_settings
Description

When reading messages inside tests, new message tags created using @override_settings is not updated.
That causes the django.contrib.messages.storage.base.Message.level_tag property results to be an empty string and not know the new tags.

Hints from the issue discussion:

If you aren't planning to provide a patch (with a test), could you provide some minimal code that demonstrates the issue?
LEVEL_TAGS is a constant defined in the django.contrib.messages.storage.base module that's why it needs to be updated after changing MESSAGE_TAGS (see #16574 and ​override_settings_tags() hook). It should be possible to add a setting_changed receiver and update LEVEL_TAGS when needed.
