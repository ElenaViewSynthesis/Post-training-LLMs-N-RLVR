We are moving the harbour network, and nothing may start while we do it. The freeze runs from 2027-02-26 20:00 to 2027-03-01 06:00, and both of these minutes belong to it. The schedules of our machines are in /home/user/ops/crontabs, one file per machine. /home/user/ops/SCHEDULES.md explains the format. Please follow it exactly, because our scheduler is not quite the usual cron.

I need two things:

1. /home/user/ops/bin/cronnext, an executable Python 3 program that uses only the standard library. Called as `cronnext "<schedule>" "<YYYY-MM-DD HH:MM>" <count>`, it prints the next <count> start times after the given time, earliest first, one per line, as YYYY-MM-DD HH:MM. The given time itself doesn't count. It looks ten years ahead: if there are fewer start times than asked for, it prints the ones there are and still exits with status 0. For a schedule that SCHEDULES.md doesn't allow, it prints nothing to standard output, says what is wrong on standard error and exits with status 2. It has to answer within five seconds, also for schedules that start rarely or never.

2. /home/user/ops/freeze.json with every job that would start during the freeze. It is a JSON object whose keys are the machines (the file name without .cron). Each value is a list with one object per job, in the order of the file: "line" is the job's line number in the file, counted from 1, "first" is its first start during the freeze, written as above, and "starts" is how often it would start during the freeze. Leave out jobs that wouldn't start, and machines without any such job.

Don't change the files in /home/user/ops/crontabs.
