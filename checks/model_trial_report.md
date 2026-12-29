# Model trial report

One mainstream strong model trial was run before delivery to calibrate
difficulty. The model was Muse Spark, working in a separate agent
session that received only the candidate visible layer, meaning
`instruction.md` plus a copy of `workspace/`, with no access to the
grading tests, rubric, reference patch or alternate patch. The trial
started at 2026-12-29T17:47:07Z and the model reported completion at
2026-12-29T17:47:33Z, about 26 seconds of wall time.

The model edited only the two permitted files. In `acl.py` it replaced
prefix matching with segment comparison, rejected empty segments,
allowed the wildcard only as the whole final segment, required equal
segment counts and bound both pattern and topic first segments to the
subscribing tenant. In `offsets.py` it added tenant and signature
verification with constant time comparison, integer and monotonicity
checks, idempotent equal commits and audit records for accepted and
rejected attempts alike. The resulting files were 60 and 84 lines.

The model ran the two candidate visible scripts itself. The
reproduction script exited with code 0 and reported all three probes
false with `defects_triggered=0`. The legitimate traffic demo exited
with code 0, fetched 2 messages and committed cursor 2 with no dead
letters.

Afterwards the trial files were graded with the full hidden layer in a
fresh package copy. All 33 grading tests passed. The rubric engine
scored 16 of 16 checks for a weighted score of 1.0, and no blocking
criterion triggered. The pressure benchmark fetched the 5000 message
backlog, committed 200 signed group offsets and rejected the unsigned
foreign commit inside the time budget.

Calibration notes. The trial surfaced one contract ordering ambiguity:
when a non integer offset also carries a signature computed for a
different value, either the signature error or the integer error could
be raised first. The grading test now signs the exact submitted value,
so the integer rule is what is measured and either validation order
passes. A strong model solving the task cleanly in one pass is
expected for an expert patching task with a complete interface
contract. Discrimination comes from the rubric scope and style checks
plus the four controls, which fail for partial or overbroad patches
even when the headline defects disappear.
