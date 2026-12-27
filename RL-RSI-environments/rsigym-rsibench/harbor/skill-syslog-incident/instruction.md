The ticket shop of our ferries was down this morning, and I have to write the report. The logs of the three machines are in /home/user/incident/logs, and /home/user/incident/RUNBOOK.md says how to read them and what the terms mean. Please find out what happened and write /home/user/incident/incident.json, a JSON object with these keys:

- "start" and "end": when the incident started and ended
- "cause": an object with the "host", "app" and "msgid" of the cause
- "errors": an object that maps each host to its number of errors during the incident; hosts without errors don't appear
- "lost_orders": the sorted list of the lost orders
