# A10 ordinary-idle/debug bridge for saved-context ROP

Date: 2026-12-11  
Target: D101 / iPhone9,3, T8010, iOS 14.1 `18A8395`  
Scope: static audit and existing device evidence only; no device action was
performed for this report.

## Decision

The requested direct bridge on **CPU1** is not presently available: no CPU1
external-debug endpoint has been identified. The production-visible aliases
`0x202210000`, `0x202310000`, and `0x202410000` all select CPU0; the documented
CPU1 window at `0x202110000` faults, and `0x202140000` plus the cluster-wide
halt register have never passed a live CPU1-selectivity test.

There is a stronger role-inverted bridge:

1. keep the app's nonblocking actor on CPU1;
2. arm CPU0's proved `halt-after-reset` request;
3. let CPU0 perform an ordinary power-gated idle after `Idle_save_context`;
4. catch CPU0 at reset before the first reset-vector instruction;
5. while the hardware hold remains asserted, validate and patch CPU0's saved
   LR/SP through a coherent Normal-memory path;
6. release CPU0 with the proved restart request;
7. the immutable reset vector relocks KTRR, selects the still-retained
   `resume_idle_cpu` handler, and `Idle_load_context` consumes the patched LR/SP.

This changes no reset handler and does not touch `lockdown_done`. It gives the
missing atomic interval for the finite, self-restoring saved-context chain. It
does **not** by itself solve the later protected-register endpoint needed to
enter m1n1.

## Evidence notation

- **Observed/static**: exact `18A8395` instructions or source implementing the
  already-audited binary behavior.
- **Observed/live**: device result recorded in the existing measurement ledger
  or retained flight log.
- **Inferred**: follows from the observed ordering but has not been exercised as
  this exact CPU0-context corruption experiment.
- **Unknown**: requires a bounded discriminator.

## 1. Proven live primitives

### CPU0 debug and halt wrapper

| Primitive | Exact interface | State |
| --- | --- | --- |
| CPU0 external debug | `ED0 = 0x202210000` | **Observed/live** |
| CPU0 halt wrapper | `H0 = 0x202240000`, aligned 64-bit accesses | **Observed/live** |
| halt a live/parked CPU0 | write `H0 = 1 << 31`; read bit 28 for acknowledge | **Observed/live** |
| restart/release | write `H0 = 1 << 30` | **Observed/live**; CPU0 resumed and iOS survived |
| halt after reset | write `H0 = 1 << 29`; read bit 28 for acknowledge | **Observed/live** |
| powered/halted state | `ED0 + 0x314` (`EDPRSR` view), halted is bit 4 | **Observed/live** |
| debug state | `ED0 + 0x088` (`EDSCR` view) | **Observed/live** |
| debug unlock/status | write `ED0 + 0xfb0 = 0xc5acce55`; read `+0xfb4` | **Observed/live** |
| current-core marker | user `MSR DBGDTRTX_EL0`; read CPU0 at `ED0 + 0x08c` | **Observed/live** |
| inbound instruction | `ED0 + 0x084` (`EDITR`) | **Closed on this A10**: error or bus fault |
| inbound data high word | `ED0 + 0x080` | **Closed/dangerous** on the held core |

The consolidated live measurements are
`a10-ktrr-locked-20261126.md:2785-2814,3007-3034,3167-3179`. The exact wrapper is
`tools/ios-kpp-probe/a10-krw.m:1039-1149`: it maps `ED0`/`H0`, writes bit 29,
polls `EDPRSR` bit 4, and writes bit 30 on success or zero on timeout. The
read-only level-1 path does not unlock, clear the OS lock, or touch `EDITR`.

The ordinary reset catch measured:

```text
H0       = 0x30000000     // bit 29 request + bit 28 acknowledge
EDPRSR   = 0x2bb or 0x2b1
EDSCR    = 0x01053d27     // status 0x27: reset catch; error clear
latency  = about 20 ms on the quiet measured system
```

Restart was an exact 64-bit write of `0x40000000`. The phone stayed up. The
wrapper also reads back `H0`, `EDPRSR`, and `EDSCR` after release
(`a10-krw.m:1127-1149`). The retained ledger establishes successful restart,
but it does not preserve the raw post-release `H0` value; a new preflight must
require `H0 == 0` after restart rather than assume it.

### What DLR does and does not prove

There is **no successful DLR read for the halt-after-reset state on this A10**.
Reading `DLR_EL0` requires an injected `MRS` through `EDITR`, and the A10 reset
catch refuses that access. The optional higher levels in
`a10-krw.m:1063-1124` attempted it; the safe level-1 path deliberately does
not. Therefore this bridge must not claim a measured DLR equal to the reset
vector.

What is measured is stronger than a sampled ordinary PC for this purpose:
`EDSCR.STATUS == 0x27` is the architectural reset-catch state, accompanied by
the halt-after-reset request/acknowledge pair. The exact immutable reset entry
is `0xfffffff007138400`; its first instruction clears `OSLAR_EL1`, and the KTRR
writes are later at `0xfffffff00713845c`, `...460`, and `...468`. This ordering
is recorded in `a10-cpu1-saved-context-rop-20261211.md:36-70`.

The separate `lockdown_done == 0` experiment was a live-halt path, not this
reset catch. Its source tries to identify `DLR == phys(0xfffffff007138438)` at
`a10-krw.m:939-969`, but A10 instruction injection failed generally. Do not use
that result as DLR evidence for ordinary idle.

### CPU identity: how the app knew its actor was on CPU1

The app used the outbound debug transfer register, not scheduler affinity:

```text
MSR DBGDTRTX_EL0, marker
read32(ED0 + 0x08c)
```

If CPU0's external view contains the unique marker, the user thread is running
on CPU0. With exactly two logical CPUs, a marker miss while CPU0's block is
powered and responding identifies CPU1. `whoami_rounds` implements this at
`a10-krw.m:604-629`; the guarded capture loop waits for 2,000 consecutive CPU0
marker misses before arming and withdraws immediately if a marker appears at
`a10-krw.m:846-871`.

There is also a causal check specific to halt-after-reset: CPU0 cannot enter
ordinary idle while it is executing the busy actor. A CPU0 idle-reset catch can
therefore occur only after that actor is executing on CPU1. Once CPU0 is
acknowledged halted, any continuing actor is necessarily on CPU1. This is not a
license to block: all pages, mappings, output buffers, and code must be
prefaulted/wired, with no logging, allocation, syscall, lock acquisition, or
sleep between arm and release.

### PMGR and reset primitives

- `0x202f20020`, low five bits, is the cluster performance-state read. State 9
  was measured with load. It is an availability guard, not a per-core reset
  control (`a10-ktrr-locked-20261126.md:2491-2502`).
- The stock Mach `processor_exit(cpu1)` / `processor_start(cpu1)` pair was
  measured working. It is irrelevant to the desired idle bridge because that
  path selects `start_cpu`, not `resume_idle_cpu`.
- m1n1's family start sequence is PMGR base `0x20e000000 + 0xd4000`, then writes
  `1 << core` to `+0x4` and `+0x8`. It is used in the existing cold boot, but a
  raw AP write to start/reset live CPU0 has not been qualified for this iOS
  experiment and is unnecessary here
  (`a10-ktrr-locked-20261126.md:1943-1947`).
- `0x202050000` / `0x202150000` are the per-logical-core reset-address blocks;
  live reads showed their lock bit set. This bridge does not change them.
- Device-tree `cpu_halt` at `0x202f500b0 := 0xf`, and the documented CPU1 halt
  block at `0x202140000`, remain **unknown** on retail A10. No selectivity or
  safe-release result exists (`a10-debug-inbound-20261127.md:72-89,422-432`).

## 2. Why the role-inverted ordinary-idle bridge is structurally sound

### Observed/static

`Idle_save_context` at `0xfffffff00713c8a0` stores the thread context,
including LR at `context+0x68` and SP at `context+0x70`, switches to the idle
stack, and branches to `cpu_idle`. Ordinary idle reaches `DSB SY; WFI` at
`0xfffffff0072725d0..d4`. `cpu_machine_idle_init` stores the physical address of
`resume_idle_cpu` at `cpu_data+0xc0` and executes `DSB SY`.

On a power-gated idle wake, the common vector relocks KTRR, finds this CPU's
`cpu_data`, accepts the exact `resume_idle_cpu` handler, enables the MMU, and
eventually enters `Idle_load_context` at `0xfffffff00713c920`. That routine
reloads X30 from `context+0x68`, SP from `context+0x70`, and returns. Exact
ordering and fields are in
`a10-aop-cpu1-rop-gate-20261211.md:80-124,151-182` and
`a10-cpu1-saved-context-rop-20261211.md:134-184`.

The system-sleep route is different: `cpu_sleep` writes `start_cpu` to
`cpu_data+0xc0` before `_ml_arm_sleep` publishes `SUSP`. It must not be used for
this chain (`a10-aop-cpu1-rop-gate-20261211.md:126-165`).

### Observed/live

- CPU0's debug block survived 37 million reads from CPU1 over 30 seconds while
  CPU0 repeatedly power-gated. Observed states included running `0x201`, down
  `0x2ae/0x286`, transition `0x2af/0x2ab`, and post-power-up `0x20b`, at about
  300 power-ups/s on the quiet measured phone
  (`a10-ktrr-locked-20261126.md:2785-2791`).
- CPU0 halt, restart, and halt-after-reset all work. The reset catch has the
  exact `H0`/`EDPRSR`/`EDSCR` tuple above, and restart leaves iOS alive
  (`a10-ktrr-locked-20261126.md:3007-3015`).
- The app can remain live on CPU1 while observing and controlling CPU0; the
  marker mechanism and the 37-million-read run establish that side of the
  bridge.

### Inferred

If, after reset catch, CPU0's live `cpu_data+0xc0` is still exactly
`phys(resume_idle_cpu)`, the reset was an ordinary idle wake rather than the
system-sleep/hotplug path. CPU0 can no longer overwrite the context while H0 is
acknowledged. CPU1 then has a race-free interval to stage and verify both
context words. Releasing CPU0 must traverse the normal reset vector and
`Idle_load_context` because neither reset-handler data nor text was changed.

This is the synchronization mechanism the original CPU1/AOP proposal lacked.
It applies the same finite chain to CPU0; the current staging backend is
hard-coded to find `cpu_phys_id == 1` at
`third_party/Trigon/Trigon/Exploit/a10_cpu1_rop_stage.c:54-76` and must be
generalized before any flight.

### Unknown

- The exact CPU0 `active_thread`/`thread+0x4d8` context identity at the caught
  idle generation must be inventoried live. It must not be copied from an
  earlier sample.
- No live run has patched CPU0's caught idle context and observed the finite
  cookie chain.
- No successful DLR sample exists for reset catch; the gate must use reset
  status plus the retained handler/context predicate.
- The maximum safe hold duration is bounded by the watchdog. Existing evidence
  says milliseconds are comfortable and seconds are not; there must be a tight
  deadline and no diagnostic work in the held interval.

## 3. Exact H0 arm, hold, rollback, and release protocol

Precondition: a 64-bit read of `H0` is **exactly zero**. Any other starting
value is a hard stop; do not try to preserve or reinterpret unknown sticky bits.

1. **Arm:** one aligned 64-bit write `H0 = 0x20000000` (`1 << 29`).
2. **Wait:** bounded polling only. Require both `H0 & 0x10000000` and
   `EDPRSR & (1 << 4)`.
3. **Qualify:** require `H0 == 0x30000000`, `EDSCR == 0x01053d27` with its
   error bit clear, and an allowed observed reset-held `EDPRSR` value/bit mask.
4. **Hold:** perform all context identity checks, staging, LR/SP writes, cache
   publication, and independent readback with H0 untouched. Bit 29 **must
   remain asserted**. The read-only bit-28 acknowledge is not a replacement for
   the level request. Do not write bit 31, bit 26, bit 27, zero, or a guessed
   restoration value while committing.
5. **Commit/release:** only after both patched words and the complete fake stack
   verify, write one aligned 64-bit value `H0 = 0x40000000` (`1 << 30`, and no
   other bit). This is the exact measured restart operation and clears the
   halt-after-reset request in the existing wrapper.
6. **Postcondition:** within the tight bound require `EDPRSR` halted bit clear,
   `H0 == 0`, and CPU0 progress/iOS liveness. A post-release nonzero H0 is a
   failed gate even if the UI appears alive.

If no acknowledge arrives, write `H0 = 0` to withdraw the unfulfilled request.
If CPU0 is acknowledged but any validation fails, leave bit 29 asserted while
restoring the exact original LR/SP, clean them through the certified path, and
read them back twice. Release with bit 30 only after exact restoration. If
restoration cannot be proven, **do not release corrupted state**; retaining the
hold and accepting a watchdog reboot is safer.

The guarantee is deliberately narrow: H0 prevents CPU0 instruction execution
between acknowledge and restart. It does not freeze CPU1, the system cache,
DMA, or the scheduler. The actor therefore still needs the nonblocking and
memory-wiring gates.

## 4. Cache and physical-write assessment

### What is proved

- `Idle_save_context` precedes `DSB SY; WFI`, so its stores are ordered and
  complete in the AP coherency domain before the idle instruction.
- Normal iOS power-gated idle already depends on those saved words surviving
  reset and being read by `Idle_load_context`; otherwise ordinary idle could
  not resume.
- The finite-chain backend correctly requires a `clean_to_poc` callback and
  verifies its arena through an independent physical read
  (`a10_cpu1_rop_stage.c:86-108`). It has not yet implemented the two live
  context stores.
- AOP mode 41 proved an AP/AOP cache handoff on one retained PurpleGfxMem page:
  AP initialization, AOP marker store, AP and AOP readback, cookie restore, and
  exact zero restore all passed. Exact log:
  `build/kpp/a10-aop-trigon/logs/179700463711936-dram-witness/Documents/a10-warm-lab-mode-41-179700463711936.log:30-40`.
  The AP side surrounded `sys_dcache_flush` with `DMB SY` at
  `a10_aop_test.c:950-960`; the AOP store path performed `DSB; DCCMVAC; DSB;
  ISB` (`a10_aop_test.c:1997-2004`).

### What is not proved

Stock Trigon physical writes are **not yet a certified context-commit path**.
`trigon_physwritebuf` and `trigon_physwrite64` map the physical address, perform
`memcpy` or a volatile store, then unmap; they contain no barrier, cache clean,
or independent verification
(`third_party/Trigon/Trigon/Exploit/memory.c:45-68,95-106`). The A10 test notes
that this mapping has physical/Device behavior and even required aligned
32-bit accesses (`a10_aop_test.c:926-938`). Mapping a page that is simultaneously
Normal-cached by XNU with a conflicting Device type is an aliasing/coherency
hazard. A successful PurpleGfxMem test does not certify a live XNU context page.

There is also no direct measurement that CPU0's context line was explicitly
cleaned all the way to DRAM before the reset catch. `DSB SY` proves AP-coherent
completion, not a particular external DRAM location. Functional idle resume and
the reset/power-collapse state are strong evidence that the line is retained
and no stale private CPU0 cache can execute while held, but the exact cache
residency is still inferred.

### Required commit backend

Do not use the unmodified `trigon_physwrite64` for LR/SP. Use either:

1. the kernel virtual alias plus a kernel/user primitive that writes it, then a
   real clean-to-PoC operation; or
2. a process-private **Normal, Inner-Shareable, RW** alias whose descriptor
   attributes match the existing XNU mapping, followed by `DMB SY`,
   `sys_dcache_flush`, `DMB SY`, and independent physical/read-only-alias
   verification.

The old probe already demonstrates the descriptor pattern: `map_kdata` clones
an existing ordinary user leaf and replaces only the output PA
(`a10-krw.m:749-768`), whereas `map_dev` uses the explicit Device descriptor
(`a10-krw.m:189-215`). The new Trigon backend must preserve this distinction.

Once CPU0 is reset-held, two sequential 64-bit stores are safe; no 128-bit
atomic store is needed because CPU0 cannot consume the half-patched pair. Keep
bit 29 asserted until both stores, cache publication, and independent readback
are complete.

## 5. Smallest reversible discriminators

### Gate A: strictly read-only context, no ROP

This is the next flight. Its only state changes are H0 arm/release.

1. Verify exact device/build/kernel fingerprints and gadget bytes. Require
   `H0 == 0`; record CPU0 `cpu_data`, `phys_id`, `+0xc0`, active thread,
   `thread+0x4d8`, context LR/SP, and every separately translated PA.
2. Prefault and wire all code/data/MMIO mappings. Initialize the fake-stack
   arena and cookie to zero, clean it, and verify it independently, but do not
   point the context at it.
3. Establish the CPU1 actor with consecutive outbound-marker misses. Enter the
   no-syscall/no-fault loop.
4. Write only H0 bit 29 and wait within the measured bound.
5. Require exact `H0 == 0x30000000`, `EDSCR == 0x01053d27` with no error, and
   reset-held `EDPRSR`. Do not unlock, clear the OS lock, read `DLR`, or touch
   `EDITR`.
6. Read only: require CPU0 `cpu_data+0xc0 == phys(resume_idle_cpu)`, the same
   active thread/context identity, and two stable reads of original LR/SP via
   the independent physical path. Require the cookie still zero and fake-stack
   checksum unchanged.
7. Write only H0 bit 30. Require halted clear, H0 zero, normal CPU0 progress,
   and iOS liveness. Preserve the in-memory trace and log only after release.

Three identical clean cycles are sufficient to establish repeatability; do not
vary registers or add diagnostics inside the hold.

This gate proves the join point and safe release. It does not prove the context
write/clean backend.

### Gate B: harmless write-path proof before LR/SP corruption

Use the exact commit backend on a dedicated wired Normal-memory arena: write a
nonzero generation cookie, clean to PoC, read it through an independent mapping,
restore zero, clean, and verify zero. Run it once outside the hold and once
while CPU0 is reset-held. No CPU0 context word changes. This upgrades the
PurpleGfxMem/AOP result to the exact AP-only mapping and cache path used by the
bridge.

Only after Gates A and B pass should the finite chain patch LR/SP. The chain
already restores LR, restores SP, executes a barrier, writes its cookie,
executes another barrier, and re-enters `Idle_load_context`; see
`a10-cpu1-saved-context-rop-20261211.md:206-387`.

## 6. AP versus AOP actor

### AP CPU1

**Sufficient and preferred.** It already has the proven CPU0 MMIO view, the
current-core discriminator, Trigon's physical inventory, and access to a
Normal/coherent context alias. After CPU0 acknowledges reset hold, CPU1 can
stage, patch, clean, verify, and release without any AOP callback. This is the
shortest failure chain.

### AOP

AOP is not needed for commit once the CPU1 actor remains live. It would only
duplicate CPU1's jobs while adding a second MMU, cache-maintenance contract,
32-bit store sequencing, callback lifetime, and status-channel failure modes.
Mode 41 proves that an AOP actor can exchange ordinary DRAM with AP under an
explicit cache protocol, not that it can safely mutate the XNU context page.

Historical PMP evidence also does not supply the hold: during a real system
sleep it read CPU0 `EDSCR = 0x02013c02`, with CPU0 not halted and `EDITR` not
ready (`build/kpp/a10-aop-trigon/logs/PMP-EDSCR-PROOF.txt:1-15`). That is the
invalid `start_cpu` system-sleep route, not the ordinary-idle bridge.

An AOP implementation remains possible in principle if AP userland cannot stay
scheduled: it could poll H0/EDPRSR and write data while CPU0 is held. It still
needs a proved AOP Device-MMIO mapping for H0, a Normal mapping for the context,
64-bit word assembly/verification, and an exact restart write. None of those is
necessary for the AP-first discriminator.

## 7. Hard safety gates

- Exact D101 `18A8395` identity and byte fingerprints; no cross-build addresses.
- CPU0 only: exact known `ED0`/`H0`. No blind CPU1/cluster-register probing.
- Initial H0 exactly zero. Use only bits 29 and 30; never bits 26/27/31 in this
  sequence.
- Positive CPU1 actor proof immediately before arm; no syscall, page fault,
  allocation, logging, sleep, mutex, or scheduler-dependent action while held.
- Positive reset catch: bit-28 acknowledge, EDPRSR halted, EDSCR reset-catch
  status/error-clear. No DLR/EDITR experiment.
- Positive ordinary-idle identity after catch: handler exactly
  `phys(resume_idle_cpu)`, current `active_thread` and `thread+0x4d8` stable,
  original LR/SP stable in two samples.
- H0 bit 29 remains asserted through the entire patch and restore interval.
- Matching Normal-memory alias or kernel-KVA write only; no stock Device-typed
  Trigon write to the live context.
- Complete fake stack and cookie initialized/cleaned/verified before context
  patch. Translate LR and SP fields separately and reject page-boundary/layout
  surprises.
- Context stores cleaned and independently read back before release. On any
  mismatch, restore and verify while still held; if restoration is uncertain,
  do not release.
- Tight monotonic deadline below the watchdog margin. Release is the single
  exact `H0 = 1 << 30` write; afterward require H0 zero and CPU progress.

## 8. Assessment

- Direct CPU1 debug bridge: **no-go with current evidence**. The endpoint is
  unknown, not merely missing one register offset.
- CPU0 role-inverted read-only catch/release gate: **high confidence
  (about 90-95%)** because the exact hardware catch and release were already
  measured; remaining work is combining them with live idle-context inventory.
- First finite CPU0 cookie chain after a correct Normal/clean backend:
  **moderate-to-high (about 65-75%)**. The control-flow gadgets and hardware
  hold are concrete; the unflown risks are target-context identity, cache
  publication, and watchdog budget.
- The same test using unmodified Trigon Device physical writes: **not safe to
  fly**. Readback alone does not repair the conflicting memory-type/cache
  contract.

The smallest useful next step is Gate A, not a ROP flight and not another AOP
sleep callback.
