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

If automated tests are unavailable, perform a manual code-level review and clearly state what was checked.
