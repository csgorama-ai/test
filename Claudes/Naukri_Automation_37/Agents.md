## Mandatory Post-Change Validation

This is mandatory for EVERY code change, including small changes.

After making a change, do not immediately consider the task complete.

The agent must:

- Inspect the changed code for bugs and unintended consequences.
- Check whether the change affects related functionality.
- Run appropriate tests and validation commands.
- Run lint/type checking where applicable.
- Run the production build when appropriate.
- Fix any errors discovered.
- Re-test after fixing errors.
- Only then report the task as complete.

Never assume that a change is correct simply because the code compiles.

For UI changes, also verify:
- Desktop layout
- Mobile/responsive layout
- Existing user flows affected by the change

For API/database changes, also verify:
- Input validation
- Error handling
- Database compatibility
- Authentication/authorization
- Existing API consumers

If automated tests are unavailable, perform a manual code-level review and clearly state what was checked.

# Project Instructions

## Project Context

Before making any changes:

1. Read the project root `README.md`.
2. Treat the root `README.md` as the primary source of project context.
3. Understand the existing architecture, features, setup, dependencies, and important implementation decisions before modifying the code.
4. If `README.md` does not exist, create it before proceeding with substantial changes.
5. Do not unnecessarily rewrite or remove existing project context from `README.md`.

## Mandatory Post-Change Process

After **every code or configuration change**, complete the following steps before considering the change complete:

### 1. Review the Change

* Review all files that were changed.
* Check for bugs, regressions, unintended side effects, and inconsistencies.
* Check related functionality that could be affected by the change.
* Do not assume that a change is correct simply because it compiles.

### 2. Validate the Change

Run the appropriate validation for the change, including where applicable:

* Linting
* Type checking
* Unit/integration tests
* Build
* Relevant application checks

If an error is found:

1. Investigate the cause.
2. Fix the issue.
3. Re-run the relevant validation.
4. Repeat until the change passes validation or a genuine external blocker is identified.

### 3. Update README.md

After every meaningful change, update the root `README.md` so that it accurately reflects the current state of the project.

Update the README when the change affects:

* Project functionality
* Architecture
* Modules or features
* Database structure or important data flows
* APIs or integrations
* Configuration
* Dependencies
* Deployment
* Development/setup instructions
* Important technical decisions
* Known limitations
* Important operational information

Keep the README concise and useful. Do not add unnecessary implementation details.

If the README does not contain a suitable section for the new information, create the appropriate section.

### 4. Update Project Context

The README should remain useful to another developer or AI agent starting work on the project.

When appropriate, maintain sections such as:

* Project Overview
* Current Status
* Architecture
* Main Features
* Technology Stack
* Database
* APIs and Integrations
* Authentication
* Configuration
* Local Development
* Deployment
* Important Technical Decisions
* Known Issues / Limitations
* Future Work

Do not record secrets, passwords, API keys, tokens, or sensitive credentials in `README.md`.

### 5. Save Changes to Local Git

After the change and its validation are complete:

1. Run `git status`.
2. Review the files that will be committed.
3. Make sure no unrelated or sensitive files are included.
4. Add the relevant changed files to Git.
5. Create a local Git commit describing the change.

Use a clear commit message that describes the actual change.

Example:

```bash
git add <relevant-files>
git commit -m "Add employer registration validation"
```

The purpose is to maintain a clean local history of changes.

### Git Rules

* Commit changes locally after completing each meaningful change.
* Do not push to a remote repository unless explicitly instructed by the user.
* Do not use `git add .` blindly. Review `git status` first.
* Do not commit `.env`, credentials, API keys, passwords, private keys, or other secrets.
* Do not overwrite or discard the user's existing uncommitted work.
* Do not amend an existing commit unless explicitly instructed.
* Do not reset, revert, or force-push without explicit instruction.

## Completion Requirement

A task should not be considered complete until:

1. The change has been reviewed.
2. Appropriate validation has been performed.
3. Bugs found during validation have been addressed.
4. `README.md` has been updated when the project context has changed.
5. The relevant changes have been committed to local Git.
6. `git status` has been checked again.

At the end of the task, report:

* What was changed
* What validation was performed
* Whether `README.md` was updated
* The local Git commit created
* Any remaining issues or blockers
