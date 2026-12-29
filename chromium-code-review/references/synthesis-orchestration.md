# Synthesis Orchestration

Load this file only when Phase 7 becomes runnable. It governs bounded drafting,
challenge rounds, and freshness-safe delivery; worker content rules remain in
`synthesis-and-output.md` and `verification-and-fixes.md`.

## Contents

- [Phase 7 — Draft Review](#phase-7--draft-review)
- [Phase 8 — Synthesis Challenge](#phase-8--synthesis-challenge)
- [Phase 9 — Delivery](#phase-9--delivery)

## Phase 7 — Draft Review

**Self-review:** skip this phase; `build-reconciliation.py` already wrote
the draft, fragments, and `output-coverage.tsv` in Phase 6.

First set an **agent input budget**. If the harness exposes context capacity,
the assigned artifacts plus required reference sections may consume at most
35% of it, using a tokenizer when available and a conservative four-bytes-per-
token estimate otherwise. If capacity is unknown, cap assigned artifact input
at 128 KiB. Always leave the rest for source inspection, tool output, reasoning,
and the deliverable. A partial/continuation handoff is preferable to crossing
the budget.

Select the drafting topology from `synthesis/index.md` under that budget:

- With no cards, spawn one Frame Writer in no-card root mode; it writes the
  complete no-findings/question draft and Gerrit output directly.
- With at most 12 cards whose aggregate assigned input fits the agent budget,
  spawn one Draft Writer.
- Above either bound: spawn one Finding Writer per card and one Frame Writer,
  then spawn Draft Assembly over those parts. Assemble hierarchically by
  severity/section so each node receives at most 12 inputs and stays within
  the agent budget. The root assembly must include `FRAME.md`. Record every
  node and its measured bytes/token estimate in `draft-assembly/manifest.md`.

Finding Writers never read unrelated cards. Assembly never reopens ledgers,
verdicts, or source traces. Use the briefs in `phase-briefs.md`.

The writer reads `reconciliation.md`, `synthesis/index.md`, only its assigned
cards or parts, `context.md`, `pin.md`, `gerrit/unresolved-threads.json`, and
the worktree for verbatim source lines. It writes `draft-review.md` and
`gerrit-comments.md` per `synthesis-and-output.md`, plus exact per-item
`draft-parts/`/`gerrit-parts/` fragments and measured
`output-coverage.tsv`. Every synthesis item has one draft fragment; every
finding has one Gerrit fragment; their bytes occur exactly once in the
corresponding root output. Keep the post-synthesis freshness gate explicitly
`pending-delivery`.

Collect only finding counts by severity, the verdict line, and whether every
non-freshness gate line is answered. Repair any `no` line through a targeted
writer task.

For a root draft larger than the agent budget, assembly also writes immutable
`draft-sections/<section-ID>.md` and `gerrit-sections/<section-ID>.md` fragments
plus `draft-sections/index.tsv`. Each index row records draft revision, numeric
order, section ID/type, separate draft and Gerrit paths/bytes/SHA-256 values,
card IDs, reconciliation row IDs, and whether the section is global framing.
`draft-review.md` and
`gerrit-comments.md` are exact ordered concatenations of those indexed
fragments. The section index is the large-draft challenge input.

## Phase 8 — Synthesis Challenge

**Self-review:** skip this phase (`topology.max_challenge_rounds: 0`).

Partition the draft and record into shards that fit the same agent input
budget. For a bounded draft requiring only one content/structural shard,
mechanically render the one-row plan/index at `challenge/round-<N>/index.md` (listing reconciliation row tokens `row:<ID>` under `expected coverage`) and spawn the independent challenger
directly; no planner agent is needed. The challenger still writes
an immutable shard artifact; then run `collect-challenge-round.py <review-dir> <round>` to mechanically update `challenge.md` and `challenge/round-<N>/index.md`, before deterministic validation checks it.
For larger inputs, spawn the Synthesis Challenge Planner and one Synthesis
Challenger per shard in capacity-derived waves.

When `draft-sections/index.tsv` exists, a content challenger reads only its
assigned draft/Gerrit sections, exact per-item fragments and coverage rows, the
bounded global frame, and its cards. A
structural challenger reads only its reconciliation-row shard, gate, and frame.
Exactly one `global:consistency` shard reads the frame, ordered section index,
section headings/digests, verdict summary, and Gerrit target index—not every
section body. No challenger receives the complete large draft merely because
it is convenient. Each result records the exact section SHA-256 values it
audited.

Challengers write immutable `challenge/round-<N>/CH*.md` results. Collect the
round by running
`scripts/collect-challenge-round.py <review-dir> <round>` directly — it
finalizes `challenge/round-<N>/index.md` and writes the `challenge.md`
pointer; spawn the Challenge Collector wrapper brief only when the helper
cannot execute. A missing shard is an incomplete round (nonzero exit), never
a pass.

If a shard is missing, repair it. Classify each issue as substantive or
clerical before acting. Clerical issues are repaired and recorded by the
challenge collector without a redraft or new round, using the authenticated
`clerical-resolutions.json` projection/structured-amendment receipt from the
challenge template. Substantive issues may
trigger a targeted Draft Writer, or the affected Finding Writers / Frame
Writer and reassembly, followed by a second complete challenge round.

Run at most two challenge rounds, or one when there are no promoted findings
or `topology.max_challenge_rounds` is 1. If round two still reports substantive
issues, record them as disclosed open questions in Verification Notes and
deliver. Do not open a third round or an extra disclosure-only challenge;
disclosure does not declare the disputes resolved.

## Phase 9 — Delivery

Refresh Gerrit detail and published comments via `scripts/refresh-delivery-gate.py <review-dir>`
(do not read bulk JSON into orchestrator context). In non-local mode, the
helper also fetches live `/comments`, updates `comments.json` and
`gerrit/unresolved-threads.json` (archiving prior versions in `output-history/`),
and verifies that `gerrit-comments.md` does not reply to newly resolved threads
or stale `latest_id`s.
The Delivery Gate Finalizer may update only the Freshness line in
`reconciliation.md`; it never changes findings or dispositions. Regenerate
the derived indexes after that mutation so final validation cannot accept a
pre-delivery reconciliation fingerprint.

- Historical mode: verify the pinned SHA still maps to the selected patchset
  in `ALL_REVISIONS`; record `historical pin verified` and current PS context.
  Do not chase or delta-review the current patchset.
- Current SHA unchanged: record `current` with the check timestamp (unless live
  comments resolved or updated a thread replied to in `gerrit-comments.md`,
  which reports `stale comments` and requires a thread-reply draft revision and
  fresh challenge).
- Newer non-historical patchset: spawn the Patchset-Delta Inspector against
  the exact old/new SHAs. A trivial result must revalidate every cited line and
  conclusion and record exact PS/SHA pairs in `patchset-delta.md`; then run a
  metadata-only revision through the current bounded drafting topology (Draft
  Writer, or Frame Writer plus root reassembly, also reconciling any updated
  `gerrit/unresolved-threads.json`) and a fresh Phase 8 challenge.
  A repeated refresh may record `trivial delta verified` only if Gerrit still
  equals the inspected new PS/SHA and `gerrit-comments.md` matches live
  unresolved threads.
- Material delta: stop without delivering. Release the superseded pin's lease,
  then run `fetch-cl.sh` with a new sibling review directory for the new
  patchset, copy only user-authored directives, reference
  the immutable old review and delta as prior-feedback input, initialize a new
  manifest, and restart at Phase 1. Never mutate the old pin or reuse its
  ledgers or verdicts for a new SHA.

Repeat freshness after every revision or restart. State the exact reviewed base
PS/SHA and any separately inspected trivial-delta PS/SHA in the draft.

Run `scripts/validate-review-dir.py <review-dir> --phase final
--require-active-lease`. Only after it
passes, the latest draft has a passing challenge, and `delivery-gate.md` is
affirmative may the orchestrator read `draft-review.md`, `gerrit-comments.md`,
`delivery-gate.md`, `pin.md`, `context.md`, and `synthesis/*.md` (for
`Verbatim changed line` verification) for delivery. Limit the final check to
formatting and verdict/finding consistency; route content changes back through
Phase 8. When presenting the final review to the user in chat or as a
user-facing artifact outside `<review-dir>`:
- Never guess, paraphrase, or reconstruct from memory any bug ID, file-change
  claim, symbol name, line number, or quoted source line. Take the bug ID
  verbatim from `pin.md`/`context.md`, never claim the CL modifies a file absent
  from `pin.md`, and quote source lines in Gerrit inline comments verbatim from
  `gerrit-comments.md` / `synthesis/*.md`.
- Never rewrite repo-relative `path:line` references into `file://` URLs
  pointing to the host workspace checkout (which is not checked out at the
  reviewed patchset) or the local worktree path; use repo-relative `path:line`
  references only.
- Strip internal gate-accounting fields (`- Draft revision:`, `- **Synthesis
  item:**`, `- **Fix status:**`, `- **Suggested edit:** omitted — ...`,
  `- **Rows:**`, severity anchor/delta parentheticals), internal pipeline IDs
  (`GAI`, `GSS`, `V001`, `RC001`, `RF001`, `F001`, `ORC-1`), and the raw
  `plan.md` roster table; omit empty sections (`Prior Review Follow-Up: none`,
  `Positives: none`, `Questions: none`); avoid repeating the same findings
  across multiple sections; and keep Gerrit inline comments concise (1–3
  sentences).
- In the user-facing Gerrit-ready comments section, omit pre-existing issues
  entirely (neither inline comments nor mentions in the main comment; keep
  pre-existing follow-ups in the review summary only) and wrap the main comment
  and each inline comment in its own separate fenced `markdown` code block under
  its `path:line` heading (using a 4-backtick outer fence whenever the comment
  includes a triple-backtick `suggestion` block) so the reviewer can copy/paste
  each comment directly at its line in Gerrit.

After final artifacts are read, run `scripts/worktree-lease.py release
<review-dir> "review complete"` for every pin owned by the review. This is the
last mandatory gate before sending the final response: every release must
succeed. The command atomically removes this holder's active
`cl-<CL>-ps<PS>/<holder>.log` path; the `.released-*` file is inactive audit
history. Peer holders of the same pin keep their own leases, and the worktree
survives until the last of them releases. If any release fails, do not
claim the review is complete—report the cleanup failure and active path. Leave
clean cached worktrees in place; later invocations remove released or expired
entries. Preserve review directories and manifests as the audit trail.
