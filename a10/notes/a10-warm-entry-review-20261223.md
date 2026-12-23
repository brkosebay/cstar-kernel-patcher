# A10 warm-entry evidence review — 2026-12-23

Target: iPhone9,3 / D101AP / T8010, iOS 14.1 18A8395.
Scope: review existing evidence and cross-check key claims. No phone operation,
payload build, source change, or new hardware measurement.

**Later device update, same date:** the AOP permission question below was
subsequently tested as mode 67. AOP's ordinary-DRAM control passed, while the
protected `__LAST` padding store caused AMCC panics with matching destination
addresses on two boots. See [the final flight record](../experiments/a10-aop-amcc-write-20261223.md).
The original review below is retained as history; its AOP-unmeasured status
is superseded for that tested path. PMP/other requester authority is not
experimentally exhausted by the AOP result.

## Conclusion

No complete untethered iOS-to-m1n1/Linux transition is established by the
reviewed evidence. The preparatory primitives work; the missing capability
is still an AP execution/protection transition. Combining the already-proven
primitives does not supply that capability automatically.

Two distinct questions remain worth resolving, with different evidence strength:

1. Whether an AOP, PMP, or SmartIO-originated write can change AMCC-protected
   DRAM. GFX/Fender was measured and rejected; these other ports were not
   measured against that same protection. This is an untested permission
   hypothesis, not evidence that an exception exists.
2. Whether the A10 external debug interface is bound to the expected physical
   core and power state. The P/E-pair binding remains unresolved. A normally
   halted-core test cannot honestly be called wholly untried: the original
   study records its rejection, while later audits claim it lacks a receipt.
   Reconcile that evidence before recommending another instruction-transfer
   flight.

A memory-controller reset/decode/cache-policy weakness would be a separate
research direction. Existing notes do not identify a writable control with
the required effect. It is not a ready device experiment.

## Established capabilities and limits

- Trigon/libkrw, the wired arena, finite CPU0 saved-context ROP, ordinary-idle
  reset capture, CWRR capture, Fender ordinary-DRAM writes, SmartIO execution,
  and retained AOP/PMP execution are recorded successes.
- Private-DRAM EL1 instruction fetch after KTRR lockdown failed despite the
  executable leaf and cleared parent PXN bits.
- Mode 54 recorded an AMCC rejection for the exact Fender protected-range
  destination. This proves that transaction failed, not an experimentally
  exhaustive census of every master.
- Mode 63 measured the CPU executable range entirely inside the controller's
  protected range. No writable boundary page was found.
- SmartIO's CPU-private reads passed, but its IORVBAR write and its CWRR/EDITR
  write were rejected. Mode 66's corrected flight is a completed negative.
- Runtime event-7 data edits and changes to its lock-set/range controls were
  rejected or ignored. AOP/PMP callbacks sampled IORVBAR after it was locked.
- The exact reset code locks KTRR before reading the normal continuation;
  that continuation is restricted to two fixed XNU handlers.

Sources: [authoritative ledger](docs/kpp/A10-WARM-JUMP-LEDGER.md:150),
[mode-63 geometry](docs/kpp/A10-WARM-JUMP-LEDGER.md:1307),
[final mode-66 result](docs/kpp/A10-WARM-JUMP-LEDGER.md:1396),
[reset/ROP study](docs/kpp/experiments/a10-cpu1-saved-context-rop-20261211.md:30).

## Corrections to previous recommendations

### The Quark-to-META suggestion was not established for A10

The December 16 answer used generic Rogue META registers and the A9
`pvr_apple_s8003.c` implementation to suggest an A10 META requester. That
was an evidence error. The actual `pvr_apple_t8010.c` documents ARM32 GFX
firmware on an AppleA7IOP V2, and the Apple device-initialization path bypasses
the generic IMG firmware setup. The presence of META definitions in common
headers does not establish a live A10 META core, usable slave port, or an
independent physical requester.

This does not prove that no undocumented G9P debug surface exists. It removes
the claim that the existing Linux source already proves one worth testing.

Sources: [T8010 firmware driver](build/orchard-linux-sparse/drivers/gpu/drm/imagination/pvr_apple_t8010.c:2),
[Apple initialization](build/orchard-linux-sparse/drivers/gpu/drm/imagination/pvr_device.c:668),
[generic initialization bypass](build/orchard-linux-sparse/drivers/gpu/drm/imagination/pvr_device.c:725),
[exact GFX firmware study](docs/kpp/experiments/a10-gfx-foreign-requester-20261210.md:42).

### The busy-core recommendation has conflicting evidence

The December 14 ledger audit and the December 13 debug lane describe it as
never flown, citing section 15.11(c)'s missing log. However, section 15.13
of the same original study explicitly records inbound-register rejection
on a core halted while running normally. The inbound-debug report also
classifies normal execution as a bus-error result.

A bounded search of the retained KPP text logs did not find the
`cmd_halt_live` result strings. Therefore neither a new success nor an
exhaustively documented full-power negative is established by this review.
Treat the original reported negative and the missing detailed receipt as a
conflict, rather than advertising a fresh high-probability experiment.

Sources: [original result](docs/kpp/experiments/a10-ktrr-locked-20261126.md:3007),
[inbound classification](docs/kpp/experiments/a10-debug-inbound-20261127.md:21),
[later proposal](docs/kpp/experiments/a10-debug-fabric-aliases-lane3-20261213.md:180).

### A block mapping across KTRR has contrary source evidence

The December 14 proposal assumes a large translation might extend execution
permission across the physical boundary. Apple's `arm_replace_identity_map`
comment explicitly says executable block mappings crossing the KTRR boundary
fault. The routine replaces the bootstrap block with a page mapping to avoid
that problem. This is strong contrary evidence, although it is not a new
device measurement of the proposed sequence.

The comment exists in the XNU 7195 source family, as well as the local 8796
source. The exact 18A8395 `arm_vm_init` decompilation contains the corresponding
bootstrap L3 replacement. Demote this proposal; do not treat an unflown
descriptor variation as positive evidence of a hardware weakness.

Source: [XNU 7195 arm_vm_init.c](https://github.com/apple-oss-distributions/xnu/blob/xnu-7195.81.3/osfmk/arm64/arm_vm_init.c#L729).

### Two errors in the IOP-to-AMCC proposal

- An unchanged readback after a same-value store cannot distinguish accepted
  from silently discarded writes. Such a result is inconclusive for write
  authority; the existing AOP SRAM experiments illustrate that distinction.
- The claim that `ctrr_begin = 0` skips lockdown is wrong on 18A8395. The
  reset vector's zero-bound checks self-loop. The current Ghidra disassembly
  confirms this directly.

These errors affect the proposed test and follow-on chain, not the narrower
fact that IOP-to-AMCC write authority remains unmeasured.

### MMU-off entry is not yet a Linux boot capability

Turning off the AP MMU can permit an initial m1n1 fetch while KTRR remains
locked. It does not erase the lock. Re-enabling the MMU outside the allowed
physical executable range reinstates the execution failure. A design must
account for KTRR at the Linux MMU-on transition, not stop at an entry cookie.
The statement that busy-core MMU-off debug execution alone is a complete
Linux route is therefore unsupported.

Source: [m1n1 execution contract](docs/kpp/research/swarm2-data-only-m1n1-minimum-20261213.md:526).

The breakpoint proposal also needs its architecture assumptions corrected:
`MDSCR_EL1.HDE` is an indirect save/restore access to `EDSCR.HDE` only while
the OS lock is set. A raw write to that field with the OS lock clear does not
establish that halting breakpoints have been enabled.
Source: [Arm MDSCR_EL1](https://support.arm.com/documentation/ddi0601/latest/AArch64-Registers/MDSCR-EL1--Monitor-Debug-System-Control-Register).

## Priorities supported by this review

1. If further device research is requested, the first distinct unresolved
   permission question is an existing IOP's authority over protected DRAM.
   Establish actual write acceptance separately from the already-tested
   reconfiguration-SRAM and CPU-private-MMIO protections.
2. For the debug lane, first establish physical-core binding and reconcile
   normal-core receipts. New requester aliases or instruction substitutions
   alone have no evidence-based reason to work.
3. Investigate memory-controller policy only from identified register
   semantics and reset-domain behavior. Unknown register writes, speculative
   address-decode changes, and DVFS fault injection are not mature candidates.

More ROP/JOP remains useful for staging, quiescing, and calling protected
instructions. The existing instruction census and live gateway faults give
no reason to expect a longer chain to remove the final execution restriction.

## Verification performed in this review

- Shared Ghidra `:8784` confirmed the exact kernelcache SHA-256
  `ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419`.
- Re-read the reset vector, `arm_vm_init`, lock-register parser,
  range-stashing routine, and lockdown routine from that program.
- Cross-checked the mode-63 raw receipt and mode-54 panic against their
  ledger entries; reviewed the final mode-66 rejection.
- Reviewed the relevant reset, ROP, requester, AOP/PMP, GPU, and historical
  reports and the actual T8010 driver. This is not a claim that every file in
  the workspace was re-audited or that every documented hardware inference
  was independently measured.
- No numerical success probability is assigned: the old swarm percentages
  are subjective, correlated, and in several cases based on stale premises.
