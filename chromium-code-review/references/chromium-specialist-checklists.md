# Chromium Specialist Checklists

Load only the sections activated by deterministic inventory triggers or the
soft-likelihood routing contract. Treat
these as discovery supplements: record every anomaly as a ledger candidate and
leave severity/disposition to verification. Close a row clean only with a
`path:line` citation to the relevant guard, owner, bound, metadata, or test.

## Contents

- Shared Execution Contract
- Threading And Synchronization (TSY)
- Ownership And Blink Lifecycle (OBL)
- Mojo IPC Authorization And Sandbox (MIS)
- Performance And Resource Scaling (PRS)
- Platform And Language Semantics (PLS)
- Build API And Generated Assets (BAG)
- Privacy And Telemetry (PAT)
- Accessibility And Internationalization (AXI)
- Network Semantics (NET)
- Fuzzing And Test Strategy (FTS)
- In-Tree Experimental Code Review (ICRR / ICR)

## Shared Execution Contract

For each activated section, produce the named artifact with:

1. exact trigger hits (`path:line` and symbol);
2. the required model or matrix;
3. one prefixed candidate row per unresolved invariant or omission;
4. `PASS` rows only when evidence cites code or a test by `path:line`.

Do not infer safety from comments, DCHECKs in release-only paths, type names, or
the CL description. Trace the concrete producer, consumer, owner, boundary, and
teardown/version state.

A `specialist:full` scope executes the whole assigned section. A
`specialist:probe` scope executes at most three cited risk units: the deepest
or highest-fanout applicable path, one teardown/error/boundary path, and one
test-defense path. Escalate by returning `partial` with the unreviewed full
scope when the probe confirms a section trigger, creates a candidate,
discovers a new relevant graph obligation, or leaves high residual risk; the next
attempt continues the same work ID and ledger. A clean probe must still cite
the guards, owners, bounds, compatibility mechanisms, or tests that reduced
the likelihood. "Looks risky" without those signals is neither escalation nor
closure.

Every probe writes `## Specialist probe outcome` with columns `lens | graph
scope | result | evidence | remaining scope`. `result` is `clean` or
`escalate`; an escalated row retains `specialist:full; graph:...` as remaining
scope. The validator rejects a clean result with a candidate or open graph
obligation and rejects escalation without a later complete same-work-ID
continuation whose attempt-specific brief retains the full graph scope and
directly depends on the escalated attempt.

When generalists estimate this section's likelihood, ask whether a full sweep
is likely to discover additional relevant edges. Amplify for interactions
among soft patterns, unresolved graph depth/fanout, boundary crossings, and
missing defenses or adversarial tests. One isolated, fully traced local
pattern can be `low`; it is not automatically `medium`. Several interacting
patterns or an unguarded deep chain can be `high`. Use `low` only with
affirmative cited counterevidence.

## Threading And Synchronization (TSY)

Within a routed scope, inspect locks, condition variables, waitable events, atomics,
`SequenceChecker`, `ThreadChecker`, cross-sequence callbacks, `ThreadPool`, task
traits, or mutable state reached from multiple sequences.

In the thread ledger, produce `state | readers | writers | synchronization |
required order`, a lock-order graph, wait/post/cancel/destroy timelines, and
`TSY-*` rows with citations to synchronization edges and interleaving tests.

- Enumerate all shared mutable fields and require one consistent protection
  strategy. Name the happens-before edge covering both publication and payload.
- Justify every atomic load/store/exchange/RMW memory order. Flag relaxed
  publication, compound invariants split across atomics, stale compare/exchange
  expected values, and ABA for reusable addresses, slots, or generations.
- Add lock-acquisition edges from success and error paths. Flag cycles,
  callbacks or blocking calls under locks, and unlocked use of invalidatable
  state.
- Require condition-variable waits to re-check a predicate in a loop. Trace
  predicate mutation/signaling under the right lock; probe signal-before-wait,
  spurious wakeup, cancellation, and shutdown for lost wakeups.
- Verify `SEQUENCE_CHECKER` construction or `DETACH_FROM_SEQUENCE` establishes
  the intended first-use sequence. Trace handoff, move, reset, and destruction;
  checked methods do not make a cross-sequence destructor safe.
- Check `ThreadPool` `MayBlock`/`WithBaseSyncPrimitives`, priority, and shutdown
  behavior. Prevent abandoned required cleanup, shutdown stalls, priority
  inversion, and blocking on latency-sensitive sequences.
- Require deterministic interleaving tests using barriers/events/task
  environments or mock time. Sleep-based timing and one schedule prove nothing.

## Ownership And Blink Lifecycle (OBL)

Within a routed scope, inspect owning/non-owning pointers, `raw_ptr`, reference cycles, external
handles, `GarbageCollected`, `Member`, `WeakMember`, `Persistent`, `Trace`, DOM
or event mutation, script-capable bindings, navigation, BFCache, prerender,
freeze/resume, detach, execution-context destruction, or V8 heap/GC handles
(`HandleScope`, `DirectHandle`, `Tagged<T>`, write barriers, and V8 Sandbox
pointer tables).

In the thread ledger, produce a strong/weak/raw/Oilpan/V8-handle ownership graph,
an applicable lifecycle-state table, reentrancy/GC-safepoint timelines, and `OBL-*`
rows citing the ownership/trace edge and teardown/safepoint guard.

- Give each allocation or handle one release authority. Trace early return,
  replacement, move, reset, disconnect, partial initialization, and teardown.
- Treat `raw_ptr`, raw references, spans, and views as lifetime claims. Name the
  owner and prove it outlives every synchronous and asynchronous use.
- Draw cycles through ref-counted delegates, observers, repeating callbacks,
  receivers, and remotes. Require a cycle break on errors and shutdown too.
- For Oilpan, verify all strong edges participate in `Trace`; choose `Member`,
  `WeakMember`, or `Persistent` from intended reachability. Check mixin/base
  tracing, cross-heap edges, and pre-finalizers that touch GC objects.
- For V8 Heap & GC (`v8/` and Blink-V8 bindings):
  - Never hold raw `Tagged<T>` / `HeapObject` pointers or unrooted object slots
    across a GC safepoint or allocating helper; wrap in `Handle` / `DirectHandle`
    before any call that can allocate or trigger collection.
  - Verify `HandleScope` boundaries: prevent handle accumulation inside loops
    (add an inner `HandleScope`) and require `CloseAndEscape` when returning a
    handle across a local scope.
  - Validate write barriers (`WriteBarrier`, `CONDITIONAL_WRITE_BARRIER`) on
    heap-to-heap stores; treat `SKIP_WRITE_BARRIER` or `DisallowGarbageCollection`
    as claims that must be proven against every reachable callee.
  - For V8 Sandbox (`ExternalPointerTag`, `TrustedPointerTable`,
    `CppHeapPointerTable`), verify type-specific pointer tags and enforce strict
    in-sandbox bounds/offset sanitization before dereferencing external memory.
- Do not rely on finalization for timely OS, GPU, Mojo, or network cleanup.
- Trace active, frozen, BFCache/prerendered, detached, context-destroyed,
  navigation-replaced, and destructing states as applicable. Verify suspend is
  distinct from terminal cleanup and restore/rebind cannot duplicate work.
- Bind document-scoped work to a fresh document/navigation identity so old
  callbacks cannot mutate a replacement document or restored entry.
- For `WebContentsObserver` and `NavigationThrottle` hooks (`DidStartNavigation`,
  `ReadyToCommitNavigation`, `DidFinishNavigation`, `RenderFrameDeleted`):
  verify MPArch frame-tree scope—require `IsInPrimaryMainFrame()` (or
  `GetLifecycleState() == kActive`) before mutating `WebContents`/tab-level
  state so subframe, fenced-frame, prerender, or BFCache navigations cannot
  corrupt primary page state, and require `HasCommitted()` in
  `DidFinishNavigation` before reading committed navigation state.
- For `BrowserContextKeyedServiceFactory` / `ProfileKeyedServiceFactory`
  implementations: verify that every other `KeyedService` accessed by the
  service (especially during `Shutdown()` or destructor execution) has a
  matching `DependsOn(OtherFactory::GetInstance())` call in the factory
  constructor so teardown order is guaranteed.
- Treat event dispatch, custom-element reactions, promise resolution, binding
  conversion/callbacks, DOM mutation, focus changes, and observer notification
  as script-reentrant. Revalidate pointers, indices, lifecycle, and invariants.
- Require tests for detach/destroy during callback, navigation replacement,
  freeze/restore, recursion, and collection during reachability transitions.

## Mojo IPC Authorization And Sandbox (MIS)

Within a routed scope, inspect `.mojom`, generated bindings, remotes/receivers, `ReceiverSet`,
associated interfaces, binder registration, messages crossing a process,
process/frame/document identity, handle transfer, broker calls, sandbox policy,
allowlists, handle inheritance, syscalls, or entitlements.

In the thread ledger, produce before/after wire contracts, an old/new peer matrix,
`sender/principal | validation | authorization | sink/capability | lifetime`,
binder-to-implementation flow, sandbox capability delta, and `MIS-*` rows.

- Preserve ordinals and existing field order. Append compatible members
  deliberately and use `MinVersion`/version queries when old peers can appear.
- Check old-to-new, new-to-old, and reconnect/update cases. Verify nullability,
  absent defaults, unknown/extensible enums, unions, and generated defaults.
- Validate sizes, values, URLs/origins, tokens, and handles before allocation,
  indexing, arithmetic, authority lookup, or resource acquisition.
- Authenticate and authorize at the privileged receiver. Treat object existence
  separately from permission to operate on it.
- Ensure `ReceiverSet` context is authentic and fresh across navigation,
  process swap, profile/storage partition, permission changes, and object reuse.
- For browser-process storage, origin, or capability binders (`content/browser/`
  frame and worker binders), verify all three orthogonal isolation and lifetime
  checks separately:
  1. **Profile & `StoragePartitionConfig` isolation:** check both
     `BrowserContext::IsOffTheRecord()` and `StoragePartitionConfig::in_memory()`
     / non-default `StoragePartition`s (such as non-persistent `<webview>`
     guests inside a regular `BrowserContext`) so in-memory or isolated guest
     partitions never share a regular profile's persistent on-disk store.
  2. **`StorageKey` nonce & partitioning:** check
     `storage_key.ForbidsUnpartitionedStorageAccess()` (`storage_key.nonce()`)
     and third-party `StorageKey` partitioning (`storage_key.top_level_site()`);
     never extract `storage_key.origin()` alone while dropping `nonce()`, which
     lets `<iframe credentialless>` and fenced frames read or write persistent
     unpartitioned storage.
  3. **Process authorization & host-scoped lifetime:** check
     `ChildProcessSecurityPolicy::CanAccessDataForOrigin(process_id, origin)`
     at bind/request time (even when `origin` comes from browser-side
     `GetStorageKey()`, because `CanAccessDataForOrigin` blocks restricted
     processes such as PDF renderer processes), null-check
     `ServiceWorkerHost::GetProcessHost()` during worker shutdown races, and
     scope per-frame receivers with `content::DocumentService` (and worker
     bindings with host-owned `ReceiverSet`s) rather than `MakeSelfOwnedReceiver`.
- Trace binder exposure through every factory. Do not expose an interface to a
  broader process/origin/frame state or feature configuration than intended.
- Verify associated-interface ordering only within its guarantee; handle
  disconnect/rebind and traffic on unrelated pipes/task runners.
- Minimize transferred handle type/rights; verify duplication, inheritance,
  transfer, peer closure, revocation, and release ownership.
- Bound message/array size, queued calls, outstanding replies, receiver count,
  and per-client work; disconnection alone is not resource control.
- Treat every broker operation, sandbox allowlist, syscall, entitlement,
  namespace, device, file, registry, or IPC exception as capability expansion.
  Require the narrowest platform scope and a cited caller.
- Test malformed/old-version messages, unauthorized or stale principals,
  cross-profile/document reuse, disconnect races, queue pressure, revocation,
  and bad-message isolation.

## Performance And Resource Scaling (PRS)

Within a routed scope, inspect hot/startup code, per-frame/tab/process state, unbounded loops or
inputs, caches/queues, allocations/copies, task hops, timers/wakeups, GPU
resources, Skia/Graphite/Ganesh graphics pipelines, image codecs, `.sksl` shaders,
benchmarks, or claimed performance/memory effects.

In the thread ledger, produce `operation | cost/item | bound | fanout |
worst cost`, `resource | owner | cap | eviction/release | pressure behavior`,
before/after evidence, and `PRS-*` rows citing bounds and measurements.

- Derive time/space complexity, including hidden scans, repeated sorting,
  nested callbacks, string building, and retries on adversarial input.
- Multiply by tabs, frames, documents, origins, processes, profiles, observers,
  devices, retries, and queued events as applicable.
- Require limits and eviction for queues, maps, caches, histories, pending
  requests, and buffers. Check churn, duplicates, memory pressure, and teardown.
- Count allocations, copies, serialization passes, conversions, and temporaries;
  verify the actual overload and backing-store ownership permit moves.
- Trace thread/process hops, blocking, priority inversion, and work that wakes an
  idle process/device. Quantify polling/timer wakeups in background/no-work.
- Account for startup and binary size: static initialization, eager services,
  templates, generated tables, and per-locale/config resources.
- For GPU, Skia (`skia/`, `cc/`, `gpu/`, `viz/`), and Shader (`.sksl`, WGSL/GLSL) work:
  - **Graphite & Ganesh GPU Pipelines:** Calculate resource bytes, copies,
    synchronization, and readback; verify command buffer recording, backend
    texture binding lifetime, pipeline layout caching, draw-pass ordering
    invariants, and device loss/reset cleanup.
  - **Image Codecs & Safe Stride Math:** Enforce overflow-checked arithmetic
    (`SkSafeMath`, `base::CheckedNumeric`) on image dimensions, stride /
    row-bytes (`width * bytesPerPixel`), and buffer allocation sizes during
    stream parsing and decompression.
  - **Geometry & Coordinate Sanitization:** Verify robust geometric clipping and
    explicit `SkScalarIsFinite` / `isFinite()` sanitization on bounds, paths,
    and transform matrices before rasterization or GPU buffer upload.
  - **Color Spaces & Alpha Blending:** Check `sRGB` vs wide-gamut (`Display-P3`,
    Rec.2020) transfer function application, and enforce premultiplied
    (`kPremul_SkAlphaType`) vs unpremultiplied (`kUnpremul_SkAlphaType`) alpha
    invariants across blitters, shaders, and paint pipelines.
  - **SkSL / Shader Correctness:** Check precision qualification (`half` vs
    `float` range/underflow), vector swizzle validity, uninitialized varyings,
    and branch convergence across GPU targets (no derivative ops in non-uniform
    branches).
- Require representative benchmarks/profiles with units, variance, stable
  comparison, and a metric/trace isolating the changed work.

## Platform And Language Semantics (PLS)

Within a routed scope, inspect build/platform guards, OS APIs, paths/handles, packed or serialized
data, CPU-specific/MacroAssembler code, V8 compiler/Torque (`.tq`) pipelines,
architecture-sized types, or Java/Kotlin, Objective-C, Rust,
JavaScript/TypeScript, Python, Shell (`.sh`), GN, Mojo, or proto sources.

In the thread ledger, produce applicable OS/arch/bitness/endianness/
build configurations, compiled implementation/tests per non-equivalent row,
language boundary hazards/tools, and `PLS-*` rows with build/test citations.

- Expand nested `BUILDFLAG`, preprocessor, GN, runtime-feature, and architecture
  conditions; find missing implementations, dependencies, tests, and branches.
- Check 32-bit truncation/layout, pointer/integer conversions, native-sized wire
  fields, alignment/packing, unaligned access, and endianness.
- For V8 Compiler, Codegen, & Torque (`.tq`):
  - **Turbofan & Maglev:** Verify graph reduction, node replacement, type/range
    mutation, and deoptimization `FrameState` invariants across optimization
    passes.
  - **MacroAssembler & Arch Backends (`x64`, `arm64`, `ia32`, `riscv`, `ppc64`, `s390x`, `loong64`):**
    Require non-aliasing register assertions (`DCHECK(!scratch.is(dst))`,
    `UseScratchRegisterScope`), verify helper macros do not clobber live
    condition flags or scratch registers, and guard `checked_cast` / immediate
    offset encoding against truncation.
  - **Torque (`.tq`) & Builtins:** Verify Torque type-hierarchy invariants,
    `cast<>` vs `UnsafeCast<>` preconditions, and builtin call descriptor
    transitioning/GC expectations.
- Verify path separators/roots/case/Unicode/reserved names/permissions/atomic
  replace, plus POSIX fd and Windows handle validity/inheritance/close behavior.
- Check OS API availability/behavior across supported SDK/deployment targets,
  libc/toolchain variants, and architectures. Scrutinize platform skips.
- Java/Kotlin/Android: check component lifecycle, configuration changes, UI vs
  binder threads, JNI local/global/weak refs, exceptions/nullability, API levels,
  and R8/Proguard behavior.
- Objective-C/C++: check ARC strong/weak/autorelease ownership, block captures,
  delegates, bridging, NSError/exception boundaries, main-thread UI calls, and
  ObjC++ destruction order.
- Rust/C++ FFI: prove `unsafe`, aliasing/pinning, ownership, encoding/length,
  repr/layout, panic/unwind, `Send`/`Sync`, callback lifetime, and error mapping.
- WebUI JS/TS: check promise cancellation/rejection, listener cleanup, stale
  results, message trust, HTML/Trusted Types sinks, DOM nullability, and bundles.
- Python & Shell (`.py`, `.sh`): check Python 3 hermetic imports, subprocess
  quoting, paths/encoding, deterministic order, and timeout/error cleanup. In
  `.sh` scripts, enforce macOS BSD vs GNU Linux portability (avoid GNU-only
  `sed -i` without backup suffix, `grep -P`, `readlink -f`, `stat -c`, or
  bashisms under `#!/bin/sh`).
- GN/Mojo/proto: check target/toolchain context and generated-language defaults,
  unknown values, numbering/versioning, and regeneration inputs.
- Verify each cross-language contract in producer and consumer; bindings can
  erase nullability, ownership, signedness, errors, threads, and lifetimes.

## Build API And Generated Assets (BAG)

Within a routed scope, inspect added/moved/deleted files, public headers, targets, component
boundaries, `BUILD.gn`, `.gni`, `DEPS`, `OWNERS`, export macros, `.grd`, `.grdp`,
`.xtb`, `.mojom`, `.proto`, WebUI bundles, or generated files.

In the thread ledger, produce `file/symbol | owner target | sources/data/public |
deps | visibility`, exported API/ABI delta, source-to-generated-output chain,
and `BAG-*` rows citing metadata and source-of-truth inputs.

- Account for files in `sources`, `public`, `data`, generated inputs, packaging,
  and tests, including platform-conditional parity.
- Check direct `deps`/`public_deps`, configs, data deps, toolchain context,
  `DEPS`, `specific_include_rules`, visibility, and `testonly`. Do not treat a
  single `gn check` configuration as universal proof.
- Verify GN `declare_args()` namespace conventions (e.g., `v8_...`, `skia_...`,
  or component-prefixed flag names) and ensure architecture/platform-specific
  build flags document their target configurations.
- Check `OWNERS`, per-file rules, component ownership, and new-directory
  coverage; moves can change review/dependency policy.
- Verify component export macros, template instantiation, vtable/key function,
  symbol visibility, and static/component variants.
- Require public headers to be self-contained and expose clear ownership,
  lifetime, and threading contracts. Trace downstream signature/default/
  semantic migrations; consider virtual/layout/packing/enum ABI effects.
- Do not edit derived outputs. Identify source generator/input, regenerate
  deterministically, and reject unrelated churn.
- For GRIT, check IDs, conditions, scale factors, locale resources,
  placeholders, `.xtb` mapping, packaging, and generated consumers.
- For mojom/proto/WebUI bundles, verify inputs, versions, generated target deps,
  resource maps, bundling assumptions, and tests against regenerated outputs.

## Privacy And Telemetry (PAT)

Within a routed scope, inspect identity, permissions, secrets/credentials/tokens, user/profile data,
paths, incognito/storage partitions, consent/retention/deletion, crypto/random,
logging, histogram macros/XML, UKM, source IDs, metric emission changes, or
enterprise policy surfaces (`components/policy`, `policy_templates.json`,
policy-gated behavior).

In the thread ledger, produce `datum | principal/purpose | storage/transit |
readers | retention/deletion | profile/partition`, an async authorization
timeline, `metric | site | population/frequency | value/unit | metadata`, and
`PAT-*` rows citing enforcement and emission sites.

- Authenticate/authorize at the enforcement boundary and revalidate after async
  gaps, redirects, navigation, profile changes, or object replacement.
- Defend paths against traversal, alternate/encoded separators, symlink/reparse
  races, Unicode/case aliases, and unsafe archive extraction.
- Keep secrets, credentials, tokens, private URLs, user text, and stable IDs out
  of logs, crash keys, traces, errors, lower-trust IPC, and debug persistence.
- Bound attacker-controlled allocation, parsing, decompression, recursion,
  concurrency, retries, and queueing before incurring the cost.
- Use reviewed crypto/secure randomness; verify nonce uniqueness, key lifetime,
  authentication-before-use, downgrade behavior, and errors.
- Isolate regular/incognito/guest/managed/system profiles and storage partitions.
  Require purpose, minimization, consent/policy, retention, deletion, and cleanup
  across backup/sync/cache copies.
- For enterprise policies: verify schema and `policy_templates.json`
  documentation match the implementation, dynamic-refresh behavior is
  deliberate, precedence against user settings is defined, and a
  policy-disabled path is tested.
- Match histogram type, unit, range, buckets, name, summary, expiry, and XML.
  Preserve enum numbers, never reuse retired values, and cover emitted maxima.
- Count UMA emissions per logical event across retries, duplicate observers,
  restore, success, and error paths.
- For `KeyedService` `ProfileSelections` (`BuildRedirectedInIncognito`,
  `BuildForRegularProfile`, `BuildSeparateInstanceInIncognito`) and
  `GetOffTheRecordProfile`: verify that regular-profile state, history, caches,
  or identifiers never leak into Incognito/OTR or Guest/System profiles.
- For UKM, verify source/document identity freshness, consent/policy/incognito
  gates, profile isolation, cardinality, identifiability, and absence of PII.
- Test non-emission when gated plus duplicate-callback, incognito, stale
  principal, oversized input, deletion, and teardown paths.

## Accessibility And Internationalization (AXI)

Within a routed scope, inspect UI controls, focus/input, DOM/AX trees, roles/names/states/actions,
announcements, color/animation, user-visible strings, GRIT, locale/time zone,
plurals, formatting, text direction, or layout mirroring.

In the thread ledger, produce `control/state | role/name/state/action |
focus/keyboard | AX event`, `message | resource | placeholders/plural | locale |
direction`, representative mode/locale evidence, and `AXI-*` rows.

- Verify roles, accessible names/descriptions, state/value, actions, and AX tree
  relationships across dynamic insert/remove/reparent/visibility/errors.
- Preserve logical focus through open/close/navigation/rerender/deletion; provide
  keyboard completeness, visible focus, sensible tab order, and no trap.
- Emit correct tree/state/live-region events without stale or duplicate
  announcements. Test screen-reader-visible semantics and dynamic updates.
- Preserve contrast/meaning in high contrast and forced colors; do not use color
  alone. Respect zoom/text scaling and reduced motion.
- Localize user-visible strings without concatenated fragments. Preserve
  translator-reorderable typed placeholders and locale plural/select rules.
- New or changed translatable strings need translator context: a meaningful
  `desc`, and the screenshot metadata Chromium's translation pipeline expects
  for new UI strings. A missing screenshot/desc is a polish candidate, not a
  silent pass.
- Format date/time/duration/number/percent/currency/list/collation with intended
  locale/time zone; never use localized text as protocol/storage format.
- Check RTL mirroring, start/end semantics, bidi isolation for mixed or user
  text, directional icons, and cursor/navigation behavior.
- Test long/plural/RTL/non-Latin text, graphemes/surrogates/normalization, locale
  changes, multiline/truncation, keyboard-only use, and focus restoration.

## Network Semantics (NET)

Within a routed scope, inspect URLs, requests/responses, redirects, auth/proxy, cookies/credentials,
caching/retries, fetch/navigation policy, headers, DNS, TLS/certificates,
NetworkIsolationKey/partition keys, or profile-bound network contexts.

In the thread ledger, produce `stage | URL/origin | credentials | partition key |
policy | body`, redirect/auth/retry state machine, cache-key table, network-
context ownership, and `NET-*` rows citing canonicalization/policy/isolation.

- Enforce redirect limits and re-run applicable scheme/origin/credential/
  referrer/policy checks at every security transition and final URL.
- Separate server/proxy auth, prevent credential forwarding, and avoid loops or
  inappropriate prompts.
- Retry only idempotent/permitted operations; prove body replayability and handle
  partial upload/response without duplicated effects.
- Set cookie/credentials mode deliberately; preserve SameSite, secure,
  partitioned, third-party-cookie, and storage-access policy.
- Carry correct NetworkIsolationKey/NetworkAnonymizationKey, top-frame site,
  nonce, and storage partition through redirects, caches, sockets, DNS, proxy.
- Include all response-varying security/content dimensions in cache keys; honor
  `Vary`, method, credentials, range/encoding, validation, and no-store/private.
- Apply CORS, CSP, CORP, COEP/COOP, mixed-content, Private Network Access, and
  download/navigation policy to internal, cached, and preloaded paths too.
- Verify TLS/cert hostname/error/pinning/CT/downgrade/client-cert behavior and
  profile-bound exception storage.
- For persisted prefs (`Register*Pref`), SQLite schema versions
  (`kCurrentVersionNumber`, `kCompatibleVersionNumber`), IndexedDB, and disk
  cache formats: verify Finch rollback/downgrade compatibility so that if a
  feature flag is turned off after new-format data is persisted, the default-off
  path gracefully tolerates or migrates the stored state without `CHECK`
  crashes or profile corruption.
- Use standard URL/header canonicalization. Reject CR/LF injection, conflicting
  lengths, forbidden headers, ambiguous IPs, and userinfo confusion.
- Test redirects, auth/proxy, non-replayable body, credential/partition isolation,
  `Vary`, blocked policy, malformed URL/header, cert errors, and profile teardown.

## Fuzzing And Test Strategy (FTS)

Within a routed scope, inspect parser/decoder/deserializer/decompressor/protocol/state-machine/
structured untrusted input; fuzz targets/corpora; disabled/flaky/expectation
changes; or behavior crossing web-standard, process, profile, or platform
boundaries where the faithful test level is genuinely ambiguous. Ordinary
unit-test adequacy remains in Tests As Specifications.

In the thread ledger, produce `surface | attacker/input | state | existing
fuzzer | decision`, target corpus/dictionary/reset/oracle, `invariant | lowest
faithful level | test | negative case | configuration`, and `FTS-*` rows.

- Find fuzzers that reach the production entrypoint. Require a target for rich
  hostile parser/state space or record a concrete reason not to add one.
- Use production options/limits. Seed minimum valid, boundary, variant/version,
  and regression inputs; add dictionaries for stable tokens/magic/field names.
- Reset globals/caches/tasks/clocks/singletons per fuzz iteration. Bound resource
  use without hiding production exhaustion; fail on sanitizer findings, CHECKs,
  hangs, leaks, or cheap semantic invariant violations.
- For stateful protocols, fuzz action sequences including invalid transitions,
  reconnect/reset, reorder/duplicate, and teardown; preserve reproducers as
  deterministic regression tests.
- Choose the lowest faithful test level: unit for isolated contracts, browser
  for wiring/navigation/profile/process boundaries, WebTest for Blink behavior,
  WPT for portable web standards, platform test for OS/device integration, and
  fuzzer for hostile structured/state space.
- When a CL introduces new browser-process Mojo implementations (`*Impl`) that
  accept untrusted renderer input or implement a stateful protocol alongside a
  web-exposed API, audit all three test layers as one cohesive test-architecture
  family:
  1. **Unit tests (`*_unittest.cc`)** driving the browser-side Mojo
     implementations directly over Mojo remotes to cover browser-side validation,
     `mojo::ReportBadMessage` paths (`mojo::test::BadMessageObserver`),
     untrustworthy-origin/OTR/partition rejections that Blink pre-validation
     makes unreachable from JS `EvalJs`, and state-machine/disconnect
     interleavings (and flag pure C++ stack-constructed unit tests placed inside
     `*_browsertest.cc` fixtures that never use the browser or test server).
  2. **Web Platform Tests (WPTs)** (`external/wpt/` or `wpt_internal/` behind a
     virtual suite) for portable W3C/WHATWG/WICG spec-observable behavior
     rather than asserting JS spec behavior only via `EvalJs` in C++
     `browsertest.cc`.
  3. **Browser tests (`*_browsertest.cc`)** focused on browser-only integration
     boundaries: disabled-feature binding rejection, OTR/Incognito and
     in-memory/nonce'd partitions, worker contexts, mid-flight frame detach or
     navigation, multi-chunk streaming backpressure, and cross-context handle
     transfer (`postMessage`/`structuredClone`).
- For web-exposed behavior changes, cite the governing spec section and
  require WPT coverage (or a concrete reason none is possible — then a
  WebTest). Check that a `RuntimeEnabledFeatures` status matches the change's
  shipping intent, and record a candidate when web-visible behavior ships
  without a feature gate or spec/WPT anchor.
- Require the test to fail against parent behavior for the intended reason.
  Mutation-probe changed conditions/state/callbacks/gates and assert externally
  meaningful behavior across positive/negative/boundary/error/teardown paths.
  For V8 `test/mjsunit/` and compiler regression tests, verify optimization/tier
  flags (`%PrepareFunctionForOptimization`, `%OptimizeFunctionOnNextCall`) and
  ensure negative assertions or catch blocks do not mask dead execution branches.
- When `testing/variations/fieldtrial_testing_config.json` enables a feature
  whose C++ `BASE_FEATURE` default is `FEATURE_DISABLED_BY_DEFAULT`, require at
  least one test that explicitly exercises `InitAndDisableFeature(kFeature)` (so
  the production default-off path is not left untested on CQ), and verify
  `base::FeatureParam` combinations across enabled/disabled dependent flags.
- Keep tests hermetic and production-faithful. Do not mock away ordering,
  serialization, lifecycle, authorization, persistence, or process boundaries.
- Inspect disabled/flaky/retry/expectation/skip changes (including
  `TestExpectations` and V8 `.status` files such as `mjsunit.status` /
  `cctest.status`). Verify skips are placed in the designated architecture,
  variant, or platform section with a tracking bug ID, require narrow reasons,
  and ensure the test runs in relevant CQ/CI shards with the feature activated.

## In-Tree Experimental Code Review (ICRR / ICR)

When `profile.json` records `internal_code_review.available: true` (a
`src-internal` Chromium checkout containing
`internal/agents/skills/experimental-code-review`), Phase 4 runs a two-stage
subagent pipeline alongside the initial generalist and hard-triggered specialist
threads:

- **Stage 1 (`ICRR` — In-Tree Code Review Runner, deliverable `<review-dir>/internal-review-raw.md`):**
  1. Read `<review-dir>/internal-review-capabilities.md` (generated by
     `scripts/resolve-internal-review-capabilities.py`), which resolves the
     main checkout path, `internal/agents/skills/experimental-code-review/SKILL.md`,
     its 7 category checklists (`ai_agents.md`, `architecture_and_design.md`,
     `correctness_and_functionality.md`, `performance_and_stability.md`,
     `safety_and_security.md`, `style_and_readability.md`,
     `testing_metrics_and_compliance.md`), all
     content-matched and directory-matched `DIR_METADATA` / `COMMON_METADATA`
     `agentic_review` rules and domain skills in full, and compact summary
     indexes of path-matched general rules under
     `agents/knowledge_base/rules/general/` plus any locally configured extra
     rule bundles from `.agents/chromium-code-review.json`.
  2. Read `<review-dir>/packets/ICR-code.md` first, then inspect any additional
     files in the pinned `<worktree>` using explicit two-dot
     `git -C <worktree> diff <parent-sha> <sha>` (never `origin/main...HEAD`).
  3. If `pndMcp` (`history_rag_query_topics` / `history_rag_get_topic_data`) is
     available in the subagent toolset, execute Phase 2.5 historical RAG lookup
     for the modified subsystem; otherwise continue without blocking.
  4. Execute Phases 3, 4, and 5 of `experimental-code-review/SKILL.md` against
     the pinned diff and write the complete native report (`## Evaluated
     Capability Groups And Rules` plus `## Findings` with `[P0]`, `[P1]`,
     `[P2]`, and `[Suggestion]` items, `File: path:line`, `Rule: rule-id` when
     triggered by an in-tree rule, rationale, and concrete fix) to
     `<review-dir>/internal-review-raw.md`.

- **Stage 2 (`ICR` — In-Tree Code Review Wrapper, roster entry `"In-Tree Code Review"`, `depends_on: ICRR:1`, deliverable `<review-dir>/ledger/ICR.md`):**
  1. Read `<review-dir>/internal-review-raw.md`,
     `<review-dir>/internal-review-capabilities.md`,
     `<review-dir>/packets/ICR-code.md`, and `<review-dir>/indexes/inventory.tsv`.
  2. Write `## Compliance matrix` in `<review-dir>/ledger/ICR.md` with one row
     per evaluated `experimental-code-review` category (`ai_agents`,
     `architecture_and_design`, `correctness_and_functionality`,
     `performance_and_stability`, `safety_and_security`, `style_and_readability`,
     `testing_metrics_and_compliance`) and each
     high-signal triggered rule/skill from `internal-review-capabilities.md`,
     each answered with concrete repo-relative `path:line` evidence from the
     pinned worktree.
  3. Convert every finding in `<review-dir>/internal-review-raw.md` (including
     `[P0]`, `[P1]`, `[P2]`, and `[Suggestion]` items — discovery enumerates
     without filtering) into a canonical `## Candidate rows` entry (`ICR-1`,
     `ICR-2`, ...) and a matching `## Candidate descriptors` row in
     `<review-dir>/ledger/ICR.md`.
  4. Verify every cited file path, line number, and symbol against the pinned
     `<worktree>` and `packets/ICR-code.md`. Map `surface` to the matching
     surface ID in `indexes/inventory.tsv` when applicable, preserve any
     in-tree `Rule: <rule-id>` citation in `claim`/`evidence`, and include
     `style-convention` / `style-authority` in `Candidate descriptors` when
     backed by an authoritative in-tree rule. When an `ICR-*` candidate proposes
     changing a parameter/callback passing convention (e.g. changing a
     conditionally consumed `OnceCallback&` to `&&`, changing a `BindOnce` /
     `PostTask` value-sink parameter to `const T&`, adding `std::move` on a
     local variable, or changing a test-only helper from `const std::string&` to
     `std::string_view`), reordering method declarations/definitions, altering
     an interface contract, or touching lines/classes outside the CL's diff
     hunks, also include `local-proof` / `base-contract` / `caller-reachability`
     obligations and note in `evidence` whether the target is a `BindOnce`
     value sink, whether the variable is read again later in the caller, whether
     the copy is on a non-hot / test-only path, whether `.h` and `.cc` already
     match each other's grouping, or whether it conflicts with a prior-patchset
     fix in `ledger/PR.md`, an adjacent header comment, or prevalent local
     convention in the changed/sibling directories (such as standard Chromium
     `// static` comments above out-of-line static member definitions). Leave
     the candidate `severity` column blank for Phase 6 synthesis.
