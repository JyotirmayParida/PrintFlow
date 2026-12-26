# PrintFlow | Solo project

Extract the entire folder to a writable location, such as a local Projects folder Open the folder containing AGENTS.md in VS Code. Open the Codex extension and sign in with ChatGPT. Run one stage at a time in the local workspace.

Send the following message, starting with 01 and replacing the number only after checking the result.

    Read AGENTS.md and docs/PROGRESS.md. Open the file in prompts/ beginning with 01-. Execute only that stage, including checks and the progress entry. Stop and report the verdict.

If a stage fails, send this in the same thread.

    Stay on the current stage. Read the progress log and reproduce the failure. Fix its root cause with minimal changes. Re-run the failed check and regressions. Update the log with evidence. Stop before the next stage.

If the thread resets, start with the same stage message and correct number. For a local Git checkpoint after a successful stage, ask Codex to review the diff, exclude generated files, secrets and documents, and commit only the completed project changes locally. Do not publish until you have reviewed the files.

Use the sample PDF in reference/ for tests. Leave the old launcher alone. The new launcher is created in stage 09. No cloud hosting is required. A phone and laptop on a trusted network are needed for the final QR check. A second browser tab works for development. Do not use private documents.

For an existing checkout, [resume at the handoff](docs/PRINTFLOW-HANDOFF.md). Do not replay completed stages.

## Stages
- 01-environment
- 02-foundation
- 03-storage
- 04-access
- 05-orders
- 06-virtual-printer
- 07-scheduling
- 08-interfaces
- 09-windows-release
- 10-verification
- 11-experiments
- 12-submission
