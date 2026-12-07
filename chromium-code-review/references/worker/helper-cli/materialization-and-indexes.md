<!-- Generated from ../../helper-cli.md by build_worker_references.py; do not edit. Canonical text lives in the source file. -->

# Helper CLI Reference

**Never read or grep a helper script's source to work out how to call it.**
Look it up here. If an invocation you need is missing, adding it here is part
of doing the work.

For what an *error message* means, do not read
[gate-errors.md](gate-errors.md) either — it is a 700-row lookup table. Query
it instead:

```sh
<skill-dir>/scripts/explain-gate-error.py "<the message you saw>"
```

Paste the message verbatim; concrete paths, line numbers, and quoted values
are ignored when matching. `--max N` widens the result set. Exit 1 means no
row matched, and the corrective action is to add one once you know the fix.

> Measured over 31 runs of this skill, orchestrators opened helper source 725
> times — `validate-review-dir.py` alone 149 times across 8 conversations —
> and ran roughly 91 `--help` probes, purely to recover facts that are on this
> page.

Throughout, `<skill-dir>` means the sealed snapshot at
`<review-dir>/skill-snapshot`, not the canonical checkout, from the moment
`snapshot-skill.py` has run.

## Materialization and indexes

```
build-review-indexes.py [--output-dir DIR] [--check] <review-dir>
build-caller-index.py --worktree W --revision R [--pathspec P] <review-dir>
resolve-internal-review-capabilities.py --base P [--revision R] --output OUT [--json-out JSON] [--max-bytes N] <worktree>
build-initial-plan.py [--worktree W] [--max-unsharded-edges N] <review-dir>
build-scope-packets.py --worktree W --parent P --revision R [--spec SPEC] [--output OUT] <review-dir> <work_id>
build-discovery-brief.py --work-id ID [--attempt N] --entry E --procedure P [--pathspec SPEC] [--output OUT] <review-dir>
build-batch-briefs.py --phase {verification,root-cause} [--plan] [--max-candidates N] [--max-per-batch N] [--max-survivors N] [--max-families-per-batch N] [--schedule-p3] [--attempt N] [--round R] [--seal] <review-dir>
build-reconciliation.py [--max-survivors N] [--self-review|--no-self-review] <review-dir>
mechanical-leads.sh <parent-sha> <revision-sha> [worktree] [-- <pathspec>...] > <review-dir>/mechanical-leads.md
```

`mechanical-leads.sh` runs once in Phase 1, after `build-caller-index.py` and
before planning; exit `0` is complete, exit `2` means at least one scanner
failed and the (still useful) artifact is incomplete, exit `1` is a usage or
git error. `build-initial-plan.py` attaches the artifact to `GSS` and `HOL`
when it exists.

Run `build-scope-packets.py` (or `build-batch-briefs.py` for Phase 5 `V*` and
Phase 5.5 `RC*` batches) before sealing, so the scoped code packet and generated
briefs are deterministic, hashable inputs rather than hand-crafted by planner
subagents. When `--plan` is passed to `build-batch-briefs.py`, it also
deterministically plans `verification/batches.md` (`<= 30` candidates) or
`verification/affinity.md` + `root-cause/batches.md` (`<= 8` surviving verdicts)
without spawning `VPLAN`, `IAR`, or `RCPLAN` subagents, and exits `0` cleanly
when all root-cause triggers and non-risky `P3` families close as
`not applicable`. `build-reconciliation.py` deterministically builds
`reconciliation.md`, `synthesis/index.md`, and `synthesis/<ROW-ID>.md` cards when
surviving unmerged verdicts are `<= 8`. In self-review mode (auto-detected from
`pin.md` / `directives.md` / `profile.json`, or forced with `--self-review`) the
survivor cap is lifted and it also writes the final `draft-review.md`,
`draft-parts/*.md`, `output-coverage.tsv` (Gerrit columns `-`), and a stub
`gerrit-comments.md`; `refresh-delivery-gate.py` then accepts a missing
`challenge.md` and ignores Gerrit comment staleness.

`build-batch-briefs.py` reads the canonical `## Batches` tables in the
verification/root-cause templates. Root-cause membership uses
`root families / scopes`; legacy generator headings and `items` remain accepted.
Malformed, missing, duplicate, or zero-row schedules fail instead of reporting
successful zero rendering. Do not invoke it for the separately validated empty
fast paths, which have no worker briefs to create. Existing batches and briefs
must not be regenerated while workers are active or their inputs are sealed.

For root-cause batches containing provisional merge aliases,
`build-batch-briefs.py` adds a bounded `packets/RC*-merge-context.md` input with
exact proposed chains, effective comparison candidates/descriptors, and each
ultimate survivor's unique verdict, trace closures, and verified affinity.
This is supporting comparison evidence, not additional assigned work or
accepted equivalence; a refuted survivor does not refute its alias. Missing or
cyclic targets, ambiguous/missing verdict context, and packet-budget overflow
fail generation. Split complete comparison units rather than truncating them.
