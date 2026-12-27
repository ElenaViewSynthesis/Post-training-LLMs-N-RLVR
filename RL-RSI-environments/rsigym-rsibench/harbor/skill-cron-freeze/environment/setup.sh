mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/ops
mkdir -p /home/user/ops/crontabs
cd /home/user/ops
cat > SCHEDULES.md <<'MD'
# Schedules

Every machine has one file, `crontabs/<machine>.cron`. Each line is one of these:

- empty, or a comment that starts with `#`
- a setting such as `MAILTO=ops@lantern-ferries.example`
- a job: a schedule, then the command

## Fields

A schedule has five fields, separated by spaces: minute (0-59), hour (0-23), day of the month (1-31), month (1-12) and day of the week (0-7, where 0 and 7 are both Sunday).

Months and weekdays can also be written as English names of three letters, in upper or lower case: `jan` to `dec` and `sun` to `sat`. A name stands for its number, and `sun` stands for 0.

A field is one part, or several separated by commas. A part is

- `*`: every value
- a number, or a range such as `8-17`, which includes both ends
- `*` or a range with a step: for the minute, `*/20` is 0, 20 and 40, and `10-50/20` is 10, 30 and 50

Nothing else is allowed. That goes for values outside the limits, ranges that run backwards, a step of 0, a step after a single number, empty parts and any other number of fields.

## Days

A day field is restricted if it is anything but a plain `*`. If one of the two day fields is restricted, that one decides. If both are, the job starts on every day that matches at least one of them. The month has to match in any case.

## Short forms

`@hourly` is `0 * * * *`, `@daily` is `0 0 * * *`, `@weekly` is `0 0 * * 0`, `@monthly` is `0 0 1 * *` and `@yearly` is `0 0 1 1 *`. There are no others.

## Two comments that matter

- `# retired` as the first line of a file: the machine is switched off, and none of its jobs start.
- `# paused until YYYY-MM-DD HH:MM` on the line directly above a job: the job doesn't start before that time. From that minute on it does.
MD
cat > crontabs/anchor.cron <<'CRON'
# Anchor: web front
MAILTO=ops@lantern-ferries.example
*/20 6-22 * * * /srv/web/bin/warm-cache
0 3 * * sun /srv/web/bin/rotate-logs
# paused until 2027-02-28 12:00
30 */6 * * * /srv/web/bin/sync-tariffs
0 0 1 * 5 /srv/web/bin/monthly-report
CRON
cat > crontabs/beacon.cron <<'CRON'
SHELL=/bin/sh
@daily /opt/ledger/close-day
@weekly /opt/ledger/archive
15 23 28-31 2 * /opt/ledger/month-end
0 12 29 2 * /opt/ledger/leap-check
5,35 4 * * 1-5 /opt/ledger/import
CRON
cat > crontabs/capstan.cron <<'CRON'
# retired
*/5 * * * * /usr/local/bin/heartbeat
@hourly /usr/local/bin/report
CRON
cat > crontabs/davit.cron <<'CRON'
# Davit: backups
10-50/20 1 * * 6,7 /usr/local/bin/snapshot
0 22 * feb fri /usr/local/bin/offsite
# paused until 2027-03-15 00:00
0 4 * * * /usr/local/bin/prune
45 5 1-7 * mon /usr/local/bin/verify
CRON
cat > crontabs/estuary.cron <<'CRON'
# Estuary: mail, quiet at weekends
0 9 * * 1-5 /srv/mail/digest
30 19 * * fri /srv/mail/weekly
0 7 1 3 * /srv/mail/spring
CRON
