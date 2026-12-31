# message-broker-sandbox-app

Single command offline container build and clean room execution path
come first in this runbook. The package is a Harbor style B6 security
patching task about a multi tenant message broker. Wildcard
subscriptions match by raw string prefix instead of by topic segment,
so a pattern for one tenant order stream also matches a neighbouring
archive stream and ignores the subscribing tenant entirely. Offset
commits accept any caller who knows a consumer group name, so an
unsigned commit can push another group cursor to the tail and skip
unconsumed messages. The task text in `instruction.md` states the
full interface contract for the segment aware matcher and the signed
offset commit that replace them.

## Runbook

Build the pinned images once, start the broker with its Redis mirror,
then run the live verification profile against the real services.
The Redis driver installs from the committed `requirements.lock` at
image build time. No host ports are published. Every service sits on
the internal Compose network.

    docker compose build
    docker compose up -d cache api
    docker compose --profile verify run --rm verify
    docker compose down -v --rmi local

The solve profile applies one patch into the mounted workspace. The
api supervisor restarts the broker when mounted sources change, so a
patched workspace is what the next verify run measures.

    docker compose --profile solve run --rm solve
    ALT=1 docker compose --profile solve run --rm solve

The same offline verification runs on the host without a container
daemon. It grades fresh temporary copies and prints a JSON summary.

    python3 -B verify.py offline
    sh checks/verify.sh offline

Verification grades the unmodified baseline, the reference patch,
the alternate implementation, both solve modes, and four partial or
overbroad controls. The baseline and every control must fail. Both
solutions must pass every test, the reproduction script, the
pressure benchmark, and the weighted rubric with no blocking
criterion triggered. It also checks seed fixture counts, the SPDX
inventory, code style rules, source depth, and the checksum
manifest. A zero exit code means every expectation held.

To see the defects directly, run the reproduction script against the
unpatched workspace. It exits with code 1 and prints both triggers.
After applying a solution patch in a scratch copy it exits with code
0, while the legitimate traffic demo keeps exiting with code 0
before and after.

    python3 -B workspace/reproduce.py
    python3 -B workspace/run_demo.py

## Layout

The candidate layer is `workspace/` with the broker package, the
HTTP service entry, the synthetic seed, and the reproduction script.
Only `workspace/broker/acl.py` and `workspace/broker/offsets.py` may
change in a candidate patch. The grading layer is `tests/` plus
`rubric.yaml` and `blocking_criteria.yaml`, executed by
`checks/rubric_engine.py` and `checks/run_matrix.py`. The solution
layer is `solution/` with a pure standard library patch applier, the
reference patch, and a structurally different alternate patch.
Evidence from the delivery run lives under `checks/` as plain text
logs, a rubric report, an SPDX inventory, and
`checks/checksums.sha256`, the single checksum manifest for the
package. Provenance and licensing are stated in
`NOTICE_AND_PROVENANCE.md` under the MIT License.

## Teardown

Remove the containers, the internal network, and the local images
when finished. The Redis mirror keeps no persistence, so teardown
leaves no host state behind.

    docker compose down -v --rmi local
