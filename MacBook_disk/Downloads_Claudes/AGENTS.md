# AI Assistant Guidelines & Best Practices

## 1. Coding Standards and Consistency
- **Strict Adherence to Existing Code**: Whenever a script is written or modified, you MUST strictly follow the original established practices, coding patterns, variable naming conventions, and logic flow found within this project.
- **No New Paradigms**: Do not introduce new architectural paradigms, third-party libraries, or completely different coding styles unless explicitly instructed by the user. Maintain the current style.
- **Match the Environment**: Ensure any new scripts match the existing directory structures, configuration loading mechanisms (e.g., how JSON configs are parsed), and logging styles used in neighboring scripts.

## 2. General Principles
- Carefully read surrounding files before writing new ones to understand the context.
- When generating new features, look for existing utility functions or configurations and reuse them.

## 3. Network Activity Must Be Human Speed (all projects)
User rule, 2026-12-09, after UKG blocked the home network ("Too many attempts were detected from this network").
- **Every script and every test/probe/debug run** that touches a website or online service must run at human speed, never machine speed. This covers job sites, ATS portals, LinkedIn, Naukri, Twitter, WhatsApp, Google/Bing/Brave, archives, APIs and email (IMAP/SMTP).
- **Minimum pacing**: 60-150 s between applications/posts/messages; 6-15 s between page loads or API reads; 3-7 s after each form step; 0.6-1.8 s "think" pause before clicks; typing key by key (60-140 ms per key).
- **No parallel requests** to the same site (no thread pools against one host). One browser, one tab of activity at a time.
- **Sign-in / sign-up / one-time-code requests**: at most 4 per site per hour, counted across all runs (including debugging). Reuse an existing session instead of signing in again.
- **Debugging counts too**: repeated probes against the same site must also be spaced out. Prefer reading saved screenshots/logs over re-opening the site.
- **When a site says "too many attempts", rate-limits (HTTP 429), or shows a block page: stop all activity to that site immediately** and wait at least 45 minutes before one single retry. Never try to work around a block.
- In ATS scripts use `ATS/shared/human.py` (`pause`, `think`, `type_text`, `signin_allowed`); values live in `ATS/config/settings.json` -> `human_pace`.

## 4. Task List: Work Continuously, Never Wait (all projects)
User rule, 2026-12-13.
- The task list / pipeline is `/Volumes/Seagate/TASKS.md` (Seagate disk root). Read it at the start of every session.
- **Every scripting request and every major task goes into the list FIRST** (user rule, 2026-12-16), before any work
  starts: what was asked (in Sandeep's words where it matters), every requirement and constraint he gave, and the
  open steps. Requirements added later in the chat are added to the same task straight away. Reason: with many
  instructions in the chat window, items get missed; the list is the record that is worked from and checked off.
- **New requests while a task is in progress** go into the list; the work in progress is NOT stopped or interrupted.
- **Do not wait for Sandeep to start a task.** As soon as the current task or run is over, take the next pending task
  from the list straight away, without asking for permission to start.
- **Blocked tasks** (need credentials, account lists or a decision from Sandeep): ask once, move the task under
  "Waiting for Sandeep", and carry on with the next task. Never sit idle while unblocked tasks remain.
- While a long run is going (a scrape, an apply run, a queued job), work on other tasks that do not clash with it
  (one automation per site at a time, section 3).
- Keep the list current: status line on the task in progress, move finished tasks to "Done" with the date.
