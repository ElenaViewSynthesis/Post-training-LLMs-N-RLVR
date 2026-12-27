Squashed migration is not marked as unapplied
Description

		(last modified by Markus Holtermann)

When unapplying a squashed migration and the replaced migration files are still around, the MigrationExecutor mark the squash migration as unapplied, too, not only the replaced migrations.

Hints from the issue discussion:

While working on #24800 I realized that the issue is actually not fully correct. The squashed migration is not marked as applied.
PR: ​https://github.com/django/django/pull/5280
The commit this depends on is moved to "Work in progress" status, so moving this off the checkin queue.
Updated ticket, since original PR was closed.
"Has patch + Patch needs improvement" is the correct status.
