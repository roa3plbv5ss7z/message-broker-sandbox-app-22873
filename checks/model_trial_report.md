# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gemini-4-carbon-low` via Google Gemini API in an isolated read-only clean-room session with zero filesystem/shell tool calls) on a physically isolated clean-room workspace containing only the starter source tree and `instruction.md`. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_M1 | gemini-4-carbon-low | 20144 / 1604 | 17.903 s | edited 1 file(s) |
| 2 | blind_model_attempt_M2 | gemini-4-carbon-low | 18343 / 102 | 6.095 s | edited 0 file(s) |
| 3 | blind_model_attempt_M3 | gemini-4-carbon-low | 17085 / 12385 | 109.762 s | edited 1 file(s) |
| 4 | blind_model_attempt_M4 | gemini-4-carbon-low | 16693 / 130 | 5.474 s | edited 0 file(s) |
| 5 | blind_model_live_grading | gemini-4-carbon-low (cumulative clean-room diff) | 0 / 0 | 25.266 s | exit 0; Ran 35 tests in 2.418s / OK |

## Calibration Summary

- Total API-metered tokens consumed: `72265` input tokens, `14221` output tokens.
- Distinct files modified autonomously by the blind model: `2` (`workspace/broker/acl.py, workspace/broker/offsets.py`).
- Complete unified diff preserved in `checks/model_trial_diff.patch` (`5758` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 0` (`exit 0; Ran 35 tests in 2.418s | OK`).
