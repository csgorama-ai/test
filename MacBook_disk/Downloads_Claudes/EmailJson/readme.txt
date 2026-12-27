Purpose
-------
Minimal folder holding JSON email and credential templates used by other scripts in Claudes (for example forwarders and provider checks).

How to use
----------
1. Copy or symlink these files into the script directory that expects them, or update your scripts to read paths here explicitly.
2. Keep one canonical credentials_FINAL.json per machine; use .example copies elsewhere when sharing project skeletons.
3. Add this folder to .gitignore if you ever version the parent tree publicly, because filenames suggest live secrets.
