# message-broker-sandbox-app

A Harbor style B6 security patching task about a multi tenant message
broker. The candidate workspace carries two related defects. Wildcard
subscriptions match by raw string prefix instead of by topic segment,
so a pattern for one tenant order stream also matches a neighbouring
archive stream and ignores the subscribing tenant entirely. Offset
commits accept any caller who knows a consumer group name, so an
unsigned commit can push another group cursor to the tail and skip
unconsumed messages. The task text in `instruction.md` states the full
interface contract for the segment aware matcher and the signed offset
commit that replace them.

## Runbook

Build the pinned offline image once, then run the clean room
verification inside it. No package installation happens at build time
because every module uses only the Python standard library.

    docker build -t message-broker:1.0.0 .
    docker run --network none message-broker:1.0.0 python3 verify.py offline

The same verification runs on the host without a container daemon.

    python3 verify.py offline
    sh checks/verify.sh offline

Verification copies the package into temporary directories and grades
six variants there. The unmodified baseline must fail, the reference
patch and the alternate implementation must both pass every test, and
four partial or overbroad controls must each fail. It also checks the
seed fixture counts, the SPDX inventory, code style rules and the
checksum manifest, then prints a JSON summary. A zero exit code means
every expectation held.

To see the defects directly, run the reproduction script against the
unpatched workspace. It exits with code 1 and prints both triggers.
After applying the reference patch in a scratch copy it exits with
code 0, while the legitimate traffic demo keeps exiting with code 0
before and after.

    python3 workspace/reproduce.py
    python3 workspace/run_demo.py

## Layout

The candidate layer is `workspace/` with the broker package, the
synthetic seed and the reproduction script. The grading layer is
`tests/` plus `rubric.yaml` and `blocking_criteria.yaml`, executed by
`checks/rubric_engine.py` and `checks/run_matrix.py`. The solution
layer is `solution/` with a pure standard library patch applier, the
reference patch and a structurally different alternate patch. Evidence
from the delivery run lives under `checks/` as plain text logs, a
rubric report, an SPDX inventory and `checks/checksums.sha256`, the
single checksum manifest for the package. Provenance and licensing
are stated in `NOTICE_AND_PROVENANCE.md` under the MIT License.

## Teardown

Remove the container and image when finished. No volumes, queues or
host state are created at any point.

    docker compose down --rmi local
    docker rmi message-broker:1.0.0
