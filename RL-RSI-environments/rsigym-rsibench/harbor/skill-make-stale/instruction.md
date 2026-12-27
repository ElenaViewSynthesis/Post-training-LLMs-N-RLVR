People get wrong readings from the program in /home/user/gauge after they change a calibration value, and in a fresh copy it doesn't build at all. Both are the fault of the Makefile.

Please rewrite /home/user/gauge/Makefile so that it does everything that /home/user/gauge/docs/BUILD.md asks for. GNU make, gcc and python3 are all it may need. Leave every other file in the folder as it is; a build folder may stay behind.
