Somebody tidied up our repository /home/user/kiln and went too far. The branch release/3.2 is gone, and its reflog too. So is notes/announce-3.2.md, which had been staged but never committed. The commits and the text should still be in the repository's object database. /home/user/kiln/docs/releasing.md explains how our release branches look.

Please do three things:

1. Recreate the branch release/3.2 so that it points to the last commit of the valid release.
2. Put the approved announcement for 3.2 back as notes/announce-3.2.md in the working tree, byte for byte, without committing it.
3. Write /home/user/recovery.json, a JSON object with three keys: "tip" is the full hash of the commit that release/3.2 points to, "steps" is the list of the full hashes of all its steps, first to last, and "changed" is the sorted list of the paths that differ between main and release/3.2.

Stay on main. Don't create any commits, and leave all other branches and tags as they are.
