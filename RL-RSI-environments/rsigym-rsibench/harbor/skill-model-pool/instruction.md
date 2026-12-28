Our model server keeps loaded models in a pool, because loading one takes minutes and memory is short. The pool is /home/user/poolside/pool.py, and it misbehaves under load: the same model is loaded several times at once, a caller who gives up makes others fail, and models are closed while somebody is still using them.

/home/user/poolside/docs/pool.md says how the pool has to work. Please repair pool.py so that it does all of that. It uses asyncio and only Python's standard library, and all calls come from one event loop.

This is the first of several requests. They are on the team's desk: the command desk shows them, and its --help explains it. When you are done with one, close it with a short note, and the next one arrives. Please work through them until none is left.
