# A10 coprocessor warm-jump matrix

Date: 2026-12-10. Target: D101/iPhone 7, T8010, iOS 14.1 `18A8395`.

The objective is one autonomous entry into retained m1n1 from jailbroken or development-signed
iOS. It is not a reusable KTRR bypass and does not require writable XNU text. SEP is intentionally
out of scope.

Evidence marks: **[M]** measured on the target; **[B]** exact-image binary evidence; **[S]** source
or offline-built proof in this workspace; **[I]** inference; **[U]** live gate not yet measured.

## The chain we actually need

The problem is easier when split into four independent roles:

1. **Retained stage:** keep the m1n1 entry/trampoline and result record in DRAM across sleep.
2. **Wake controller:** execute before or while the AP cores return. AOP is proven to run our code;
   PMP has an Apple-provided retained prefetch-abort resume indirection. **[M]+[B]**
3. **Steering primitive:** either change an unlocked reset vector during a measured window, or use
   the answering CPU0 external-debug block to redirect a core already caught before KTRR. This is
   the decisive unknown; overwriting KTRR-protected DRAM is unnecessary. **[I]+[U]**
4. **Release:** start/restart that core into the retained trampoline, then let m1n1 take over the
   other core and hardware.

This makes a mixed chain valid. A pre-sleep ISP/GFX requester can configure or measure debug state;
AOP or PMP can perform the post-sleep action; neither helper has to be a full jailbreak primitive.

## Current route ranking

| Route | What is established | Decisive live gate | Lifecycle role |
| --- | --- | --- | --- |
| AOP | Exact 18A8395 shared-DRAM execution, reversible hook, and exact deep-entry/return call sites **[M]+[B]** | copied device descriptor; CPU-private MMIO/debug requester acceptance **[U]** | Best post-sleep controller |
| PMP | Exact retained prefetch-abort resume pointer and full-context restore path **[B]** | AP patchability/cache visibility; foreign-MMIO requester acceptance **[U]** | Strong alternate post-sleep controller |
| ISP | Host-loaded ARM64 firmware behind `dart-isp`; can issue a real 64-bit architectural load **[S]** | safe custom boot, DART/SMMU mapping to cross-peripheral MMIO **[U]** | Clean pre-sleep requester experiment |
| GFX | ARM32 `gfx-kf` accepts host PFNs without a visible PA allowlist and has no DART **[B]** | exact 18A8395 custom heartbeat and Device mapping **[U]** | Pre-sleep/core-only-reset helper |
| VXD | Host-loaded firmware and broad GART addressability **[S]** | requester/fabric reach **[U]** | Lower-priority pre-sleep helper |
| ANS/other media peers | DART/SART constrained or strongly power-gated **[S]** | none before higher-ranked routes fail | Low priority |
| SEP | Deliberately skipped | — | Out of scope |

## Built test surface

The paid-development-signed Trigon lab now carries one fail-closed dispatcher:

- modes 1–8: AOP inventory, reversible execution/MMIO discriminators, and wake trace;
- modes 9–12: PMP inventory, retained-resume sentinel arm, post-wake check, and exact rollback;
- mode 13: read-only GFX/Fender/live-firmware inventory; every GFX patch path returns `ENOTSUP`;
- mode 14: read-only always-on ISP power/identity inventory; ISP/DART/SMMU-domain reads are
  excluded and every ISP control write is compiled out.
- modes 15–17: PMP restored-context sentinel arm, read-only check, and exact rollback. These modes
  validate Apple's saved CPSR/context/return PC, self-restore the saved PC, and prove execution
  after the full normal restore; they issue no foreign MMIO and are host-gated on a completed
  mode-10/11/12 cycle bound to the exact device, build, payload hash, and boot identity.
- mode 18: read-only iBoot handoff/carveout inventory. It enumerates known and unknown map IDs with
  strict one-page bounds and performs no handoff or MMIO write.

Mode 13 first runs the exact AOP inventory and passes its independently captured wrapper identity
into the GFX comparison; it does not substitute a second AP read for that baseline. Modes 13 and
14 are reconnaissance only. The built GFX/ISP payloads are deliberately not deployable until their
remaining lifecycle gates are solved.

The PMP proof is a 60-byte exact-image payload at IOP VA `0x01012800`. It increments retained
sentinel PA `0x20e512838`, restores Apple's resume pointer cell, cleans both cache lines, and
tail-chains Apple's resume at `0x01000968`. The exception vector and its pointer-cell-address
literal remain untouched. The only dispatch change is the literal used by Apple's pre-sleep
context-save helper at PA `0x20e500a68`: it seeds the existing pointer cell with the stub only
immediately before retained sleep. Rollback restores that seed first, repairs only an in-flight
pointer over three bounded quiescence passes, classifies the cave only after disarm, clears only a
recognized payload, and requires the original firmware-prefix hash. Unclassifiable states persist
a `kern.boottime`-bound reboot latch inside the app as well as the host stop marker.
See `a10-pmp-retained-resume-20261210.md` for the live ladder and cache boundary.
See `a10-pmp-postwake-mmio-20261210.md` for the second sentinel, exact LPAE mapper findings, and
the corrected offline-only PMP-originated AOP identity payload. That payload uses Device descriptor
`0x0060000210800447`, verifies teardown before the `0x10e00000` identity result, and remains absent
from the signed app until a data-abort cleanup trampoline is proved.

The host-side AP endpoint is a verified 0x400-byte A10 reset-entry envelope (SHA-256
`a6ba19ad3cf107659844ba98c06464d0e9222b7d0d797ed8abcb02c098fba57f`). It is stack-free until it
selects a private SP_EL1, accepts only EL1 with SCTLR M/C/I clear, and can park as a sentinel or
branch into a bounded retained m1n1 canvas. Live mode 18 must supply the D101 carveout facts before
any real layout is packed; the existing A9/iPad warm m1n1 body is not assumed to be D101-safe.

## Test order

Every rung is fail-closed and read-first. A later rung is forbidden when the earlier one fails.

1. AOP copied-descriptor self-test against the harmless wrapper identity at `0x210800008`, whose
   measured D101 value is `0x10e00000`.
2. AOP bounded deep-entry/return trace; it records only LR/r0/r1 and restores the veneer/PTEs.
3. PMP retained-sentinel trampoline; it increments one private word, restores Apple's pointer
   cell, and tail-chains the exact resume entry. Restore the pre-sleep seed before erasing the stub.
4. ISP and GFX DRAM heartbeats.
5. From each foreign requester, read the same AOP identity register. This isolates MMIO/fabric
   reach from CPU-private policy.
6. Only a proven requester may read CPU0 IORVBAR or the measured CPU0 debug status block. ARM32
   `LDRD` can be unpacked into two word accesses, so ISP/AArch64 is preferred when access width is
   itself the question.
7. With CPU0 already halted in the measured pre-KTRR state and the orchestrator alive on CPU1,
   issue exactly one EDITR NOP. Continue only if EDSCR.ERR remains clear.
8. Replace the NOP with the smallest register-load/branch sequence into the retained trampoline,
   then perform one m1n1 flight.

The known answering debug page is CPU0 at `0x202210000`. `0x202310000` aliases CPU0 on retail
T8010; it is not a CPU1 block.

## What is already falsified

- An AP write cannot change the selected inert word after the reconfiguration SRAM lock. **[M]**
- Ordinary AOP code execution also cannot change that locked word. **[M]**
- A10 does not expose the later A12+ AGX cache-tag injection interface used by newer Trigon paths.
  **[B]**
- Stock deep sleep powers GFX and ISP off, so neither is the autonomous wake controller. **[B]**

None of these results closes AOP or PMP as wake controllers, nor a mixed chain whose only terminal
action is entering m1n1.

