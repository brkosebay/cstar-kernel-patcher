# A10 warm-jump authoritative ledger

Last updated: 2026-12-23 (mode 67 AOP-to-AMCC rejection measured)

## Latest device result — 2026-12-23

**CLOSED [M]: the tested AOP-core Normal-memory protected-DRAM store path.**
Mode 67 reused the proven mode-41 ordinary-DRAM writer/control, then targeted
inert zero padding at `__LAST+0x100`. Corrected test76 produced two AMCC
panics matching the target PAs: `0x8054a0100` / `0x8045c4100` versus
`MCCAFERRLOG[0]=0x054a0100` / `0x045c4100`, both INTSTS `0x1800000`.
Attached console confirms the ordinary-DRAM control passed and the second
run reached the AOP marker store. This supersedes the earlier unmeasured
AOP-permission hypothesis, without claiming every IOP/master is tested.
See [the full mode-67 record](experiments/a10-aop-amcc-write-20261223.md)
for artifact hashes, boot matching and the harmless test75 preflight refusal.
No m1n1 execution or accepted protected write was demonstrated. Do not retry
this AOP path through a descriptor/value variant without a distinct mechanism.

## Latest evidence review — 2026-12-23

Read [the route review](research/a10-warm-entry-review-20261223.md) before
using the older candidate lists below. It corrects the unsupported A10 META
suggestion, conflicting busy-core debug reports, the zero-bound hang versus
skip claim, the inconclusive same-value AMCC-write proposal, and the
distinction between MMU-off m1n1 entry and a complete Linux transition.
Apple's source also supplies contrary evidence to the proposed boundary-
crossing executable block mapping. None of these corrections is a new
hardware result. The final mode-66 receipt below supersedes item 10 of
`Exact next work`: the SmartIO/CWRR EDITR combination was flown and rejected.

## Current research swarm — 2026-12-23

The owner authorized 12 paid OpenCode Go DeepSeek V4.1 Flash 1214 lanes at
`max` reasoning. All launches were acknowledged. Scopes, report ownership,
task IDs and thread links are preserved in
[the swarm register](research/SWARM3-20261223.md). Lane 02 completed and was
reviewed: its original IOP-to-AMCC hypothesis was followed by the mode-67
AOP rejection above. Other untested ports remain separate unknowns; EC0p
is not an established independent DMA engine. Its suggested `__LAST` padding
target is AMCC-covered but CPU-KTRR-excluded. All 12 initial lane results and
the targeted lane-04 follow-up are received; cross-lane reconciliation is
recorded in the register. No complete A10 chain is established. The owner's
separate A11 question is assessed in
[A11 feasibility](research/a11-warm-entry-feasibility-20261223.md), with no A11
device/build validation claimed.
research reports alone imply no new bypass. The register is the resume
point after compaction; do not duplicate its active tasks.

## Historical swarm snapshot — 2026-12-13

Eight OpenCode Go / DeepSeek V4.1 Flash research lanes were launched in
parallel. Five have completed (other requesters, PMGR/reset, L2/requester,
historical techniques, and pre-lock data pointers); three remain active.
Their scopes are deliberately separate:

1. reset-vector / IORVBAR ordering and races;
2. AOP reconfiguration engine and event-7 bugs;
3. debug-fabric aliases, CTI, DAP and transfer paths;
4. other coprocessor and DMA requester identities;
5. PMGR sleep/reset/state-loss bugs;
6. L2/cache transaction and requester-confusion bugs;
7. historical A9/A10/A11 techniques and CVEs; and
8. exact pre-KTRR data-dependent control pointers.

Shared target: one pre-KTRR CPU0 PC redirect into retained m1n1. A lane must
return exact evidence, a probability estimate, and a smallest decisive test.
It may not promote an inference to `PROVEN`, touch the phone, edit source, or
reopen the measured-closed EDITR, AMCC, post-lock private-fetch, or late
IORVBAR routes without a genuinely different mechanism. The orchestrator will
deduplicate and adversarially review all results before adding a candidate to
`Exact next work` or building a device test.

Lane 5 (PMGR / sleep / reset) has completed. Its exact 18A8395 reset-vector
RE agrees with the existing study that ordinary core reset has no writable
pre-KTRR branch target: `lockdown_done` can only hold the core in a self-loop,
and the next inputs are the AMCC-protected `ctrr_begin/end` cells. Its one
candidate was the already-recorded but never measured S2R question: whether
AMCC register `0x2000007ec` bit 0 remains asserted after true system sleep.
That simple post-wake-unlocked route is now `CLOSED [M]`: the register read
`0x1` immediately before sleep and `0x1` after IOPMSleepSystem returned.

A read-only discriminator has been added to the existing Trigon/libkrw mode
50 sleep path. It reads `0x2000007ec` immediately before dispatch and after
IOPMSleepSystem returns and logs both complete values and bit 0. The host
runner's obsolete requirement for an armed PMP journal was removed; mode 50
is now standalone, while still remaining permitted as the sleep leg of an
armed phase 9/10 experiment. Offline build `test58` passed:

- app: `build/kpp/a10-aop-trigon-test58/Trigon-A10-AOP.app`;
- IPA: `build/kpp/a10-aop-trigon-test58/Trigon-A10-AOP.ipa`;
- binary SHA-256:
  `f88f1936dcb24c9f9f1b8e2969764b001cfc15dadd33e2e5d9bfab3d5e89f9d7`;
- IPA SHA-256:
  `3fde41d8d933e14579463f61dad7a555c31854b7e32e6e60d16d281c5491b4ee`.

The exact artifact was installed and both read-only discriminators were flown.
Mode 1 parsed all 643 live event-7 commands and found no destination write to
`0x2000007ec`, while still finding the two expected 64-bit IORVBAR writes.
Mode 50 then completed one real system sleep/wake and measured the AMCC lock
as asserted on both sides. This closes an unlocked window observable after AP
resume. It does **not** prove the bit never transiently clears before the AP
can execute the post-wake read; exploiting such a transient would require an
already-running autonomous requester or the reconfiguration engine itself,
not an ordinary post-wake AP write.

Lane 6 (L2 / cache / requester confusion) has also completed. It recommends
no new device flight. Its exact descriptor comparison shows that the accepted
PMP/AOP EDITR transaction and refused Fender EDITR transaction used the same
Device-nGnRE AttrIdx, width, address and writable AP bits; the remaining
difference is the hard-wired physical master port. T8010 exposes no DAPF or
DART stream-ID remap that can change that port. One evidence correction is
important: the L2 error record's requester value 1 decodes to the coarse
`snoop` port, not specifically `GFX`. Fender attribution comes from the
controlled flight provenance, while the error decoder itself names only the
external/snoop ingress class. No fabric/cache variant is promoted to the
candidate list.

Lane 4 (other coprocessor requesters) found the strongest unmeasured requester
candidate. Ordinary SmartIO DMA is peripheral-bound and is **not** an
arbitrary-MMIO primitive. The exact T8010 SmartIO firmware, however, has its
own AArch32 LPAE mapper: `FUN_00001738` builds 4 KiB L2/L3 tables at firmware
VA `0xd000/0xe000`, combines the host's low/high page fields into a 36-bit PA,
and `FUN_000018a6` maps that PA into the firmware's 32-bit VA. Setup opcode 3
passes a 32-bit physical page number (`low = data << 12`, `high = data >> 20`),
so CPU-private and peripheral pages above 4 GiB are representable. This makes
SmartIO the only untested DART-less IOP-family requester that might share the
AOP/PMP fabric authority rather than Fender's blocked external port. The next
flight is therefore a firmware-side harmless read of the AOP wrapper identity
at `0x210800008`, with the result returned through ordinary shared DRAM. Only a
passing identity read promotes a CPU-private read or same-value write test.

The first live SmartIO rung is now `PROVEN [M]`. Mode 56 flight
`179715952234760` read the exact AppleA7IOPV2 wrapper without writes:
remap-enable `0x1`, CPU control `0x10` (`RUN=1`), AP backing PA
`0x803fe2000`, IOP base `0`, mapped size `0x88000`, TX status `0x2cc01`, and
RX status `0x2aa01`. The result was `0`, with no retained state or reboot.
The exact `0x88000` size matches iOS's page-truncated mapping of the
`0x88060`-byte firmware, already documented by the Linux driver. An attempted
AP read of the active firmware backing through Trigon's early physical-map
primitive stalled after all wrapper/mailbox receipts; it was removed from the
inventory and is not a SmartIO requester verdict. The next rung remains the
firmware-originated AOP-wrapper identity read.

Static sleep-path RE also constrains this candidate: XNU sends SmartIO suspend
(EP0/opcode 4), gates `sio_p`, and restarts the core on active wake. AOP event
7 has already replayed locked IORVBAR before that restart. SmartIO is therefore
an awake requester/probe and possible setup helper, not the autonomous S2R
controller; the retained AOP/PMP machinery must consume any state it prepares.

Lane 7 (historical techniques) and lane 8 (pre-lock data pointers)
independently re-derived the exact reset vector. Before the KTRR lock it reads
only `lockdown_done`, `ctrr_begin`, `ctrr_end`, and two immutable `__pinst`
words. `lockdown_done` is the sole writable input and can only spin or
continue; the other inputs are read-only and AMCC-protected. The normal
per-CPU continuation is consulted only after KTRR locks and is validated to
one of two protected handlers. This closes the ordinary reset-vector search
for a hidden writable pre-lock pointer.

Lane 7's proposed cheap exception was whether the reset-vector page might sit
outside AMCC. The first implementation compared two incompatible coordinate
systems and incorrectly printed `covered=no`; that derived field from test59
is invalid. Corrected test60 used event-7's absolute CPU0 IORVBAR PA and live
`gPhysBase`: AMCC indices `0x72e..0xf7a`, vector PA `0x8037b0000`, relative
index `0xdec`, therefore `covered=yes`. The reset vector is inside AMCC.

This is the canonical short state for the D101/A10 warm-jump project. Read this
file before proposing a test, briefing an agent, or interpreting an old design
document. A device receipt overrides an older plan or report. Update this file
immediately after every flight.

## Scope: two separate workstreams

### A. Warm entry into m1n1

The mechanism under test is XNU saved-context ROP used to prepare retained
DRAM/state, followed by a CPU0 reset/deep-sleep transition and a redirect while
that core's KTRR is still clear. This is the KTRR/debug/ROP work. A private
DRAM page cannot be executed after KTRR has relocked; the flights below closed
that intermediate design.

### B. Reliable test environment

Trigon and the Trigon-to-libkrw port are already implemented. Amethyst work is
only a replacement for unreliable Taurine: port Amethyst's own iOS 14.1
post-exploit patches, handoff, bootstrap/launchd support, and userspace-reboot
implementation so the resulting jailbreak can run the existing tester and
request system sleep reliably. The requirement is not "avoid userspace
reboot"; it is "use Amethyst's userspace reboot instead of Taurine's broken
one." Amethyst is not the warm-entry exploit and must not redesign workstream A.

Target for both: iPhone9,3 / D101AP / T8010 (A10), iOS 14.1 build 18A8395.

## Status at a glance

| State | Result | Meaning / evidence |
| --- | --- | --- |
| **PROVEN** | Trigon to libkrw | Finished dependency. Do not port it again. Integration lives under `third_party/Trigon/Trigon/Exploit/`. |
| **PROVEN** | CPU0 ordinary-idle reset catch | CPU0 can be caught and held at the qualified reset state, then restarted. This is the control window used by the ROP flight. |
| **PROVEN** | Gate B wired arena | `Gate B PASS`; the 16 KiB wired Normal-WB page, user/physical/physmap aliases, publication, and restore path passed. See `build/kpp/a10-el1-editr/logs/selector-20261212T094625Z/a10-ops.log`, line 12. Do not call Gate B pending. |
| **PROVEN** | CPU0 finite saved-context ROP | Cookie `0x43505531524f5031` was written and the original LR/SP restored exactly. See `build/kpp/a10-rop0-gates/evidence/ROP0-FINITE-PASS-20261211.txt` and line 26 of the same `a10-ops.log`. Do not re-prove finite ROP. |
| **PROVEN** | ROP reaches an arbitrary private-page PC | Three panic-backed flights put CPU0 at the exact first instruction of the private gateway after the protected TTBR0/TLBI sequence. This proves saved-context control, register staging, root installation, TLBI and branch control. The first instruction never retired. |
| **CLOSED** | Execute private DRAM after KTRR relocks | The decisive flight measured `PXNTable=0` at both L1 and L2, installed a live-XNU executable leaf tuple, and still faulted on the first private-DRAM instruction with `ESR 0x8600000f`. On A10, KTRR rejects EL1 instruction fetches whose physical address is outside the locked executable range even when the translation is executable. More PTE/APRR/PXN variants cannot fix this. |
| **OPEN** | Pre-lock redirect to retained m1n1 | ROP remains useful for data-only preparation and protected-XNU gadgets. Execution must cross to m1n1 after a CPU0 reset/deep-sleep event and before the reset vector writes KTRR lock: via a working debug-PC transfer, a mutable event-7/IORVBAR input, or another pre-lock data-only control point. |
| **PROVEN** | Clean data-only Fender store | Mode 51 flight `179710445631526` poisoned only the context-save literal pair; Fender wrote cookie `0x47584631` to mapped zero padding at VA `0x86fc0`, then the literal and cookie were restored exactly. No branch, cave, register clobber, or framebuffer trigger was needed. |
| **PROVEN** | GFX requester writes chosen ordinary DRAM | Mode 53 flight `179710719273996` continuously poisoned both the unused Fender PTE line and literal line. Fender mapped VA `0x87000` to PA `0x87b684000`, wrote the cookie, and exact cleanup restored PTE/literal/scratch. |
| **CLOSED** | Momentarius/GFX write through A10 AMCC | Mode 54 flight `179710774079614` changed only the mode-53 leaf PA to zero padding at `__LAST+0x100`. It caused an immediate `AMCC Error!`; `MCCAFERRLOG[0]=0x04a14100` matches target PA `0x804a14100`, and the panicked task was `Trigon`. The GFX requester reaches AMCC, but AMCC rejects the locked-range write. More GFX requester/cache variants cannot turn this into a KTRR write without a distinct AMCC vulnerability. |
| **CLOSED** | Fender requester to CPU0 debug MMIO | Corrected mode 55 flight `179711489623283` mapped CPU0 EDITR with Fender's own Device-nGnRE AttrIdx1. The controlled Fender store emitted an exact 4-byte PIO transaction to PA `0x202210084`; L2 rejected it as `addr map hole/size mis-match`. The error record calls the ingress `snoop` and does not itself identify GFX; master attribution comes from the controlled flight. The physical accelerator port is blocked before EDITR. |
| **PROVEN** | SmartIO live wrapper/remap/mailbox | Mode 56 flight `179715952234760` measured RUN=1, remap enabled, AP backing `0x803fe2000`, IOP base 0, size `0x88000`, and active TX/RX status. This proves the live controller and wrapper geometry, not yet a firmware-originated foreign MMIO access. |
| **PROVEN** | Fender→SmartIO execution and foreign MMIO read | Mode 57 flight `179717493319390` used one Fender power edge to publish the 68-byte endpoint-1 hook into SmartIO's live backing. Both live mailbox requests returned opcode `0x65`; SmartIO executed the hook and returned AOP identity `0x10e00000` in its DRAM receipt. USB stayed present, `CPU_RUN=1`, and the flight returned code 0 without sleep or reboot. The patched endpoint is dormant after its one-shot use; a SmartIO reload restores the pristine image. |
| **CLOSED** | SmartIO writes CPU0 IORVBAR | SmartIO read CPU0 IORVBAR low successfully, but its same-value 32-bit store produced an exact L2C PIO rejection at `0x202050000`. The rejection occurs before IORVBAR lock semantics. |
| **CLOSED** | Runtime edit of event-7 reconfiguration data | SmartIO read the exact CPU0 event-7 literal, but its reversible store was silently ignored. Modes 58 and 59 then proved both `LOCK_SET` and `LOCK_RANGE` are sticky after iBoot: `1/1/1` and `0x37fb3600` three times. No requester or alias variant can unlock or shrink this range at runtime. |
| **CLOSED** | IORVBAR unlock during the proven state-L reset hold | Mode 60 caught and externally halted CPU0 in the qualified pre-KTRR reset loop (`EDPRSR=0x211`, halt ACK set). A CPU1 Device read returned the same full IORVBAR value before, during, and after the hold: `0x102000803268001`; bit 0 remained set in all three samples. Per-core reset/hold does not expose a writable unlocked IORVBAR window. |
| **CLOSED** | Fender physical-address wrap into ordinary DRAM | The proven mode-53 requester was flown with its fresh scratch PA offset by +2, +4, +8 and +16 GiB. +2 GiB and +16 GiB published the complete leaf but produced no cookie and restored exactly. +4 and +8 GiB produced immediate AMCC address-filter panics (`MCCAFERRLOG0=0x3d828000` and `0x33738000`); the high address bits reached the controller rather than being dropped. None of the tested aperture bits aliases back to the scratch page. |
| **CLOSED** | Writable physical page inside the CPU KTRR range | Read-only mode 63 measured `ctrr=[0x802dd4000,0x804efffff]`, XNU `rorgn=[0x802dd4000,0x804f07fff]`, and live AMCC limits `[0x802dd4000,0x804f04000]`, with both locks set. The CPU executable range begins exactly at the AMCC lower bound and ends below both upper bounds. There is no lower or upper writable-but-EL1-executable boundary page for protected ROP to use. |
| **PROVEN / CLOSED for IORVBAR** | EDPRCR.CWRR reset catch | Mode 64 issued a genuine CPU0 core-warm reset and caught halt-after-reset: `EDPRSR 0x211->0x219`, `EDSCR 0x3053d13->0x1053d27`, then restarted to `EDPRSR=0x201`. This is a new deterministic pre-KTRR debug state. Full IORVBAR nevertheless remained `0x1020008048cc001` with lock bit 1 before, during and after. CWRR is useful for the next EDITR diagnostic, but it does not create an IORVBAR-write window. |
| **CLOSED for AP/CPU1 requester** | EDITR during the CWRR reset catch | Mode 65 reached the first 32-bit EDITR write after the proven `EDSCR=...27` CWRR catch. The exact transaction panicked with `L2C PIO error ... from snoop ... addr=0x202210084`; no instruction or DTR marker executed. The distinct reset state does not admit AP/CPU1-originated EDITR. |
| **CLOSED** | SmartIO as autonomous S2R actor | Exact 18A8395 sleep RE suspends it, gates `sio_p`, and restarts it only after AOP's locked-IORVBAR replay/CPU release. Use it awake only; AOP/PMP must own the retained transition. |
| **CLOSED** | Reset vector outside the AMCC range | Corrected mode-1 flight `179711847738843` decoded the live AMCC range as `[0x801cb8000,0x803de8000]` and CPU0's reset vector as PA `0x8037b0000` / AMCC page index `0xdec`; it is covered by raw limits `0x72e..0xf7a`. Test59's earlier `covered=no` mixed kernelcache-relative and DRAM-relative indices and is invalid. |
| **NOT ACHIEVED** | m1n1 entry | Do not say m1n1 has run through the new warm-entry route yet. |

## Measured PMP/AOP results

These are completed measurements, not pending ideas.

| State | Result | Evidence |
| --- | --- | --- |
| **PROVEN** | PMP retained branch | Apple's context save published the cave target and iOS resumed. `build/kpp/a10-aop-trigon/logs/179694163590639-pmp-branch-check/Documents/a10-warm-lab-mode-20-179694163590639.log` |
| **PROVEN** | PMP read/write sentinel | Exact payload and `sentinel=1`. `build/kpp/a10-aop-trigon/logs/179698656117778-pmp-store-check/Documents/a10-warm-lab-mode-23-179698656117778.log` |
| **PROVEN** | PMP page-table/cache publication | Coherent root/L3 geometry passed in the mode-26 receipt. `build/kpp/a10-aop-trigon/logs/179698710469841-pmp-cache-check/` |
| **PROVEN** | PMP can read AOP wrapper MMIO | Exact identity `0x10e00000`. `build/kpp/a10-aop-trigon/logs/PMP-MMIO-IDENTITY-PROOF.txt` |
| **PROVEN** | PMP can read CPU0 EDSCR | `0x02013c02`; CPU not halted, ITR not ready, no error. `build/kpp/a10-aop-trigon/logs/PMP-EDSCR-PROOF.txt` |
| **PROVEN** | PMP can read CPU0 IORVBAR low | `0x049f0001`, matching the awake reference. `build/kpp/a10-aop-trigon/logs/179698963014940-pmp-iorvbar-check/Documents/a10-warm-lab-mode-36-179698963014940.log` |
| **PROVEN** | PMP restored-context hook | Saved return/PC `0x100fdad`, status `0x3`, exact rollback in the mode-16 receipts. This controls PMP, not CPU0. |
| **PROVEN** | AOP retained deep-entry/return callbacks | A real type-7 sleep produced 25,609 classified callbacks with an ordered restored return and exact cleanup. The autonomous AOP controller exists. |
| **CLOSED** | Direct IORVBAR write in the known AOP callback | The extended sampler completed 23,421 IORVBAR reads across 11,856 entry and 11,570 return callbacks. Both phases always read a locked vector (`0x03640001`); `entry-unlocked=0`, `return-unlocked=0`. This callback is too late to write IORVBAR. |
| **CLOSED** | PMP writes locked AOP SRAM | Rejected with status `0x13`; original word remained exact and temporary PTE returned to zero. `build/kpp/a10-aop-trigon/logs/PMP-LOCKED-AOP-WRITE-PROOF.txt` and `PMP-LOCKED-AOP-WRITE-ROLLED-BACK.txt`. Do not rerun this discriminator. |
| **CLOSED** | Earliest PMP retained-reset IORVBAR write window | Corrected modes 38→50→39→40 ran before normal PMP resume and measured CPU0 IORVBAR `0x033e8001`: lock bit `1`, already locked. The temporary Device PTE returned to zero and rollback restored seed/vector/PTE/state/cave exactly. Payload SHA-256 `f1e13d4ae7d6fd2a3810972a8b3d6de98576df5204c60430a817c884633b0920`. |
| **CLOSED** | AMCC lock open after system sleep | Standalone Trigon/libkrw mode 50 flight `179711789376487` measured physical `0x2000007ec` as `0x1` immediately before IOPMSleepSystem and `0x1` after the successful wake return. Credentials, task flags, csflags and the borrowed entitlement entry restored exactly. Live mode-1 inventory `179711786873686` independently parsed all 643 event-7 commands and found no explicit write to the AMCC lock register. This closes an AP-observable post-wake unlock, not an unmeasured pre-AP transient. |

## Measured debug results

| State | Result | Meaning / evidence |
| --- | --- | --- |
| **PROVEN** | Halt/restart and reset catch | The halt control is useful for holding/restarting CPU0 and creating the saved-context window. |
| **CLOSED** | Direct EDITR instruction execution | Both requester tests reached EDITR in state L and only set EDSCR.ERR (`0x03053d13 -> 0x03053d53`): the exact selector/ROP chain and the AOP-originated NOP receipt. No injected instruction executed. See `docs/kpp/experiments/a10-el1-editr-rop-20261212.md` and `build/kpp/a10-aop-trigon/logs/179704358486561-editr-nop/aop-hold-host.log`. Do not add requester or instruction variants without new hardware evidence. |
| **CLOSED** | Direct DLR/PC steering without EDITR | A10 exposes no separate system-memory DLR register in this path. Reading or writing `DLR_EL0` requires an injected `MRS`/`MSR` through EDITR, so halt/restart alone can only resume at the stopped PC. |
| **CLOSED** | GFX/Fender as an alternate EDITR requester | The first mode-55 flight used AttrIdx2 and produced a 16-byte cached snoop rejected as `bad size`. The corrected AttrIdx1 flight produced exact 4-byte PIO (`cmd=8`, byte mask `0x3`) to EDITR but was rejected by the L2 address/requester map. The L2 record's requester field is the coarse `snoop` ingress; the controlled test supplies Fender provenance. This is not a KTRR rejection and not an instruction-selection issue. |

## Closed post-lock gateway and the role ROP still has

The saved-context chain uses only protected XNU text and is proven. Its
protected sequence writes TTBR0, performs `TLBI VMALLE1IS`, executes the
required barriers, and returns to a caller-selected PC. Three flights reached
that exact PC. The last flight also measured both parent table descriptors:

```text
L1=0x873d20003 PXNTable=0
L2=0x84592c003 PXNTable=0
leaf 0x046000081c1d4e43 -> 0x044000081c1d4e83
```

CPU0 nevertheless faulted at the first gateway instruction. That is the A10
KTRR physical-fetch rule, not a missing page-table bit. Therefore:

- post-lock ROP may call gadgets already inside the locked XNU executable
  range and may prepare arbitrary writable data/state;
- post-lock ROP may not transition to m1n1 or any other code staged in ordinary
  DRAM;
- a core reset clears that core's KTRR state, but Apple's reset vector relocks
  it before consulting the normal writable per-CPU continuation;
- the remaining job is to redirect CPU0 during that short pre-lock interval.

## Exact next work

1. Do not fly the private-page gateway again.
2. Keep the staged m1n1 image and all handoff records in warm-retained DRAM.
3. Use the proven protected-XNU ROP only for data/state preparation.
4. PMP-at-P0 is measured too late for IORVBAR: do not retry it with another
   mapping, descriptor, or callback variant.
5. Treat Fender/Momentarius as a proved ordinary-DRAM staging primitive only.
   AMCC rejected its locked-range store and L2 rejected its exact 4-byte
   Device PIO to CPU0 EDITR. Do not try another instruction, transfer width,
   or adjacent debug register with the same requester.
6. SmartIO requester admission is fully classified: CPU-private reads pass,
   CPU0 IORVBAR writes are rejected by L2C PIO, and locked reconfiguration
   SRAM plus both lock-control registers ignore writes. Do not retry another
   SmartIO/AOP/PMP alias, value, width, or requester against these targets.
7. State-L IORVBAR timing is now measured closed: the full 64-bit register
   remained `0x102000803268001` (lock bit 1) before, while CPU0 was halted in
   the pre-KTRR reset loop, and after restart. Do not retry reset timing,
   another read width, or a store while held.
8. Physical-address wrap is measured closed at the candidate +2, +4, +8 and
   +16 GiB bits. Do not retry another cache-maintenance or leaf-attribute
   variant: +4/+8 reach AMCC as distinct addresses and +2/+16 do not alias.
9. The live CPU executable range is wholly inside the AMCC read-only range.
   Protected ROP has no writable in-range boundary page; do not retry the
   `ctrr_begin/end` versus `rorgn_begin/end` hypothesis.
10. CWRR is proven and produces reset-catch EDSCR status `0x27`, but IORVBAR
    remains locked and an AP/CPU1 EDITR write in that exact state is rejected
    by L2C PIO. Do not retry the AP requester, instruction, width, or timing.
    The only justified combined debug discriminator is the already-controlled
    SmartIO requester issuing the one EDITR write while CPU0 is in this CWRR
    catch, because SmartIO previously passed CPU-private EDSCR reads and is a
    different fabric port.
11. Taurine remains the temporary environment only when a device flight is
   ready. The Amethyst port is tracked separately below.

## Reliable test-environment status

| State | Result | Meaning |
| --- | --- | --- |
| **PROVEN** | Trigon/libkrw provider | Already works on the target and supplies the existing tester. |
| **BUILT, NOT FLOWN** | Amethyst iOS 14 scaffold | `scripts/kpp/build-amethyst-a10.sh` builds the app and `krwd` for arm64/iOS 14 with zero errors. This proves compilation only. |
| **IMPLEMENTED, NOT FLOWN** | Keep-alive Trigon service seam | `trigon_service()` returns with KRW active; Amethyst links the real symbol. Host-special-port geometry and 64-bit pointer writes in `krwd` were corrected. |
| **OPEN** | Persistent post-exploit environment | Trust-cache allocation/lifetime, remount, launchd hook/basebins, Amethyst handoff, userspace reboot, post-reboot KRW reacquisition and SSH have not passed on the phone. |
| **NOT ACHIEVED** | Taurine replacement | Do not call the Amethyst scaffold a working jailbreak until the complete userspace-reboot flight passes. |

## Routes not to reopen without new evidence

- Direct EDITR instruction injection on this A10.
- AP/CPU1 EDITR injection in either ordinary state L or the CWRR reset catch.
- GFX/Fender requester variants aimed at the CPU0 debug aperture.
- PMP direct write into locked AOP SRAM.
- dmaFail/Gallium as an A10 KTRR solution.
- Re-porting Trigon or libkrw.
- Treating Amethyst as the KTRR/debug/ROP warm-entry mechanism.
- Re-running Gate B or the finite CPU0 ROP proof.

## 2026-12-14 route audit: candidates never flown

Audit of the ledger and both research swarms. Nothing below is a device
result; each is `OPEN [I]` until flown. Order = value per flight.

1. **Busy-core halt + EDITR (lane 3 C1).** Both swarm summaries rank it the
   best remaining experiment and `a10-krw halt-live` already exists, but it
   has no receipt: the only attempt (2026-11-27, 15.11 case c) ended "phone
   died, log not read". Every measured EDITR refusal is from a reset-derived
   state (L: `EDSCR.ERR`; CWRR catch: L2C PIO error). The "do not reopen"
   list covers those states only. If a normally running, already-locked core
   accepts ITR, the route is complete without any pre-lock window: inject
   `msr sctlr_el1` (M=0), set DLR, restart; with the MMU off KTRR does not
   check fetches (the reset path runs `__LAST` that way).
   If it returns `ERR` again, read CPU0 `ESR_EL1`/`FAR_EL1` afterwards: an
   instruction executed in Debug state that takes an exception records its
   syndrome, which says why the A10 refuses (never measured).
2. **32 MiB L2 block across `ctrr_end` (new mechanism).** All gateway flights
   used a 16 KiB L3 leaf wholly outside the CPU range. `ctrr_end + 1` is not
   32 MiB aligned, and `__LAST.__pinst` (`+0x18 msr sctlr_el1, x0; ret`) sits
   at `ctrr_end + 1 + 0x4000`. One private TTBR0 block descriptor (identity
   VA = PA, block base `pinst_pa & ~0x1ffffff`) therefore covers in-range
   `__TEXT_EXEC` and pinst in one TLB entry. If the A10 evaluates the KTRR
   execute bit once per TLB entry (at fill, or from the block base PA), then:
   fetch one in-range gadget through the block, branch to `pinst+0x18` with
   `x0` = SCTLR (M=0) and `x30` = m1n1 PA. Same gateway chain, one descriptor
   delta; failure is the known `ESR 0x8600000f` panic. Fly both orders
   (in-range touch first; direct). Variant: L3 leaves with the contiguous
   hint (bit 52) across the same boundary.
3. **PMP / AOP / SmartIO same-value store into AMCC-protected DRAM.** Only
   the GFX port was measured (mode 54). The firewall audit rated the IOP
   ports 15–25 % combined and named `__LAST+0x100` as the harmless target;
   all three vehicles are now proven, the test was never flown. A pass makes
   `ctrr_begin = 0` (reset vector skips the KTRR lock) or the vector patch.
4. **AMCC registers other than range/lock (RE first, no flight).** Only the
   error block and `+0x7e4..+0x7ec` were audited. Not looked at: the
   `cache-status` register XNU checks once at lockdown (M$ enable), and the
   DRAM address-decode registers iBoot programs. Question for the iBoot
   18A8395 project: are they writable after `+0x7ec` is set? A live decode
   change would put attacker cells behind in-range addresses.
5. **DVFS fault injection on the reset vector's lock sequence.** Recorded as
   out of scope without analysis; it is software-only here (DVFM table +
   proven PMP execution). Many reboots per success; last resort.

## Update rule

For every new flight, append the UTC/local time, artifact SHA-256, command,
receipt path, and exactly one verdict: `PROVEN`, `CLOSED`, `OPEN`, or
`INCONCLUSIVE`. Never promote a prepared build or an agent inference to a
device result.

## Flight log

### 2026-12-13 — corrected AMCC/reset-vector coverage

- State: `CLOSED [M]` for the hypothesis that the reset-vector page lies
  outside the AMCC read-only range.
- Flight token / mode: `179711847738843` / mode 1 `inventory`.
- Artifact: `build/kpp/a10-aop-trigon-test60/Trigon-A10-AOP.app` and
  `Trigon-A10-AOP.ipa`.
- Artifact binary / IPA SHA-256:
  `6584ff4e6e50df36e6a8fe803a522797c9fa46b1a2f530dd9725f6fc1c332a4e` /
  `a639c157eeefff315afeb68292d649a7f4e45f372c5da8d7ef0399df5a35a89f`.
- Receipt:
  `build/kpp/a10-aop-trigon/logs/179711847738843-inventory/Documents/a10-warm-lab-mode-1-179711847738843.log`,
  SHA-256
  `7fb44b4b3c5714f4ebad7addd1cdcd7df58ce13732326ec09fadd6347fb3786b`.
- Exact result: live `gPhysBase=0x800000000`; raw AMCC page limits
  `0x72e..0xf7a`, lock `0x1`; CPU0 event-7 IORVBAR
  `0x8037b0001`, hence vector PA `0x8037b0000` and DRAM-relative 16-KiB
  page index `0xdec`; `covered=yes`. Result 0, retained=false,
  reboot=false.
- Correction: test59 token `179711820912866` logged correct raw values but
  compared AMCC's DRAM-relative pages with a kernelcache-relative `0x4d`.
  Its derived `covered=no` field is invalid and must never be cited.

### 2026-12-13 — event-7 AMCC-destination inventory

- State: `PROVEN [M]` that the live 18A8395 event-7 command stream contains no
  explicit destination write to physical `0x2000007ec`.
- Flight token / mode: `179711786873686` / mode 1 `inventory`.
- Artifact binary / IPA SHA-256:
  `f88f1936dcb24c9f9f1b8e2969764b001cfc15dadd33e2e5d9bfab3d5e89f9d7` /
  `3fde41d8d933e14579463f61dad7a555c31854b7e32e6e60d16d281c5491b4ee`.
- Receipt:
  `build/kpp/a10-aop-trigon/logs/179711786873686-inventory/Documents/a10-warm-lab-mode-1-179711786873686.log`,
  SHA-256
  `c11df4133428e46481be88c0ecc4fa0a7c969429f10c2b3586d01a9ae2d184f2`.
- Exact result: event 7 parsed `643` commands, including the two 64-bit
  IORVBAR writes, and reported `event7 AMCC lock replay: none`. No AOP state
  was modified; result 0, retained=false, reboot=false.

### 2026-12-13 — AMCC lock before/after system sleep

- State: `CLOSED [M]` for an AMCC lock that remains open after AP wake.
- Flight token / mode: `179711789376487` / mode 50
  `trigon-system-sleep`.
- Artifact binary / IPA SHA-256: same test58 artifact as the preceding flight.
- Receipt:
  `build/kpp/a10-aop-trigon/logs/179711789376487-trigon-system-sleep/a10-warm-lab-mode-50-179711789376487.log`,
  SHA-256
  `4482fea4ab188728e7d12c6c98daa94f13f544bcf786e17dac58119c75cae7fa`.
- Exact result: `amcc_lock=0x1->0x1 bit0=1->1`, sleep result `0x0`.
  Source sandbox, saved uid, task flags, csflags and entitlement dictionary
  entry restored exactly; active sandbox remained zero; no reboot or panic.
- Scope: this measures the register before sleep and once the AP resumes. It
  cannot exclude an earlier transient clear before AP execution becomes
  possible.

### 2026-12-12 16:31 CET — corrected TLBI artifact, device not flown

- State: `OPEN` (built, no device result).
- Artifact: `build/kpp/iphone7/a10-krw.rop0-gateway-flight`.
- SHA-256: `76a66b779d1cbcf230bab7c4c1ae2774a1e6488e97971df4f0708f6f7dcb9fdc`.
- Offline checks: `scripts/kpp/a10-cpu0-rop-verify.py` PASS;
  `scripts/kpp/build-a10-cpu0-gateway-flight.sh` PASS; emitted private-page
  instruction sequence matched all 11 expected words exactly.
- Device: USB present, iPhone9,3 on 14.1/18A8395; SSH reset by peer, so the
  Taurine/libkernrw environment was not active. No device write or flight.

### 2026-12-12 16:40 CET — TTBR0/TLBI gateway, guessed leaf permissions

- State: `OPEN`.
- Command: `scripts/kpp/flight-a10-cpu0-gateway.sh`.
- SHA-256: `d4a9050395fe60194bcc86c23a9f02faee92bd2b20e4f1b10b045a1e48e4c0ab`.
- Durable log: `/var/root/a10-ops.log`; last line installed leaf
  `0x040000081ff94e83` for gateway VA `0x1026f1000`.
- Panic: `build/kpp/a10-rop0-gateway/crashreports/20261212T154034Z/panic-full-2026-12-12-164014.000.ips`.
- Receipt: CPU0 at `PC=LR=0x1026f1000`, `ESR=0x8600000f`,
  `FAR=0x1026f1000`; entry/final cookie constants were present in staged
  registers but the first instruction never executed.
- Verdict: the saved-context ROP, private TTBR0 install and protected TLBI
  sequence reached the private-page fetch. The guessed leaf remained
  instruction-denied. Later decisive evidence classifies this as KTRR's
  physical-fetch rule, not a leaf-only failure.

### 2026-12-12 16:45 CET — live-XNU executable leaf permissions

- State: `OPEN`.
- Command: `scripts/kpp/flight-a10-cpu0-gateway.sh`.
- SHA-256: `5b32a4aca922aa78ce2d040afe5a4a8cf30559168e5ec23ce2cd19b90aff3ea8`.
- Durable log: `/var/root/a10-ops.log`; gateway leaf changed from
  `0x046000087a700e43` to `0x044000087a700e83`, copying AP/PXN/UXN from live
  XNU executable leaf `0x0050000804110e83`.
- Panic: `build/kpp/a10-rop0-gateway/crashreports/20261212T154617Z/panic-full-2026-12-12-164536.000.ips`.
- Receipt: CPU0 at `PC=LR=0x1040f9000`, `ESR=0x8600000f`,
  `FAR=0x1040f9000`; fault geometry is identical to the preceding flight.
- Verdict: the leaf permission tuple alone is not the missing condition. The
  next flight measured hierarchical `PXNTable` and ruled it out.

### 2026-12-12 16:48 CET — hierarchical-PXN artifact, device not flown

- State: `OPEN` (built, no device result).
- SHA-256: `c8d35a2fb9a541e23392b9fb4461baecd2e51c3a400354507b56ab05b12b8068`.
- Offline checks: `scripts/kpp/a10-cpu0-rop-verify.py` PASS;
  `scripts/kpp/build-a10-cpu0-gateway-flight.sh` PASS.
- Delta: clear `PXNTable` on only the gateway's L1/L2 parent descriptors,
  preserve every other table bit, use the measured XNU executable leaf tuple,
  and restore all three original descriptors after a successful return.

### 2026-12-12 approximately 16:50 CET — two clean CPU0-catch misses

- State: `INCONCLUSIVE`.
- Command: `scripts/kpp/flight-a10-cpu0-gateway.sh`, twice.
- SHA-256: `c8d35a2fb9a541e23392b9fb4461baecd2e51c3a400354507b56ab05b12b8068`.
- Receipt: both runs returned `STAGE_RC=1` before descriptor mutation; no
  panic and no reset.
- Verdict: ordinary catch-race misses. They say nothing about execution and
  made no page-table change.

### 2026-12-12 17:07 CET — parent PXN ruled out; post-lock DRAM execution closed

- State: `CLOSED` (post-lock private-DRAM execution).
- Command: `scripts/kpp/flight-a10-cpu0-gateway.sh`.
- SHA-256: `5e520f27259deac244a8bd16f6ef53b0169191f467d31045d197c41d303730c4`.
- Durable log: `/var/root/a10-ops.log`; it recorded L1 `0x873d20003`
  (`PXNTable=0`), L2 `0x84592c003` (`PXNTable=0`), and leaf
  `0x046000081c1d4e43 -> 0x044000081c1d4e83`, with permissions copied from
  live XNU executable leaf `0x00400008049f8e83`.
- Panic: `build/kpp/a10-rop0-gateway/crashreports/20261212T160855Z/panic-full-2026-12-12-170730.000.ips`.
- Receipt: CPU0 at `PC=LR=0x1025f9000`, `ESR=0x8600000f`,
  `FAR=0x1025f9000`; the first gateway instruction did not execute.
- Verdict: TTBR0 installation, TLBI, branch control, executable leaf and both
  parent execute permissions were correct. A10 KTRR still denied the physical
  instruction fetch because the gateway page is outside its locked executable
  range. Stop all PTE/APRR/PXN variants; move the handoff before KTRR relocks.

### 2026-12-12 17:35 CET — first P0 flight measured reset TTBR0 geometry

- State: `INCONCLUSIVE` for IORVBAR timing; `PROVEN` P0 executed.
- Original payload SHA-256: `48755a64e4665b0e6b26cab17e61cca9c243afd406aa9ee7e879567280b54def`.
- Command: modes 38 → 50 → 39.
- Receipt: `build/kpp/a10-aop-trigon/logs/179709331252184-pmp-p0-iorvbar-check/Documents/a10-warm-lab-mode-39-179709331252184.log`.
- Result: `count=1`, `status=0xe4`, `ttbr0=0x15f80`,
  `ttbcr=0x80800307`; the modeled normal-resume root `0x1f8f80` was wrong at
  P0. No IORVBAR transaction occurred and the temporary PTE was exactly zero.

### 2026-12-12 17:56 CET — earliest P0 IORVBAR already locked

- State: `CLOSED` (PMP-at-P0 as an IORVBAR writer).
- Corrected payload SHA-256: `f1e13d4ae7d6fd2a3810972a8b3d6de98576df5204c60430a817c884633b0920`.
- Signed IPA SHA-256: `d968b2788ddf111bb664496dfdab1ad1ff85439b7e83059c03a0c70ab7bdf5d9`.
- Commands: mode 38 ARM, mode 50 Trigon/libkrw system sleep, mode 39 CHECK,
  mode 40 ROLLBACK.
- Boot identity: `1797094482.938293`.
- Receipt: `build/kpp/a10-aop-trigon/logs/179709457575790-pmp-p0-iorvbar-check/Documents/a10-warm-lab-mode-39-179709457575790.log`.
- Measured state: `count=1`, `status=0x13`, `ttbr0=0x15f80`,
  `ttbcr=0x80800307`, `root[8]=0x15403`, `child=0x1015000`,
  `value=0x033e8001`, lock bit `1`, `timing=already-locked`, old/live PTE
  both zero.
- Rollback: `build/kpp/a10-aop-trigon/logs/179709459276029-pmp-p0-iorvbar-rollback/Documents/a10-warm-lab-mode-40-179709459276029.log`;
  seed, vector, PTE, state, cave and immutable firmware prefix restored exactly.
- Verdict: the P0 controller is real and executes earlier than normal PMP
  resume, but CPU0 IORVBAR is already locked by then. Move earlier than this
  retained dispatch or target a different pre-lock reset-vector input.

### 2026-12-12 19:28 CET — Fender hook executed but corrupted live BSS

- State: `OPEN` (GFX requester confirmed; clean cookie still pending).
- Flight token / command: `179710010077341` / mode 51
  `gfx-cache-cookie`.
- Flown binary SHA-256:
  `726903ccba2f628835948ac7554c5ac0952c1afcbc9d07acf47e7b9624fe1ad2`;
  IPA SHA-256:
  `c4d7859d9668113686bd67e56a7639caf1c31729f127f95f90a7d32df9ec6ac9`.
- Panic:
  `build/kpp/a10-gfx/crashreports/179710010077341-retry/panic-full-2026-12-12-192844.000.ips`,
  SHA-256
  `5749399a2904cad0cd6d19a8648538ebb83dab0df424c258a0fcb9e45047b636`.
- Receipt: RTBuddy received malformed management message
  `0x0003172400000000`; `0x31724` is a Fender firmware address, not the
  requested cookie. This is a new post-poison firmware behavior, not the old
  PMU timeout, a userspace crash, or immediate AMCC/KTRR rejection.
- Verdict: cache poisoning reached and changed Fender execution. The proof
  stub was invalid because VA `0x40000` is live Fender BSS/mailbox state and
  its banked-context handling was unsafe. Never reinterpret this as a flight
  that did not run, and never rerun that artifact.

### 2026-12-12 19:51 CET — private PTE correction reached poison then GFX NMI

- State: `OPEN` (mapped-padding correction required).
- Flight token / command: `179710147243622` / mode 51
  `gfx-cache-cookie`.
- Flown binary SHA-256:
  `a05cd9b3c00d6ff54672a728732af83442c8960cb1ee27e381151a833aa67a80`;
  IPA SHA-256:
  `603b353e0cbf1b26cbfb9e99a62864349a8ccf3f96b8dc91651e75bf323ecef1`.
- Durable journal:
  `build/kpp/a10-gfx/flights/179710147243622/Documents/a10-warm-lab-mode-51-179710147243622.log`,
  SHA-256
  `9e6808c80579c2c40728fcdf3fff6aeebba100fb390a14080330a9b69cacc2c8`.
  It records `preflight-exact`, `alias-mapped`, `metal-wake-start`,
  `metal-wake-done`, `private-pte-installed`, then `poison-start`.
- Panic:
  `build/kpp/a10-gfx/crashreports/179710147243622/panic-full-2026-12-12-195153.000.ips`,
  SHA-256
  `b38dc71cc2e6ce1d4561b89595bde231c91c581cddfdf36d8ec3a5807ef95d01`.
  Panic class: `GFX NMI: GFXEndpoint2: send ... error=0xe00002db`,
  `_iopStatus=0x8001`; the prior malformed `0x31724` mailbox message is absent.
- Verdict: the corrected flight definitely ran and removed the BSS/mailbox
  corruption, but Fender wedged before the cookie. The unproven element is the
  AP-only PTE at VA `0x87000`: unlike Momentarius, it was not itself maintained
  through the writeback alias and may have been invisible to Fender's cached
  table walker. Current next build removes the PTE completely and targets
  mapped zero padding at VA `0x86fc0`, beyond runtime end `0x86298`.

### 2026-12-12 20:09 CET — mapped-padding artifact launch, no mode journal

- State: `INCONCLUSIVE` (the mapped-padding mode was not proven to start).
- Flight token / command: `179710256457884` / mode 51
  `gfx-cache-cookie`.
- Flown binary SHA-256:
  `719ff4faeabda8f4dea7ed4c77e78feae232c4cd07ff3bb1654f3edb9d832ed4`;
  IPA SHA-256:
  `4fbaf67c380b8bd5e05e064e66fdf1300387347a9c84d4a823c6601a44ce7002`.
- Source delta: no temporary PTE and no banked stack access; stackless ARM
  stub targets mapped zero padding VA `0x86fc0`, after 500 ms of writeback
  poisoning and exactly one normal Metal wake.
- Missing receipt: neither
  `a10-autorun-launch-179710256457884.plist` nor
  `a10-warm-lab-mode-51-179710256457884.log` exists in the app container.
  Therefore this flight did not prove `preflight-exact`, alias creation,
  `poison-start`, Metal wake, or stub execution.
- Panic:
  `build/kpp/a10-gfx/crashreports/179710256457884/panic-full-2026-12-12-201000.000.ips`,
  SHA-256
  `f406eaa99a8ebe75577473d68e29abbf547160cfafb03f6079b54de0ef9096af`.
  Panic class: `Failed to stop GFX FW for GPU recovery`, from `kernel_task`.
- Verdict: the device rebooted after the host launch request, but the absence
  of the fsynced launch receipt and first stage journal means the panic cannot
  be attributed to the mapped-padding proof. Classify only as an already-bad
  or concurrently-failing GFX state until a plain app launch on the fresh boot
  stays stable and a retry emits the token-bound stage journal.

### 2026-12-12 20:14 CET — mapped padding proved; Fender wedged at Metal wake

- State: `OPEN` (mapped padding is valid; firmware-side DCCMVAC removed next).
- Flight token / command: `179710285958621` / mode 51
  `gfx-cache-cookie`, after a plain Trigon launch remained stable as pid 308.
- Flown artifact: same binary/IPA as the 20:09 inconclusive launch:
  `719ff4faeabda8f4dea7ed4c77e78feae232c4cd07ff3bb1654f3edb9d832ed4` /
  `4fbaf67c380b8bd5e05e064e66fdf1300387347a9c84d4a823c6601a44ce7002`.
- Durable journal:
  `build/kpp/a10-gfx/flights/179710285958621/Documents/Documents/a10-warm-lab-mode-51-179710285958621.log`,
  SHA-256
  `f917364477da1deb7bfc9dc9d059f9347f920bef8f54890c521b2871fc9a976e`.
  Exact stages: `preflight-exact`, `alias-mapped`,
  `mapped-padding-validated`, `poison-start`, `metal-wake-start`; no
  `metal-wake-done` and no `cookie-landed`.
- Launch receipt:
  `build/kpp/a10-gfx/flights/179710285958621/Documents/Documents/a10-autorun-launch-179710285958621.plist`,
  SHA-256
  `9fe0b39551dd8b3ad31c058515a6f06574fb5fe97b3a81c91529274ba42d0410`,
  boot ID `1797102592.108337`.
- Panic:
  `build/kpp/a10-gfx/crashreports/179710285958621/panic-full-2026-12-12-201452.000.ips`,
  SHA-256
  `bf606d23606d14af86f785b656ca96803f814fa7dd8a50578b4fdc6d5ade1ee2`.
  Panic class: `Failed to stop GFX FW for GPU recovery`; the IOGPU submission
  thread was running and the Metal command never returned.
- Verdict: the no-new-PTE mapped-padding design entered its poison loop and
  reached the controlled wake, so the former AP-only PTE is no longer the
  failing element. Comparison with local Momentarius source found a concrete
  extra instruction in our firmware shell: `DCCMVAC` plus barriers after the
  store. Momentarius performs only its store, replays the displaced MRS/MRC,
  and returns. The next build removes Fender-side cache maintenance and uses
  exactly `STR -> displaced MRC -> branch` after materializing the address and
  cookie.

### 2026-12-12 20:20 CET — no-DCCMVAC shell still wedges before explicit wake

- State: `OPEN` (the unsafe element is the poisoned hook/cave, not the new
  translation or Fender-side cache maintenance).
- Flight token / command: `179710321963866` / mode 51
  `gfx-cache-cookie`.
- Flown binary SHA-256:
  `d275447dc8a0ad9dbfe21d8fe01a54f74ae0ec9051006b0b0d8a24d5e2fa3da7`;
  IPA SHA-256:
  `a08debd16fb43141cb1ab375ab03b827cc0fc4995ffb5337b6d2150f412824e6`.
- Durable journal:
  `build/kpp/a10-gfx/flights/179710321963866/Documents/Documents/a10-warm-lab-mode-51-179710321963866.log`,
  SHA-256
  `12b43b9c4267f1d9cbc4bef3dcbdb35c7c926705d4a49b2580b8f7b3ebcb003d`.
  Exact stages: `preflight-exact`, `alias-mapped`,
  `mapped-padding-validated`, `poison-start`; no `metal-wake-start` and no
  cookie. This means ordinary concurrent GPU activity entered the poisoned
  firmware before the test's scheduled 500 ms Metal trigger.
- Launch receipt:
  `build/kpp/a10-gfx/flights/179710321963866/Documents/Documents/a10-autorun-launch-179710321963866.plist`,
  SHA-256
  `85e34b7c036bfb3763f166a415a799da0054e954e8cab300e082c548e7f6cc05`,
  boot ID `1797102885.200439`.
- Panic:
  `build/kpp/a10-gfx/crashreports/179710321963866/panic-full-2026-12-12-202100.000.ips`,
  SHA-256
  `b27cbd0a691756f012b47ffee8849af5690cf7e94b34c8fc433bbdaad4da7f22`.
  Panic class: `GFX NMI`, `_iopStatus=0x8001`, panicked task `Trigon`;
  no malformed management message and no cookie.
- Verdict: removing `DCCMVAC` did not make the hook safe. Because the panic
  preceded the explicit Metal wake, the next change must be based on the
  Linux driver's exact Fender reset/power/cache/entry model and must first use
  a replay-only hook rung before attempting any firmware store.

### 2026-12-12 20:39 CET — Linux-driver model replaces the hook with one data literal

- State: `BUILT, NOT FLOWN`; this supersedes the proposed replay-only hook.
- Linux source evidence:
  `build/orchard-pr2/cs/touchid-iossafe/drivers/gpu/drm/imagination/pvr_apple_t8010.c`.
  The T8010 driver keeps the GFX firmware window in coherent DRAM, documents
  that Fender writes into its own image, and implements a recovery restart as
  `stop -> restore_image -> program both window copies -> FENDER_RUN -> RTKit
  boot/endpoints -> Fender power-on`. `restore_image()` zeroes the runtime
  window and copies the pristine firmware image before every new boot.
- Consequence: patching a running Fender and waiting for arbitrary traffic was
  the wrong synchronization model. The writeback line must be republished
  continuously across the framebuffer power/reset edge, as Momentarius does.
- New proof target: the existing Fender context-save code at
  `0x149c..0x14a4` loads a 32-bit destination and value from adjacent literal
  words at `0x15cc` and `0x15c8`, then performs its own `STR`. The exact live
  aligned pair is `0x00057290000014c8`: value `0x14c8`, destination `0x57290`.
  Ghidra xrefs on the exact live Fender image confirm those two reads and the
  store. The following independent store and all control flow remain intact.
- New poison: atomically republish only that aligned 64-bit pair as
  `0x00086fc047584631`, making Fender's existing store write cookie `GXF1`
  to mapped zero padding VA/window offset `0x86fc0`. There is no instruction
  patch, branch, cave, temporary PTE, stack access, register clobber, or
  firmware-side cache-maintenance instruction.
- Ordering: one second of continuous volatile writeback stores, with no
  per-store barrier, overlaps Momentarius's exact IOMobileFramebuffer sequence
  (`POWER_CHANGE 0`, `START_SWAP`, then `POWER_CHANGE 2`, invert/cancel/invert).
  Restoration republishes the original pair and verifies the literal, mapped
  PTE, next unmapped PTE, and cookie backing exactly.
- Signed artifact: binary SHA-256
  `31c1d757d1af8568f4ea9ed7b3da3dc3ab054808b837768498d87a9ae9358494`;
  IPA SHA-256
  `dd5919e692dc34cf7e5fc6476b1768fbdba22c65dcd410b2027939a1a063d31a`.
  Both offline verifiers pass. Do not attribute any device result to this
  artifact until a token-bound mode-51 journal names a new flight.

### 2026-12-12 20:40 CET — data-only Fender store passed without a GPU reset

- State: `PROVEN` for a Fender-executed 32-bit store within its mapped firmware
  VA/window; arbitrary system-PA and KTRR writes remain `UNPROVEN`.
- Flight token / command: `179710445631526` / mode 51
  `gfx-cache-cookie`.
- Flown binary / IPA SHA-256:
  `31c1d757d1af8568f4ea9ed7b3da3dc3ab054808b837768498d87a9ae9358494` /
  `dd5919e692dc34cf7e5fc6476b1768fbdba22c65dcd410b2027939a1a063d31a`.
- Durable journal:
  `build/kpp/a10-aop-trigon/logs/179710445631526-gfx-cache-cookie/Documents/a10-warm-lab-mode-51-179710445631526.log`,
  SHA-256
  `9933f21c393a1a4ab09dc62a390b906768dd28379f50b3f814327865a41f0bf2`.
  Exact stages: `preflight-exact`, `alias-mapped`,
  `literal-pair-validated`, `mapped-padding-validated`, `poison-start`,
  `cookie-landed`, `restore-exact`.
- Result receipt:
  `build/kpp/a10-aop-trigon/logs/179710445631526-gfx-cache-cookie/Documents/a10-aop-result-179710445631526.plist`,
  SHA-256
  `54f28064d19a4a00f794e1d65e583e282edf4fd1c4186115641516d8f81015e1`.
  It records result 0, `reboot=false`, `retained=false`, journal `none`, boot
  ID `1797103251.408316`.
- Measured execution: live window `0x80b954000`, original literal pair
  `0x00057290000014c8`, poison `0x00086fc047584631`, observed cookie
  `0x47584631`. The exact literal, PTE `0x0060000000086403`, next PTE zero,
  and cookie backing zero were all restored.
- Important timing result: `writes=31535104`, `iomfb_attempted=0`. The cookie
  landed before the trigger thread's one-second delay, so ordinary Fender
  context-save activity executed the existing store. The framebuffer power
  transition was not needed and did not run.
- Verdict: the old failures were caused by the branch/cave payload, not by an
  inability to poison A10 Fender cache lines. A one-cache-line, data-only
  literal substitution is reliable and non-destructive on this flight. This
  is not yet a KTRR bypass: the proved destination is inside the firmware
  window. The next rung must determine whether Fender can modify and consume
  its own page-table entry and, separately, whether its output address can
  escape the programmed firmware window to a chosen system PA/requester.

### 2026-12-12 21:17 CET — mode 52 cleanly rejects an ordinary Fender store to its PTE

- State: `CLEAN NEGATIVE`; no reboot, retained state, valid transient PTE, or
  KTRR access occurred. Preserve mode 52 as evidence; do not reinterpret the
  earlier pre-install autorun refusals as device flights.
- The first four launch attempts ran the previously installed mode-51 binary
  and displayed `AUTORUN REFUSED — invalid mode 52`; they never invoked
  Trigon or any GFX write. Root cause: the runner launches but does not install
  the newly built app. The mode-52 build was then explicitly installed.
- Real flight token: `179710664964156`, boot ID `1797103251.408316`.
  Result `60` (`ETIMEDOUT`), `reboot=false`, `retained=false`, journal `none`.
- Durable log:
  `build/kpp/a10-aop-trigon/logs/179710664964156-gfx-dram-cookie/Documents/a10-warm-lab-mode-52-179710664964156.log`,
  SHA-256 `241fc7deab5b99e9d12bc64d82f10e4a7a086a44c18bf04b043610d28060a4c8`.
  Result receipt SHA-256:
  `eecd3daef1064bf4e729d70a48bba07141d47dd9889035fec4682de2cfddb55a`.
- The fresh wired 16 KiB page resolved successfully at PA `0x83fb20000`
  (kernel alias `0xfffffff08bb20000`). The intended Fender 4 KiB leaf was
  `0x00600083fb20403` in zero slot `+0x32438` for VA `0x87000`.
- Exact stages: `mode52-entered`, `scratch-wired`, `scratch-resolved`,
  `dram-preflight`, `pte-high-start`, `restore-exact`. Fender never published
  even the high 32-bit descriptor word at table VA `0x3243c`; therefore the
  low word, cookie store, and teardown stores were never attempted.
- Cleanup was exact: literal pair `0x00057290000014c8`, PTE zero, scratch word
  zero. This disproves only using the existing context-save `STR` through the
  table's normal mapped VA. It does not disprove Momentarius cache poisoning
  of the PTE line itself. The next rung must put the PTE cacheline in the
  writeback-poison loop concurrently with the literal pair, matching
  Momentarius's actual methodology.

### 2026-12-12 21:26 CET — dual-cache poison writes arbitrary ordinary DRAM

- State: `PROVEN` for a Fender/GFX-requester 32-bit write to a chosen ordinary
  system-DRAM PA outside the firmware window. KTRR/AMCC acceptance remains the
  next discriminator.
- Successful flight token: `179710719273996`, mode 53 `gfx-dual-cache`, boot
  ID `1797103251.408316`. Result 0, `reboot=false`, `retained=false`, journal
  `none`.
- Flown binary / IPA SHA-256:
  `868ac267e9651edb5a3d5113088e5c954c381c3638b3e2692bc08c46321f4b5f` /
  `a3c3d2185db2005a264039d30fcf8871ecd70b38f3223545440b0d978531d851`.
- Durable log:
  `build/kpp/a10-aop-trigon/logs/179710719273996-gfx-dual-cache/Documents/a10-warm-lab-mode-53-179710719273996.log`,
  SHA-256 `b47ce98541d14760072901e68ec24dfdaa54905269371302bf1225a91bc1d0ab`.
  Result receipt SHA-256:
  `2ea29a58c785b561c4fe9207cdd36d6daae33391ff69c9e209235f8b26fd7bcf`.
- Scratch page: user VA `0x105230000`, PA `0x87b684000`, kernel alias
  `0xfffffff0c7684000`. Fender leaf in zero slot `+0x32438` was
  `0x00600087b684403`, mapping unused VA `0x87000` to that PA.
- Exact stages: `mode53-entered`, `dual-alias-mapped`, `pte-poison-start`,
  `pte-poison-published`, `dual-poison-start`, `dram-cookie-landed`,
  `restore-exact`.
- Measured publication: 28,105,728 PTE-line stores and 28,104,704
  literal-pair stores. The cookie landed before the one-second framebuffer
  trigger (`iomfb_attempted=0`), so the freshly published PTE was consumed by
  ordinary Fender context-save activity without a reset/power cycle.
- Cleanup was exact: literal pair `0x00057290000014c8`, PTE zero, scratch word
  zero. This is the general requester bridge missing from mode 51. The next
  flight should replace only the PTE PA and destination offset with a
  reversible non-executed word inside the AMCC/KTRR locked range, restoring
  through the same Fender store if the marker lands.

### 2026-12-12 21:36 CET — AMCC rejects the exact GFX locked-range store

- State: `CLOSED [M]` for using Momentarius-style Fender cache poisoning to
  write the A10 AMCC/KTRR range. The ordinary-DRAM requester primitive remains
  `PROVEN`; only the protected destination is rejected.
- Flight token / mode: `179710774079614` / mode 54 `gfx-amcc-cookie`.
- Flown binary / IPA SHA-256:
  `dbdac464975814c1b6ada5fa519d1f5484d6745be9a91c3266d6b6e91191c5fb` /
  `1f6e4376c7666278608548c3dc20175b445c4b88c008e3a51d2f263ed1ac5e5e`.
  The new build was explicitly installed before launch.
- The mode-54 delta from successful mode 53 was only the leaf destination:
  unused Fender VA `0x87100` mapped the word at unslid
  `0xfffffff007770100` (`__LAST+0x100`). This is zero padding after the
  0x40-byte `__pinst` section, not live code. The function refuses to issue
  the store unless `lockdown_done==1`, the target reads zero, the live
  `rorgn_begin/end` contain it, and the unused Fender PTE starts zero.
- The phone immediately panicked and rebooted. Panic:
  `build/kpp/a10-aop-trigon/logs/179710774079614-gfx-amcc-cookie/crashreports/panic-full-2026-12-12-213604.000.ips`,
  SHA-256
  `d5a7be6e62e6f600181f1b45521f21b3ee69bb5f8028cb87a0ae59ef1c6ac6ac`.
- Exact panic class: `AMCC Error! AMCC_IRERRDBG_INTSTS=0x1800000`; panicked
  task `pid 1042: Trigon`. `MCCAFERRLOG[0]=0x04a14100` is the low physical
  address of the intended target PA `0x804a14100` (this boot's physical
  kernel base `0x8042a8000` plus offset `0x76c100`). This address match makes
  the attribution exact rather than merely temporal.
- No result receipt or mode-54 Documents log survived the controller panic.
  The panic record is the terminal receipt. There was no landed marker to
  restore; AMCC rejected the transaction at the protected boundary.
- Verdict: the Momentarius methodology is correctly implemented and proves a
  powerful arbitrary ordinary-DRAM GFX-requester store on A10, but it does not
  bypass AMCC. The warm-entry program must use that requester only for
  writable data/control preparation, or find a different pre-lock control
  point; it cannot patch `__pinst`, protected text, or locked reset data.

### 2026-12-12 23:16 CET — cached Fender debug mapping reached L2 with wrong width

- State: `INCONCLUSIVE` for debug-requester acceptance; `PROVEN` that Fender
  issued a transaction at the CPU0 debug page.
- Flight token / mode: `17971137476795` / mode 55 `gfx-editr-nop`.
- Flown binary / IPA SHA-256:
  `d40fd8f237b3f19a7941b6ff5815e7466a2eeb52b05e3523c345ed003449b3a8` /
  `75ca0fca35753adba17e70c7fae1bb966382ee00175b43eb20113d1ceca93b43`.
- Panic:
  `build/kpp/a10-aop-trigon/logs/17971137476795-gfx-editr-nop/crashreports/panic-full-2026-12-12-231611.000.ips`,
  SHA-256
  `e45b6dc8fd4c1a251bd48b6a018f7bd20b8a05db73887293b5588a16a3938e0a`.
- Panic record: `addr=0x202210080`, `cmd=0xc`, `INF=0x2490f`, `bad size`
  from snoop. The copied live PTE used Fender AttrIdx2, which its boot MAIR0
  (`0x4ff404ff`) defines as cached Normal memory, so the 32-bit store reached
  L2 as a 16-byte cache writeback. This was a descriptor-memory-type error,
  not an EDITR verdict.

### 2026-12-12 23:35 CET — correct Device PIO proves GFX debug aperture is blocked

- State: `CLOSED [M]` for GFX/Fender as an alternate CPU0 EDITR requester.
- Flight token / mode: `179711489623283` / mode 55 `gfx-editr-nop`.
- Flown binary / IPA SHA-256:
  `1c4ffe518c99cddf7b9220de29c996298ff2e3da10dbd0812ab8ca40b5b027f5` /
  `ad79397e53b47bfa417f56cf64e1c8763d472374903e95bd5d5a3e84713cf8fa`.
- Delta: the temporary Fender leaf preserved all live descriptor bits but
  changed AttrIdx2 to AttrIdx1, which Fender's exact MAIR0 defines as
  Device-nGnRE. The native context-save receipt constant was also corrected
  from unrelated restore magic `0xbaadf1ac` to the actual second-store value
  `0xcafe4b0b`.
- Panic terminal receipt:
  `build/kpp/a10-aop-trigon/logs/179711489623283-gfx-editr-nop/crashreports/panic-base-2026-12-12-233519.ips`,
  SHA-256
  `7eb8d9152a17a6361b935ff8ebd7159e8b68e0380dd8a549dd47152d2925a504`.
- Exact record: `addr=0x202210084`, `cmd=0x8`, `INF=0x4903`, byte mask
  `0x3`, `L2C PIO error (addr map hole/size mis-match) from snoop`; panicked
  task `pid 377: Trigon`. This confirms the correction generated the intended
  aligned 32-bit Device PIO write to EDITR.
- Verdict: Fender can write ordinary DRAM and issue MMIO transactions, but
  the CPU-debug aperture rejects its requester class at the L2/fabric map.
  The store never reached EDITR, so no ROP/DLR chain can be built on this
  requester. Do not retry other instructions, widths, or adjacent debug
  registers through Fender; the remaining warm-entry work needs a different
  pre-lock control point or requester identity.

### 2026-12-13 11:58 CET — SmartIO live wrapper/remap/mailbox passed

- State: `PROVEN [M]` for the live AppleA7IOPV2 controller geometry; foreign
  MMIO from the SmartIO requester remains `OPEN`.
- Flight token / mode: `179715952234760` / mode 56 `sio-inventory`.
- Flown artifact: `build/kpp/a10-aop-trigon-test68/Trigon-A10-AOP.app` and
  `Trigon-A10-AOP.ipa`; binary / IPA SHA-256
  `0bb8d3bdb47c3e37dddb652ade1f767bcb22e490e5681e8edf6460485c8eb694` /
  `436bbc3885fab97c2acfb77bac44b91f918679c4c716ac993cf130222b1a9569`.
  The artifact was explicitly installed before launch.
- Receipt:
  `build/kpp/a10-aop-trigon/logs/179715952234760-sio-inventory/Documents/a10-warm-lab-mode-56-179715952234760.log`.
  Result `0`, retained `false`, reboot `false`.
- Live reads: wrapper `0x20ae00000`, remap-enable `0x1`, CPU control `0x10`
  (`RUN=1`), AP backing PA `0x803fe2000`, IOP base `0`, size `0x88000`,
  TX status `0x2cc01`, RX status `0x2aa01`.
- The first implementation incorrectly required `size >= 0x88060`; iOS's
  exact mapping is page-truncated to `0x88000`, matching the Linux driver's
  existing comment. A later AP read of the active backing PA stalled after
  durable stage 4, so the final inventory intentionally stops at the wrapper
  and mailbox. This does not classify the firmware requester's own MMIO path.
- Verdict: SmartIO is alive and its exact mapping is known while iOS is awake.
  The next flight is one firmware-originated read of AOP wrapper identity
  `0x210800008`; no SmartIO write or CPU-private target is authorized yet.

### 2026-12-13 12:45 CET — mode 57 preflights exposed a stop-before-publish deadlock

- State: `HARNESS FAILURE`, not a requester/fabric verdict. No mode-57 flight
  has yet executed the AOP-wrapper load.
- First token `179716197284283`: result `100` (`EPROTO`), no reboot. The live
  remap starts at `0x803fe2000`, which is 4 KiB aligned and biased `0x2000`
  within an iOS 16 KiB page. The first implementation incorrectly required
  16 KiB alignment and refused before mapping or writing anything. Durable
  log: `build/kpp/a10-aop-trigon/logs/179716197284283-sio-identity/Documents/a10-warm-lab-mode-57-179716197284283.log`.
- Second token `179716206186809`: the biased five-page alias correction passed
  `aliases-mapped`, `exact-image-validated`, and `core-stopped`. It then hung
  in the first `sys_dcache_flush` used to publish the dormant probe while the
  SmartIO core was already stopped. No `patch-published` or `probe-started`
  receipt exists, so neither the hook nor the foreign read is evidenced.
  Durable partial log:
  `build/kpp/a10-aop-trigon/logs/179716206186809-sio-identity/manual/Documents/a10-warm-lab-mode-57-179716206186809.log`.
- A recovery launch observed the same stopped state, but the prior build still
  repeated stop-before-publish and the platform watchdog rebooted after about
  80 seconds. This is consistent with the Linux driver's ordering: SmartIO
  must be coherent/running while its image is published, and the disabled
  interval must be short.
- Corrected next artifact publishes the dormant cave and cold-init hook while
  RUN=1, pulses RUN clear/set only after publication, leaves the probe parked
  in WFI with RUN asserted, restores while coherent, then pulses once into
  pristine stock. Binary / IPA SHA-256:
  `321660fc0218071a3c6d172cd48dfab76e6bafc83dd0b2a7284856982f1ab607` /
  `3c842774db86a722abc8f6ac94c120cfdf1099be2157dc0c12e7b478c8140002`.

### 2026-12-13 — mode 57 Fender publication passed; native-SmartIO correction next

- State: `PROVEN [M]` for the combined Fender→SmartIO-backing publication;
  `OPEN` for SmartIO executing the hook and reading the AOP identity.
- Direct AP writes to the live SmartIO backing are closed as a usable
  publication path. Runs `179716206186809`, `179716285818578`,
  `179716300823292`, and `179716327454324` stalled in cache maintenance or
  raw AP alias stores under running/stopped/remap-off variants. They do not
  classify SmartIO's own requester.
- Fender can publish one SmartIO-backing word: run `179716467427443` landed
  the first of 55 words exactly. Adjacent words were hidden by stale AP alias
  visibility, so mode 57 was reduced to three requester writes: a wired
  external probe page's executable PTE high/low plus the unconditional
  cold-init hook at firmware offset `0x1b58`.
- Flights `179716550159465`, `179716572584761`, and `179716577587202`
  converged on blind Fender publication plus independent fresh observation.
  A RUN clear/set is not a T8010 SmartIO reset; the Linux DTS has no reset
  phandle. The valid lifecycle boundary is iOS S2R: AppleSmartIO sends its
  suspend opcode, the `sio_p` domain gates, and active action calls
  `AppleA7IOP::startCPU(firmware)` on wake.
- Decisive publication flight: token `179716744730538`. Immediately before
  S2R, newly created cache-inhibited aliases read all three requested words
  exactly:

  ```text
  exec PTE high PA 0x803f20804 = 0x00000008
  exec PTE low  PA 0x803f20800 = 0x120f460b
  hook          PA 0x803f13b58 = 0xfa52f0fe
  ```

  Main log:
  `build/kpp/a10-aop-trigon/logs/179716744730538-sio-identity/manual/Documents/a10-warm-lab-mode-57-179716744730538.log`.
  Nested sleep log:
  `build/kpp/a10-aop-trigon/logs/179716744730538-sio-identity/manual-sleep/Documents/a10-warm-lab-mode-57-179716744730538.log.sleep`.
  The nested sleep and credential restore passed. The app stayed suspended
  after the USB/sleep boundary, so no post-wake receipt or requester cleanup
  was written. A deliberate clean reboot discarded the transient firmware
  backing and wired page before the corrected flight.
- Exact firmware RE settles the address-space ambiguity. SmartIO maps its own
  wrapper as native PA `0x0ae00000`; therefore its AOP-wrapper target is
  native PA `0x10800000`, identity at `0x10800008`. The prior descriptor
  targeted the AP-side alias `0x210800000` and was wrong for a SmartIO-origin
  load. Correct descriptor: low `0x10800603`, high `0x00400000` (XN).
- The hook is not speculative: exact firmware init at `0x1b4e` configures the
  MMU and unconditionally executes the `BL` at `0x1b58`; word `0xfa52f0fe`
  redirects it to external VA `0x100000`. The firmware leaves `SCTLR.WXN`
  clear, so the external writable/non-XN leaf can execute and retain a
  requester-written receipt on the same page.
- Corrected artifact built and signed after the clean reboot: app binary
  SHA-256 `c66d32f76d049bd5a8638052d61695beceaf966f51df6a2965b82415e62ca9e7`,
  IPA SHA-256
  `d45c135034615c7eec8566bec176b9618a7d036912e8a9c51c0ee8fec866594d`,
  app-tree SHA-256
  `26ab42b47883dd7982ba8d418e174b810792135629af7ab2565e75158807348b`.
  It adds three post-wake fresh backing reads and a cache-inhibited receipt
  alias. Receipt stages mean: 1 hook entered; 2 native Device mapping
  installed; 3 immediately before foreign read; 4 read completed and state
  self-restored. Exact identity remains `0x10e00000`.

### 2026-12-13 — mode 57 SmartIO identity passed; CPU-private rung isolated

- Flight `179717493319390` is the decisive requester proof. Fender published
  the 68-byte live endpoint-1 hook exactly, both mailbox requests returned
  opcode `0x65`, and SmartIO returned `0x10e00000` from native AOP-wrapper
  address `0x10800008`. USB stayed present, `CPU_RUN=1`, result code was 0,
  and neither sleep nor reboot occurred. Evidence:
  `build/kpp/a10-aop-trigon/logs/179717493319390-sio-identity/Documents/a10-warm-lab-mode-57-179717493319390.log`.
- The first CPU0-EDSCR variant grew to 72 bytes and flight
  `179717547749414` stayed at `fender-publish-start`; SmartIO never ran it.
  The cave was reduced back to the proven two-cache-line geometry.
- The initial 68-byte EDSCR variant called SmartIO's stock endpoint-1 mapper.
  Panic `7561B547-CA22-4EC9-A668-8ED06F1C1D05` proves that helper issued an
  unintended 16-byte `NCWR` at `0x202210080`; L2 rejected it as `bad size`
  before the intended 32-bit EDSCR load at `0x202210088`. This does not
  classify a SmartIO 32-bit CPU-private read.
- A separate AP-side `physread32(0x202210088)` baseline was removed: it could
  reboot before the first Mode-57 stage and did not test SmartIO. The direct
  requester receipt no longer depends on any AP baseline read.
- The intermediate artifact used a 64-byte direct-PTE cave: it installs the
  endpoint-1 Device leaf at SmartIO table `0x2d000`, cleans only that ordinary
  page-table line, and then performs exactly one target transaction,
  `ldr` from mapped VA `0x03e00088`. Its disassembly is in
  `build/kpp/a10-sio-identity/disassembly.txt`.
- Flights `179717623384776`, `179717648389331`, and `17971767687025` reached
  `fender-publish-start` but missed the one-edge GPU trigger. They never
  reached the inner `fender-sio-copier-publish-start`, so they never published
  or executed the SmartIO cave and do not classify EDSCR. The regression was
  the 64-byte/16-word publication geometry; the passing identity flight used
  68 bytes/17 words.

### 2026-12-13 16:51 CET — SmartIO reaches CPU0 private debug MMIO

- State: `PROVEN [M]` for a SmartIO-requester 32-bit read from CPU0 EDSCR.
- Flight token / mode: `179717710221620` / mode 57 `sio-identity`.
- Correction: restored the proven 68-byte/17-word Fender publication geometry
  with one unreachable padding word. The functional direct-PTE probe remained
  unchanged: it installs one Device-nGnRE SmartIO leaf and issues exactly one
  target `ldr` at native PA `0x202210088`.
- Result `0`, retained `false`, reboot `false`; USB stayed present and SmartIO
  remained running (`final_control=0x10`). Receipt:
  `build/kpp/a10-aop-trigon/logs/179717710221620-sio-identity/Documents/a10-warm-lab-mode-57-179717710221620.log`.
- Exact receipt: `begin=0x314f4953`, EDSCR value `0x02013c02`. Publication was
  exact (`writes=10223360`, one Fender power cycle), both endpoint-1 requests
  ACKed with opcode `0x65`, and the SmartIO hook was left dormant after its
  one-shot execution.
- Flown probe / copier / IPA SHA-256:
  `bcc9fc899e4ca1bd036962aa4bcd46c0d86c4695040b06a72abb22c32c07fb35` /
  `91e2c8b524e5ce7d49da7dcc223e4ee106500f933b3dc7f0b612648b91286623` /
  `ba58580cfdf54eabbc7a70e621dcf15bda628f8b45eb74cfe63ef4b7a32ceb19`.
- Verdict: SmartIO is admitted to the CPU-private debug fabric, unlike Fender.
  The next rung is the identical direct-PTE 32-bit read of CPU0 IORVBAR low at
  `0x202050000`; only if that succeeds should a same-value/reversible write be
  flown. Do not alter the 68-byte/17-word publication geometry again.

### 2026-12-13 17:05 CET — SmartIO reads locked CPU0 IORVBAR

- State: `PROVEN [M]` for a SmartIO-requester 32-bit read of CPU0 IORVBAR low.
- Three initial launches (`179717732129036`, `179717742131195`, and
  `179717761834703`) rebooted before the first Mode-57 durable stage. Their
  panic strings were `hw_lock_bit(): timed out`, with backtraces through
  IOMFB/backlight power-transition paths used by the Momentarius trigger. They
  contained no L2 PIO/IORVBAR fault and therefore are harness power-edge races,
  not IORVBAR requester verdicts.
- A same-environment A/B control restored the exact EDSCR probe/copy hashes and
  passed immediately as token `179717771839362`, returning EDSCR `0x02013c02`.
  This proved the base Fender→SmartIO chain and live device state were healthy.
- The decisive IORVBAR artifact preserved the exact 68-byte/17-word geometry
  and differed from the passing EDSCR probe by only four instruction bytes:
  `adds r0,#0x80; ldr r2,[r0,#8]` became `nop; ldr r2,[r0]`; the mailbox target
  page changed from `0x202210` to `0x202050`.
- Flight token / mode: `179717794158416` / mode 57. Result `0`, retained
  `false`, reboot `false`, SmartIO `CPU_RUN=1`; publication exact and one
  Fender power cycle. Receipt:
  `build/kpp/a10-aop-trigon/logs/179717794158416-sio-identity/Documents/a10-warm-lab-mode-57-179717794158416.log`.
- Exact target/result: PA `0x202050000`, value `0x03e80001`; lock bit 0 is set.
  Probe / copier / IPA SHA-256:
  `671454ddee45e404178586afa201cdb2cf000ec01af98daf95035a8a25bec9aa` /
  `91e2c8b524e5ce7d49da7dcc223e4ee106500f933b3dc7f0b612648b91286623` /
  `52cd73174360a82f67e4339e2193bfa27fbf232d484d1da81f56a2f1a57a5ff9`.
- Verdict: SmartIO reaches both the CPU debug page and CPU0 reset-address page,
  but IORVBAR is visibly locked. The next discriminator is one same-value
  32-bit SmartIO store followed by a receipt/readback, solely to classify
  whether the fabric admits SmartIO writes to this page. Only if non-fatal
  should a lock-bit-clear/readback attempt be considered.

### 2026-12-13 17:18 CET — SmartIO IORVBAR writes are rejected by L2C PIO

- State: `CLOSED [M]` for SmartIO-requester writes to CPU0 IORVBAR.
- The flown SmartIO probe preserved the proven 68-byte/17-word Fender
  publication geometry. Its only functional delta from the passing IORVBAR
  read probe was `ldr r2,[r0]; str r2,[r0]; ldr r2,[r0]`: an exact same-value
  32-bit store to PA `0x202050000` followed by independent readback.
- Flight token / mode: `179717869824802` / mode 57. The fsynced on-device log
  survived the reset and ends at `A10-GFX-STAGE
  fender-sio-copier-publish-start`, consistent with the asynchronous fatal
  transaction occurring during the Fender edge before the publisher returned.
- The decisive panic is
  `build/kpp/a10-aop-trigon/post-reboot-evidence-179717878628544/crashreports/panic-full-2026-12-13-171843.000.ips`:
  `L2C PIO error (addr map hole/size mis-match) from snoop`,
  `addr=0x202050000`, `cmd=0x8(UNKNOWN)`. This is the exact IORVBAR target;
  there is no AMCC/KTRR address and no generic IOMFB spinlock signature.
- Durable log / panic SHA-256:
  `29cf77aabbbcb60bd98faed5cb365177909bea3d63e4d936b77f64203f310ff2` /
  `d68a8e6093856a01e3a9779fbe7a50fabce5919d949385e1dadb27c8ccf0829b`.
  Probe / copier / IPA SHA-256:
  `c3f6ba9a825a8e54ed0cf9a0dc94d257c46cfaffb3bf2c0367ba57a4ab225f70` /
  `91e2c8b524e5ce7d49da7dcc223e4ee106500f933b3dc7f0b612648b91286623` /
  `5d2a19200f864fa895d47bc5161ef3009e81ebb36ea50d68253ee966be95c67d`.
- Verdict: SmartIO-controlled code can read CPU-private EDSCR and IORVBAR,
  but its write transaction is rejected by the CPU-private L2C PIO fabric even
  when the value is unchanged. The rejection precedes IORVBAR lock semantics.
  Do not fly lock-bit-clear or alternate-value SmartIO writes to this page.

### 2026-12-13 — mode 57 reaches the locked event-7 CPU0 source SRAM

- State: `PROVEN [M]` for a controlled SmartIO 32-bit read of AP alias
  `0x210edeff0`; `NOT YET FLOWN` for the reversible write-admission probe.
- The native/low alias `0x10edeff0` was tested first in flight
  `179718141847707`. Publication was exact, but endpoint 1 returned panic
  opcode `0x6a` and no receipt; the phone did not reboot. This is a clean
  decode/abort negative, not an AOP address-key-filter verdict.
- The AP-alias flight `179718167560947` passed on the same mode-57 chain.
  SmartIO returned the live event-7 CPU0 low word `0x03708001` from
  `0x210edeff0`; both mailbox requests ACKed with opcode `0x65`, SmartIO
  remained running (`CPU_CONTROL=0x10`), and the phone did not reboot.
  Evidence:
  `build/kpp/a10-aop-trigon/logs/179718167560947-sio-identity/Documents/a10-warm-lab-mode-57-179718167560947.log`.
- This is materially stronger than the prior PMP/AOP refusal at locked AOP
  SRAM: controlled SmartIO code demonstrably reaches and reads the exact
  event-7 literal that the reconfiguration engine later writes to CPU0
  IORVBAR.
- The next payload is built and explicitly installed. It remains exactly 68
  bytes / 17 words and performs `V -> V-1 -> V`, recording all three
  readbacks; `V-1` clears only the IORVBAR lock bit in the literal, then the
  original is restored before return. Probe / copier / installed binary / IPA
  SHA-256:
  `015e58b3273caf2f5b301cbcd2fb87158affdc092df1a4ad1d98f402ec7e0607` /
  `91e2c8b524e5ce7d49da7dcc223e4ee106500f933b3dc7f0b612648b91286623` /
  `77bb97b03d429bc06ec3d7984fe779015e1df433d094d05497b855c70d4404e1` /
  `80df92090b0f554119857a4dfc8344343fa2aac2c1a3264e662a3fc0a3f1ec5a`.
- Attempts `179718208314367`, `179718221519185`, and `179718229624322`
  did **not** execute the new target transaction. They only classified cleanup
  of the previous one-shot publication. The first legacy rollback landed one
  low halfword (`hook 0xfcbff008 -> 0xfcbff000`) and left the old PTE/receipt;
  the attempted second Fender publication completed its power edge but did
  not change SmartIO backing. The event-7 word was never written in these
  attempts and the device remained healthy.
- Exact continuation: a fresh boot is required to reset the consumed Fender
  publication/cache state. The write/restore app is already installed. After
  unlock, run mode 57 exactly once; do not run the old read flight first.

### 2026-12-13 — SmartIO writes to locked event-7 SRAM are silently ignored

- State: `CLOSED [M]` for direct SmartIO-requester modification of the locked
  event-7 CPU0 IORVBAR source at AP alias `0x210edeff0`.
- After a fresh reboot, flight `179718368676577` ran the 68-byte/17-word
  reversible payload as the first and only mode-57 flight. Fender publication
  was exact, both endpoint-1 mailbox requests completed with opcode `0x65`,
  the hook remained exact, the receipt was observed through a fresh
  cache-inhibited alias, `CPU_RUN` remained set, USB stayed present, and the
  phone did not reboot.
- Three independent Device reads around the store returned:

  ```text
  original = 0x03a58001
  changed  = 0x03a58001   (attempted store was original - 1)
  restored = 0x03a58001
  ```

  Thus SmartIO reached the slot and retired the `str`, but the locked
  reconfiguration SRAM silently discarded the changed value. This is not a
  decode failure, mailbox timeout, stale-PTE result, or missed publication.
- Evidence:
  `build/kpp/a10-aop-trigon/logs/179718368676577-sio-identity/Documents/a10-warm-lab-mode-57-179718368676577.log`.
  Log / result-plist SHA-256:
  `2a55f03c6e06a48b207e65df6450393ed7a0b157697077bc4c97e47359ef4a23` /
  `e89ef6504d9113e0e6ecddab091d73a637ae7a220b29d2587d1a2ef26cfdd5b8`.
- Do not retry alternate values, CPU1's adjacent slot, the native alias, or a
  same-value store. Direct event-7 SRAM mutation is now requester-independent
  negative across PMP/AOP and SmartIO. The distinct remaining data-only
  discriminator is the reconfiguration lock-control register itself: read
  AOP-native `0x10000120/0x10000100/0x1000011c`, then test whether
  `LOCK_SET` can be cleared and restored before touching SRAM.

### 2026-12-13 — mode 58 reconfiguration-lock flight needs a fresh boot

- State: `BUILT`; first launch `INCONCLUSIVE` with no target transaction.
  This route does **not** rely on AOP code execution alone. It uses the proven
  combined requester chain: Fender publishes controlled SmartIO firmware, and
  SmartIO accesses the reconfiguration control page.
- Mode 58 maps AP control page `0x210000000` as Device memory and performs a
  reversible read/write/read sequence at `AOP_SRAM_LOCK_SET`, PA
  `0x210000120`: `V -> V-1 -> V`. The decisive receipts are `1/0/1` (clearable
  and restored) versus `1/1/1` (sticky one-way latch). It does not edit event
  7 or request sleep.
- Flight `179718455237507` was launched after mode 57 had already consumed the
  one-shot SmartIO endpoint-1 state in the same boot. Fender publication and
  the local SmartIO restart completed, but Apple's host-side endpoint object
  was not recreated. The first mailbox request timed out (`live_trigger=60`,
  zero replies), so the stale mode-57 receipt is not evidence about the lock
  register (`reached=0`). The phone did not panic or reboot and SmartIO ended
  running (`CPU_RUN=1`).
- Evidence:
  `build/kpp/a10-aop-trigon/logs/179718455237507-sio-recfg-lock/Documents/a10-warm-lab-mode-58-179718455237507.log`.
  Flown IPA / executable / payload-include SHA-256:
  `6201c4ef02841cacf0bce053ce470b5eba4623f9d142695f90e9e1c46ea09e12` /
  `80b48b405efa267d05bb70c0359807e4deb8bee40e954a65fe14b3183e49483f` /
  `85adacca2c9ec48df9783cd3258761e64b1eec2c373841d89d8db66d74dd8de5`.
- Exact continuation: force-reboot once, unlock, and run
  `sio-recfg-lock`/mode 58 as the **first** SmartIO/Fender flight of that boot.
  Do not precede it with mode 57 or another endpoint-1 probe, and do not spend
  more same-boot attempts on restarting SmartIO.

### 2026-12-13 — RECFG `LOCK_SET` is a sticky one-way latch

- State: `CLOSED [M]` for clearing `AOP_SRAM_LOCK_SET` after iBoot sets it.
- The first launch after boot, flight `179718481175181`, missed the single
  Fender publication edge and never armed SmartIO. The unchanged retry
  `179718484875273` published exactly and completed both endpoint-1 requests.
  This distinction matters: only the retry is a hardware verdict.
- The proven combined chain was Fender -> controlled SmartIO -> Device access
  to PA `0x210000120`. Three independent reads around the 32-bit store were:

  ```text
  original = 0x00000001
  changed  = 0x00000001   (attempted store was 0)
  restored = 0x00000001
  ```

  Thus SmartIO reached the reconfiguration control page, but clearing
  `LOCK_SET` was silently ignored. SmartIO remained running, USB stayed
  present, and the phone neither panicked nor rebooted.
- Evidence:
  `build/kpp/a10-aop-trigon/logs/179718484875273-sio-recfg-lock/Documents/a10-warm-lab-mode-58-179718484875273.log`.
  Log / result-plist SHA-256:
  `0397f4f3c6057dbdb711427cd69c249cd5ee8ba44247658c95d4d78e358c82fe` /
  `796f1d1f4c0ebfe1b2cf76a7e9ce1225e6b8f44665f5fda95d1d51c37050ce5f`.
- Do not retry the latch through AOP, PMP, the AP, another SmartIO alias, or a
  different value: requester identity is no longer the unknown. The sole
  distinct control-plane discriminator is whether adjacent `LOCK_RANGE` at
  `0x21000011c` remains writable after the latch is set. Its reversible test
  is `0x37fb3600 -> 0x37be3600 -> 0x37fb3600`, which temporarily ends the
  protected range before both event-7 IORVBAR slots without touching them.

### 2026-12-13 — RECFG `LOCK_RANGE` is also sticky after lock

- State: `CLOSED [M]` for narrowing or otherwise changing the live
  reconfiguration SRAM range after `LOCK_SET=1`.
- Mode 59 flight `179718549222359` reused the exact proven
  Fender-to-SmartIO publication path and mapped PA `0x21000011c`. Publication
  was exact, both endpoint-1 requests returned opcode `0x65`, the receipt was
  reached through the fresh cache-inhibited alias, and SmartIO stayed running.
- The reversible probe attempted to subtract `0x00400002` from the exact live
  range word, then restored the original. All three Device readbacks were:

  ```text
  original = 0x37fb3600
  changed  = 0x37fb3600
  restored = 0x37fb3600
  ```

  The hardware ignored the range write just as it ignored the `LOCK_SET`
  clear. USB stayed present and the phone neither panicked nor rebooted.
- Evidence:
  `build/kpp/a10-aop-trigon/logs/179718549222359-sio-recfg-range/Documents/a10-warm-lab-mode-59-179718549222359.log`.
  Log / result-plist SHA-256:
  `4cd5bcdb6f0bb67d40fc50ba7c81136d9240c66bb1fe4dd08b343d991ffcf141` /
  `6d2b52372bd0e0c66c4c5f59eace7a670e5bc4272f9e9a20e32c5c2a8620df80`.
- Verdict: the runtime event-7 rewrite route is closed at the hardware
  control plane. AOP-only exploitation cannot change that because the
  reconfiguration array is outside AOP SRAM and both lock controls are
  one-way after iBoot. Move to a genuinely independent pre-lock/debug or
  physical-address-decode mechanism.

### 2026-12-13 — state-L CPU0 reset does not clear IORVBAR lock

- State: `CLOSED [M]` for an unlocked CPU0 IORVBAR interval during the
  already-proven ordinary-idle reset catch.
- Mode 60 flight `179718590629736` added only a Device alias of CPU0 IORVBAR
  PA `0x202050000` to the existing state-L holder. It did not use ROP, EDITR,
  AOP, PMP, GFX, or SmartIO.
- CPU0 was caught and externally halted in the qualified reset state:
  `halt=0x10000000`, `EDPRSR=0x211`; it was then restarted and the phone
  remained responsive with no panic or reboot.
- CPU1 sampled the full 64-bit IORVBAR at all three points:

  ```text
  before = 0x102000803268001  lock=1
  held   = 0x102000803268001  lock=1
  after  = 0x102000803268001  lock=1
  ```

- The wrapper returned `ETIMEDOUT` only because its optional userspace action
  could not be scheduled while CPU0 was held; the hold-side measurement had
  already completed and the executor performed the restart itself. This is
  not a hardware timeout and does not weaken the three register samples.
- Evidence:
  `build/kpp/a10-aop-trigon/logs/179718590629736-state-l-iorvbar/Documents/a10-warm-lab-mode-60-179718590629736.log`.
- Verdict: a per-core reset does not clear the externally visible IORVBAR
  lock before the proven halt point. There is no state-L lock-clear/store/
  restart chain to m1n1; do not retry it with another requester or width.

### 2026-12-13 — Fender DRAM-wrap aperture sweep is negative

- State: `CLOSED [M]` for the proposed physical-address wrap/alias route.
- The already-proven mode-53 Fender writer was reused without changing its
  cache publication or trigger mechanism. Only the leaf PA changed, always
  targeting the same freshly allocated, wired scratch page at a higher
  physical address.
- Mode 61 flight `179718620634894`, delta `0x80000000` (+2 GiB), published
  leaf `0x600008cd214403`; no cookie reached ordinary PA `0x84d214000`, and
  literal/PTE/scratch restoration was exact.
- Mode 62's first +4 GiB rung caused panic
  `panic-full-2026-12-13-192654.000.ips`: `AMCC_IRERRDBG_INTSTS=0x1800000`,
  `MCCAFERRLOG0=0x3d828000`. This is a distinct address-filter transaction,
  not an alias to the ordinary scratch PA.
- The isolated +8 GiB flight `179718664647504` caused panic
  `panic-full-2026-12-13-193111.000.ips`: panicked task `Trigon`,
  `AMCC_IRERRDBG_INTSTS=0x1000000`, `MCCAFERRLOG0=0x33738000`. Again, the
  address bit reached AMCC rather than wrapping.
- The isolated +16 GiB flight `179718672151807` published the complete leaf
  `0x60000c53ba8403` for target PA `0xc53ba8000`; no cookie landed and all
  touched state restored exactly. Log SHA-256:
  `c47d8ebcc5d79268d7672c4fc9a41e42a95d70331779345c84a0c389de2f2a83`.
- Panic SHA-256 values: +4 GiB
  `642856904435447c4e6e6a1401483d1a0856199d8299042d8261e90d0e7482ae`;
  +8 GiB
  `25bcf665a5940862f6e1d59207bc24a458cf3adaf632fcd682c85ec35bd83ba7`.
- Verdict: no tested high-PA bit creates a useful DRAM alias. Do not retry
  leaf attributes, cache loops, or trigger variants against these offsets.

### 2026-12-13 — no writable page lies inside the live CPU KTRR range

- State: `CLOSED [M]` for the final protected-ROP boundary-page hypothesis.
- Read-only mode 63 flight `179718700996711` read the four live kernel cells
  plus the hardware AMCC registers in one Trigon/libkrw session:

  ```text
  ctrr  = [0x802dd4000, 0x804efffff]
  rorgn = [0x802dd4000, 0x804f07fff]
  AMCC  = [0x802dd4000, 0x804f04000]  lock=1
  lockdown_done=1
  ```

- The lower bounds are identical. The CPU upper bound is below both AMCC
  upper bounds. Receipt bits were `cpu_inside_rorgn=1`,
  `cpu_inside_amcc=1`, `lower_hole=0`, `upper_hole=0`.
- Evidence:
  `build/kpp/a10-aop-trigon/logs/179718700996711-ktrr-range/Documents/a10-warm-lab-mode-63-179718700996711.log`,
  SHA-256
  `21ea4159e1d5c80696c56bfc4a95d7e0cc54b031f4a9abf2f49a5a76e7b01c23`.
- Verdict: protected-XNU ROP cannot copy a trampoline into a writable page
  that KTRR will execute. Any complete warm jump still needs a genuine
  pre-lock PC redirect or a distinct hardware-policy bug.

### 2026-12-13 — EDPRCR.CWRR gives a real reset catch, but IORVBAR stays locked

- State: `PROVEN [M]` for the CWRR reset primitive and halt-after-reset;
  `CLOSED [M]` for an unlocked IORVBAR in that reset class.
- Mode 64 flight `179718735233602` first used the proven ordinary state-L
  hold to make CPU0 quiescent, wrote `EDPRCR.CWRR`, and armed UTT bit 29.
  Hardware entered a distinct reset-catch state:

  ```text
  EDPRSR 0x211 -> 0x219 -> 0x201
  EDSCR  0x3053d13 -> 0x1053d27 -> 0x3053c02
  UTT    0x10000000 -> 0x30000000 -> 0x30000000 -> 0
  caught=1 restarted=1
  ```

- The full 64-bit IORVBAR was identical at every sample:
  `0x1020008048cc001`, lock bits `1/1/1`. Thus CWRR does not expose a
  writable reset-vector register even though it produces the expected
  external-debug reset-catch status `0x27`.
- Evidence:
  `build/kpp/a10-aop-trigon/logs/179718735233602-cwrr-iorvbar/Documents/a10-warm-lab-mode-64-179718735233602.log`,
  SHA-256
  `5ba62e12eb011fbbb433139a62bba8e1173d14375f9bf3843ae0a4be847c0d7f`.
- The device disconnected after the fully fsynced receipt, so treat that as a
  delayed reset consequence and require a fresh boot before the next flight.
- Exact continuation: reuse this proven CWRR catch and issue one EDITR NOP.
  This is distinct from the ordinary state-L EDITR refusal because the catch
  status is `0x27`; success would provide the missing register/PC steering
  primitive. Do not retry IORVBAR or the ordinary reset class.

### 2026-12-13 — AP/CPU1 EDITR is rejected in the CWRR reset catch

- State: `CLOSED [M]` for AP/CPU1-originated EDITR in the distinct CWRR
  reset-catch state.
- Mode 65 flight `179718785539128` reused the complete mode-64 sequence and
  changed only the caught-state action: first inject `NOP`, then (only on
  success) `movz x0,#0x4b0b` and `msr DBGDTRTX_EL0,x0` for an exact external
  receipt. The instruction encodings were independently assembled as
  `0xd503201f`, `0xd2896160`, and `0xd5130500`.
- The phone panicked at the first write, before a result plist or final report
  could be created. The new panic is exact:

  ```text
  L2C PIO error (addr map hole/size mis-match) from snoop
  addr=0x202210084 cmd=0x8(UNKNOWN)
  ```

  The panicked task is `kernel_task`; the Trigon process was present and the
  timestamp matches the mode-65 launch. This is a transaction-level refusal,
  not `EDSCR.ERR`, an injected-instruction failure, or a restart failure.
- Evidence:
  `build/kpp/a10-aop-trigon/logs/179718785539128-cwrr-editr/crashreports/panic-full-2026-12-13-195122.000.ips`,
  SHA-256
  `96b8a1aec25a27204c66f8120e3368477bd84e64b05cf362e58b25e06e6b1d68`.
  Artifact: `build/kpp/a10-aop-trigon-test69/Trigon-A10-AOP.ipa`,
  IPA SHA-256
  `ae9b5e700d8b2e4b274def20cf081a694a1901fb66f0af0e3253cf2cdc4ec601`;
  app binary SHA-256
  `85cab82ac4fd66bd9c47f3d2447e19c482c6d1efd8a77133a879d7fe23ddd496`.
- Verdict: CWRR changes the target core's debug status but not admission for
  the AP/CPU1 snoop port. Do not repeat this requester with another
  instruction, width, or delay. The remaining combined test must change the
  requester: controlled SmartIO issues the EDITR store while CPU0 is caught
  by CWRR, because SmartIO already proved CPU-private read admission.

### 2026-12-13 — SmartIO EDITR is also rejected in the CWRR reset catch

- State: `CLOSED [M]` for the final combined controlled-requester debug path:
  Fender publication -> controlled SmartIO firmware -> CPU0 EDITR while CPU0
  is caught by `EDPRCR.CWRR`.
- Mode 66 first flight `179718903453182` identified a harness error rather
  than a hardware verdict. The callback used the ordinary Trigon physical
  accessor while CPU0 was halted, so CPU1 entered the kernel and eventually
  produced a spinlock-timeout panic. It is not evidence about EDITR.
- The corrected flight `179718959062496` pre-mapped the SmartIO mailbox,
  performed the mailbox action through direct volatile Device accesses, and
  primed endpoint 1 before entering CWRR. This removed all system calls from
  the held-core interval. SmartIO then issued its 32-bit NOP store to EDITR.
- Hardware recorded the exact target and rejected the transaction:

  ```text
  L2C PIO error (addr map hole/size mis-match) from snoop
  L2C_ERR_STS/ADR/INF=
    0x10001ffc00000200/0x108810202210084/0x8903
  addr=0x202210084 cmd=0x8(UNKNOWN)
  ```

  This differs from the AP/CPU1 flight in the encoded requester/info fields
  (`...08810...`, `0x8903` instead of `...08800...`, `0x2103`) while preserving
  the same address-hole verdict. It therefore is an independent
  SmartIO-requester measurement, not a replay of the AP access.
- Evidence:
  `build/kpp/a10-aop-trigon/logs/179718959062496-cwrr-sio-editr/postcheck/panic-full-2026-12-13-202019.000.ips`,
  SHA-256
  `aacd194a57ac4dfc126467f579c6fa006cadc8710da6289826fa18f825a1ce20`.
  Flown artifact:
  `build/kpp/a10-aop-trigon-test73/Trigon-A10-AOP.ipa`, IPA SHA-256
  `302e3665a7277556c89a3fc05420c5d45f2e8a9531b44e2b7641d8939343ae13`;
  app binary SHA-256
  `8db31bd5f0bc7222d9acf18d5e3e385aaffcce848520bc8565a824f3ec732b16`.
- Verdict: SmartIO has CPU-private **read** admission but no EDITR **write**
  admission, even in the distinct external-debug reset-catch state. CWRR,
  the requester substitution, and their combination do not yield instruction
  injection. Do not retry EDITR through AP, GFX, SmartIO, AOP, or PMP with a
  different instruction, width, delay, or mailbox ordering. The next viable
  work must target a pre-lock data redirect (event-7/IORVBAR before its
  one-way lock or an independently writable reset input), not EDITR.
