I look after the bookings of our rowing club. The program that uses the database is getting a new version, and the database has to change with it: /home/user/club/docs/schema_v4.md describes the new schema and how the old data gets there.

Please write /home/user/club/migrate.py, called as `python3 migrate.py <database>`, with nothing but Python's standard library. Other clubs will use it on their databases too, so it has to do everything the document says, also in cases that ours doesn't have.

Then migrate our own database, /home/user/club/club.db. It has a few typing errors that can't be converted. Our secretary has looked up the right values: they are in /home/user/club/docs/corrections.csv (table, id, column, value). Enter them in club.db first.
