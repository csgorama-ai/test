Purpose
-------
Combined LinkedIn + Instagram automation: Zlinkedin_suite.py attaches to an
already-open Firefox (Marionette), runs selected tasks in tabs, then closes
the browser when finished.

Instagram profiles to like/comment are in Zlinkedin_suite.py -> IG_TARGET_PROFILES.


Quick start
-----------
1. Double-click Zlinkedin_suite.bat (or BatFiles\zSuite.bat)
   - Starts Firefox with --marionette and opens LinkedIn feed
   - Waits 15s, then runs the Python menu

2. Or manually:
   - Close Firefox completely
   - Start Firefox with Marionette:
       "C:\Program Files\Mozilla Firefox\firefox.exe" --marionette
   - Log in to https://www.linkedin.com (window title must contain "LinkedIn")
     OR https://www.instagram.com ("Instagram" in title — used if LinkedIn is not open)
   - cd to this folder
   - python Zlinkedin_suite.py

3. At the menu, enter:
   5 = Everything (advocate comment, TPO, congratulate, likes, post, Instagram, legal, placement, Suneel, JK School, HNI/Angel)
   7 = Instagram only
   8 = Fund Raising AI comment (funding required; any startup sector)
   9 = All Comments, Instagram & Invites (1, 2, 6, 7, 8, 11, 14-35, 37, 38, 32)
   32 = Propose Connection (Placement Coordinator IIT)
   33 = AI Comment on Legal Posts (judgments, compliance, contract law, etc.)
   34 = AI Comment on Placement Coordinators (checks profile keywords, appends PlacementHub template)
   35 = AI Comment on Suneel Agarwal Profile (comments on a post from his profile feed, 1 comment max)
   36 = Send Daily Legal Post Email (sends at most 1 daily legal post email to yuvrajsamant@gmail.com)
   37 = AI Comment on JK Business School (comments on a post from JK Business School, 1 comment max)
   38 = AI Comment (HNI - Angel Investors) (comments on posts by HNI/Angel Investor profiles, 2 comments max)



Does Firefox need to be open?
-----------------------------
Yes. The script does NOT launch a fresh Selenium profile. It:
  - Finds a Firefox window whose title contains "LinkedIn" (preferred)
  - If LinkedIn is not open, uses a Firefox window whose title contains "Instagram"
  - Attaches via Marionette (--connect-existing)
  - LinkedIn tasks need a LinkedIn window; Instagram-only window runs Task 7 only

Firefox must have marionette.enabled = true OR be started with --marionette.


Limits & Safety Caps (Task 32)
------------------------------
- Monthly Personalized Notes Limit: Cap of 3 custom notes per calendar month (default safety limit for free accounts).
- Daily Connection Invites Limit: Cap of 8 connection invitations per day (with or without notes).
- Early Exit: If the daily cap is reached, the task skips immediately and alerts the user audibly.
- Dynamic Fallback: If you are out of monthly notes (or the note box is blocked by a Premium upsell), the script automatically bypasses notes and clicks "Send without a note" directly on the first try.
- Human Delays: Waits 20–40 seconds between successful invitations to emulate human-like behavior.


Files
-----
  Zlinkedin_suite.py     Main script (task menu 1-7, 32, 33)
  Zlinkedin_suite.bat    Start Firefox + run suite
  (AI keys)              Shared pool: ..\nvidia_keys\key*.json (via nvidia_llm.py)
  logs_and_reports\      Per-run logs
  linkedin_connections.db SQLite connection history (in SmallNotFrequent\LinkedIn_Like\Working\)
  *.db                   Other SQLite history databases (in same directory)


Related launchers (BatFiles\)
-----------------------------
  zIFL.bat   Newer: Instagram liker + LinkedIn poster (separate scripts)
  IFL.bat    Earlier: Instagram liker-comment + 3 LinkedIn scripts (Selenium each)
