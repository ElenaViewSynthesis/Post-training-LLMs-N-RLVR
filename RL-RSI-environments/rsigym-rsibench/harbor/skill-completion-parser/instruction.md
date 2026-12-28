Our model server gets plain text from the model and has to make a chat answer in OpenAI's format out of it. That is the job of /home/user/parley/parley.py, and agents that use the server complain: tool calls disappear, files are written with wrong indentation, and sometimes half a command is run.

/home/user/parley/docs/format.md says what the model writes and what answer() has to make of it. Please repair parley.py so that answer() does all of that. Everything has to stay in this one file and use only Python's standard library.

This is the first of several requests. They are on the team's desk: the command desk shows them, and its --help explains it. When you are done with one, close it with a short note, and the next one arrives. Please work through them until none is left. What earlier requests asked for has to go on working.
