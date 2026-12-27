Our message relay in /home/user/relay is controlled with the script relayctl, and that script keeps getting us into trouble: monitoring hangs when it starts the relay, a reload drops messages, and last week a stop killed a completely different program.

/home/user/relay/docs/service.md says what relayctl has to do. Please rewrite /home/user/relay/relayctl so that it does all of that. It has to stay an executable file under the same name. bash, coreutils, util-linux, procps and python3 with its standard library are there for it to use. Don't change relayd.py or the document.
