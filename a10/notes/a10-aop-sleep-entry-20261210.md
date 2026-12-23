# A10 hostless Linux entry: use the AOP sleep path, not a full KTRR bypass

Date: 2026-12-10. Static analysis plus live tests through a paid-development-signed Trigon app;
the phone did not need a pre-existing jailbreak for these probes.

Target: iPhone 7, T8010, iOS 14.1 18A8395. The required result is one entry into a staged
m1n1 trampoline at EL1 with the MMU off. Persistent writable kernel text, a reusable KTRR
bypass and a general jailbreak are explicitly not requirements.

Evidence marks: **[B]** verified in the matching binary with Ghidra or a byte-for-byte scanner;
**[S]** verified in source in this workspace; **[P]** public write-up; **[M]** prior device
measurement; **[I]** inference; **[U]** not yet measured.

## 2026-12-11 correction and retained-wake result

The retained AOP callback is now **measured across a real type-7 system sleep**. A 256-byte tracer
staged in retained AOP SRAM at PA `0x210e76e00` / VA `0x010dfe00` recorded 25,609 callbacks:
12,944 deep-entry calls, 12,665 restored-return calls, zero unclassified calls, and an ordered final
entry/return pair. The veneer, temporary leaf and SRAM tail all restored exactly while iOS remained
in the same boot. This proves the autonomous AOP wake-controller mechanism needed by the proposed
one-shot m1n1 chain; it does not yet prove the final AP redirect. **[M]** The complete receipt is
`build/kpp/a10-aop-trigon/logs/179699321744500-wake-trace/Documents/a10-warm-lab-mode-8-179699321744500.log`.

The first follow-up MMIO-alias probe panicked because this document and the probe had misidentified
two firmware-info words as live TTBR0/TTBR1 bases. Exact startup disassembly shows that
`0x01077000..0x01078000` is one page-table allocation. With TTBCR `0x80800307` (LPAE, T0SZ=7,
TTBR1 walks disabled), the live compact 16-entry root is at `0x01077f80`; `0x01078000` is one byte
past the allocation and is not TTBR1. The failed read of VA `0x01800008` therefore used compact-root
index `0xc`, whose invalid L2 entry produced the exact AOP level-2 translation fault
(`PC=0x010de070`, `FAR=0x01800008`, `FSR=0x206`). **[B]+[M]** There is no proved existing wrapper
VA on this D101 firmware. All older claims below about a live TTBR1 wrapper mapping, VA
`0x01800000`, or cloning its descriptor are superseded by this correction.

The safe next rung is a direct temporary TTBR0 alias using the independently PMP-proven Device
attributes `0x0060000000000447`, first for the wrapper identity and then—only after that passes—for
the low 32 bits of CPU0 IORVBAR. It must install a precise data-abort trampoline which records
DFSR/DFAR, clears the temporary leaf and TLB before recovery, restores the original vector exactly,
and treats any unclassified abort as reboot-required. No `LDRD` is used. **[S]**

## Answer first

**The AOP route is not closed.** The live tests close only one proposed AOP primitive: changing an
already-locked word in the reconfiguration SRAM. They positively establish the more important
foundation—bounded AOP code execution from shared DRAM with verified restoration. **[M]**

Measured on the exact D101/iOS 14.1 target: **[M]**

1. The full firmware, lock-range and event-7 inventory passed. Event 7 contains both 64-bit IORVBAR
   values at `0x210edeff0` and `0x210edf018`.
2. The temporary two-PTE/one-veneer hook ran from shared DRAM, read the shared target, and restored
   the pointer and both PTEs.
3. An AP different-value write to the inert word at `0x210ed8300` was rejected.
4. The AOP read that same locked word and completed a same-value write, but its different-value
   write was also rejected. AP and AOP both observed the original `0xf125a4ac`; cleanup passed.

Therefore **editing event 7 after `AOP_SRAM_LOCK_SET` is asserted is falsified on this device**.
That result says nothing against the following still-open AOP routes: **[M]+[I]**

- run a bounded resident callback on the already-identified deep-entry and return-side invocations,
  measure the exact order of reconfiguration replay, IORVBAR locking and AP release, and perform a
  direct IORVBAR write only if a real unlocked window is observed;
- arrange the event-7 data before the lock is asserted during an earlier boot/sleep phase;
- use AOP-accessible CPU debug/reset controls, or another writable reset input outside the protected
  reconfiguration tail, to release a held core into retained m1n1; and
- use the AOP purely as the autonomous post-sleep controller while another primitive stages the
  reset vector or trampoline.

The first AOP-to-CPU-debug read attempt reset/disconnected the phone before a result record was
written. That is **inconclusive**, not a negative debug result: the probe used Trigon's normal-memory
`PA|0x403` descriptor for CPU MMIO. The live AOP TTBR1 instead proves that Apple maps device pages
with page attributes `0x0060000000000447` (block form ends in `0x445`). In particular, AOP VA
`0x01800000` maps the wrapper at PA `0x210800000`, and its harmless identity register at `+0x8` was
already read by inventory. **[M]** A wrong memory type can itself produce the observed fabric reset;
the reset does not tell us whether the CPU debug requester is accepted. **[I]**

The corrected test ladder now fails closed: read the wrapper identity through Apple's existing AOP
VA; clone its exact live descriptor and reread the same register through the temporary alias; then
read CPU0 IORVBAR with one naturally aligned `LDRD` through that validated device descriptor; only
after both pass may EDITR be retried on a pre-halted CPU. No new peripheral register is written by
the first two rungs. Mode 7 keeps both halves in one callback and one instruction, but ARMv7 permits
Device memory to unpack `LDRD` into two word bus accesses. It is therefore a logical 64-bit read,
not evidence of a single 64-bit transaction; reset/fault remains ambiguous. The ARM64 ISP path is
the preferred test when access width itself matters. The architectural rule is in the
[Armv7-A/R memory-access restrictions](https://developer.arm.com/documentation/ddi0406/latest). **[P]+[S]**

The target remains a one-shot entry into m1n1, not a reusable KTRR bypass or general jailbreak.
That narrower goal keeps several AOP outcomes useful even if they would not support arbitrary XNU
text patching. Checkm8 remains a development/recovery path, not part of the untethered transition.

## 1. Why the direct A11 debug route stops on A10

Prior measurements establish two A10 failure modes. A core halted after reset or from normal
execution refuses inbound writes to ED `+0x084` at the bus. A core parked in XNU's pre-KTRR loop
accepts the write but sets EDSCR.ERR without executing the instruction. Halt, restart,
halt-after-reset, status and outbound data remain usable. **[M]**

The matching XNU reset vector confirms that a breakpoint/halt is insufficient by itself: **[B]**

- `lockdown_done == 0` only loops at `0xfffffff007138438`;
- KTRR lower/upper are loaded from protected globals and locked at
  `0xfffffff00713845c..0xfffffff007138468`;
- only after that lock does the code load a per-CPU callback; and
- it accepts only `0xfffffff00713c000` or `+0xc` before branching.

There is therefore no writable pre-lock branch target for a hardware breakpoint to redirect.
Using the external-debug unit still requires the inbound instruction channel that the A10 is
refusing. **[B]+[I]**

## 2. Why a sleep continuation is not the primitive

`_ml_arm_sleep` calls `0xfffffff00713ce5c`. That function programs implementation-defined power
state registers and then loops forever over `dsb; isb; wfi` at
`0xfffffff00713cea0..0xfffffff00713ceac`. It has no post-WFI continuation. **[B]** A useful sleep
attack must therefore change the reset/reconfiguration state used on wake; it cannot merely arrange
for execution to fall through after WFI.

iBoot builds wake event 7 (`AOP_DDR_AWAKE_POST`) dynamically. Its event builder emits writes to
CPU0 and CPU1 IORVBAR (`0x202050000`, `0x202150000`) with the lock bit already present. **[B]** The
reconfiguration lock covers the published table plus the sequences; PongoOS documents the T8010
registers as: **[S]**

- table offset: `0x210000100`;
- AOP SRAM base offset: `0x210800008`;
- lock range: `0x21000011c`;
- lock set: `0x210000120`.

Patching event 7's existing data slots is preferable to racing IORVBAR: the legitimate engine does
the final write at the legitimate time and sets the lock itself. **[I]**

## 3. Exact AOP match on 18A8395

Input:
`build/firmware/iphone7/aop-18A8395/t8010aop.bundle`, SHA-256
`77dbb38a060949bd7745846143b733aafb455d6ca5a89b8075022d16c366fdcc`.
The 0x30-byte bundle wrapper contains a 0x983d0-byte firmware image; the DeviceTree AOP SRAM region
is `0x210e00000` + `0xd8000` on D10/D101. The smaller `0xa0000` value is the
static T8010/iPad-7 region; iBoot replaces it with the phone's whole-SRAM size. **[B]+[M]**

Trigon's discovery algorithm resolves as follows: **[B]**

| Item | Firmware offset / value |
| --- | --- |
| info-loop signature | `0x494` |
| info structure | `0x4a0` |
| TTBR0 / TTBR1 | `0x01077000` / `0x01078000` |
| target magic | `0x964` |
| target function | `0x01000848` |
| unique veneer-relative word | `0x010665f0` = `0xfff9a258` |
| veneer | `ldr.w r12, [pc,#4]; add r12,pc; bx r12` at `0x010665e8` |

Ghidra semantics: **[B]**

- `0x01000848` saves the AOP ARM, FPU and MMU exception context and returns 1;
- `0x0105a034` loads the context buffers and tail-calls the relative veneer;
- `0x010648ec` is the AOP CPU power-state transition routine. Its only two calls to the veneer
  wrapper are `0x01064a86` on the deepest-state entry path before WFI and `0x01064ac2` on the
  transition-away/return path;
- `0x01064744` is its worker and requests state `0x10` on the deep-state path.

The exact 18A8395 Ghidra project adds a useful discriminator. `0x0105a034` uses a Thumb `b.w` to
the veneer and the veneer uses `bx` to the relative target, so neither branch replaces LR. A hook
therefore sees LR `0x01064a8b` for the deep-entry call and `0x01064ac7` for the
transition-away/return call. It can classify the two phases deterministically inside the AOP,
without a timer guess, a resumed iOS thread, or patching either call site. **[B]**

The second call is enough for an autonomous post-wake AOP state machine: it can sample locks, reset
vectors and debug state and release a held AP core without any resumed iOS thread. **[B]+[I]** It
does not prove whether that call is before or after event 7 or the AMCC replay. That ordering must be
measured by logging registers at both calls, not guessed. **[U]** The hook must remain bounded and
tail-call the original target on every invocation; it advances a retained state machine across
callbacks rather than polling inside the AOP power transition. **[I]**

Trigon selected the AOP method only for A9 because A10 already exposes IORVBAR as an easier way to
find the XNU physical base. Its A10 product branch is not evidence that the AOP hook is absent or
incompatible. The exact A10 firmware match above is affirmative evidence that the takeover discovery
itself ports. **[S]+[B]+[I]**

Public reference: <https://alfiecg.uk/2025/07/16/Trigon.html>.

## 4. Cross-check against the Linux AOP driver and prior RE

The full driver in the current combined Linux tree removes several assumptions from the proposed
takeover: **[S]**

- T8010 is configured with a 44-bit coherent DMA mask. The driver allocates the external firmware
  segment and every AFK ring with `dma_alloc_coherent()`, passes the full 64-bit DMA address in
  `EC0p`, and accepts AFK addresses up to 48 bits. The prior iOS/AOP RE independently shows that the
  firmware forms a physical page number from both halves of `EC0p`. An AOP shellcode/command page
  and a staged m1n1 image in high AP DRAM are therefore within the demonstrated address model, not
  a 32-bit-addressing guess. **[S]+[B]**
- The ring implementation uses `dma_rmb()`, `dma_wmb()` and coherent allocations. The takeover must
  preserve that discipline: use coherent/uncached shared pages or explicit clean/invalidate plus
  barriers before handing a command or payload to the AOP. **[S]**
- Apple’s T8010 host loader accesses the AOP firmware aperture with aligned 32-bit copies. Earlier
  captures happened to read identically at 32 and 64 bits, but `aopcheck` now combines two explicit
  `dev_r32()` transactions for every AOP PTE and 64-bit reconfiguration datum so the verifier follows
  the vendor access contract. **[B]+[M]+[S]**
- Saved cold-boot captures show the AOP island and SRAM surviving AP resets, while the Linux/iOS
  lifecycle code has no independent AOP core-reset primitive: it only changes CPU RUN/auto-boot and
  the normal RTKit power protocol. This takeover does not need to stop or reload the AOP; it hooks a
  callback in the already-running instance. The now-falsified after-lock event-7 route could have
  restored it before AP sleep; the remaining callback route instead leaves a minimal one-shot hook
  for the return call, restores the veneer there, and defers clearing its executing PTE until m1n1
  can do so safely. **[M]+[S]+[B]+[I]**
- The RE of the normal `0x201` transition confirms that the AOP reaches its state-8 context/cache
  preparation and WFI path before the AP host clears CPU RUN. This agrees with the matching
  firmware’s placement of the Trigon veneer inside the AOP power-state transition manager. The
  sequence patch must be acknowledged before iOS starts system sleep; it does not depend on AOP code
  running after the AP has gone down. **[B]+[I]**

Neither the Linux driver nor the recovered iOS AOP lifecycle accesses reconfiguration lock registers
`0x21000011c/0x210000120`. The live discriminator now answers the previously-open policy question:
once the lock is set, both the AP and the AOP bus master can read the inert word but cannot change
it. The hardware reconfiguration engine remains privileged to consume the protected sequence; the
ordinary AOP requester is not. **[S]+[M]+[I]**

A read-only sibling-SoC check was possible without the A10 jailbreak. On the live A9 iPad, the full
Linux `apple-aop` driver is running and `scripts/kpp/aop-recfg-read.c` read each register/data word
through aligned 32-bit loads from read-only `/dev/mem` mappings. It measured: **[M]**

- AOP SRAM `0x210e00000`, table `0x210e9b000`;
- `AOP_SRAM_LOCK_SET=0` (Pongo deliberately prevented lockdown on this boot);
- event 7 at `0x87edf5000`, ending at `+0x261c` after 632 commands; and
- CPU0/CPU1 IORVBAR data slots `0x87edf6928` / `0x87edf6938`, both containing
  `0x87aadc001`.

That independently validates the parser, the two existing 64-bit data slots, and the reset-vector
replay mechanism on the immediately preceding SoC. It cannot measure locked-master policy because
the lock is not set. Synthesizing a new lock over a running AOP image would create a one-way state
without yet having the AOP writer installed, so this pass correctly stopped at the read-only result.
**[M]+[U]**

## 5. Proposed one-shot chain

### Hybrid A: let the AOP try the missing debug transaction

This is the highest-value first experiment because it needs neither deep sleep nor a write to locked
kernel/reconfiguration memory. **[I]**

1. Install the reversible AOP hook and validate one existing AOP **device** mapping. Clone its
   descriptor memory type for the debug MMIO page; do not assume Trigon's DRAM descriptor `0x403`
   has suitable MMIO attributes. **[S]+[I]**
2. Use the already-measured state L: `lockdown_done = 0`, let CPU0 enter the pre-KTRR loop, halt it,
   and leave the orchestrator spinning on CPU1. Require powered/debug-state/lock status to match the
   known accepted-write case before continuing. **[M]**
3. Through the AOP mapping of `0x202210000`, read EDSCR, write exactly one `0xd503201f` (`nop`) to
   EDITR `+0x084`, then read EDSCR again and publish the result in the shared command page. Do not
   touch DLR, general registers, IORVBAR or protected DRAM in this test. **[I]**
4. CPU1 retains the known halt/restart control regardless of the result. If the AOP faults, leave
   CPU0 held and reboot rather than releasing a possibly pending error; no persistent state was
   changed. **[I]**

Pass means EDSCR error bit 6 remains clear and the instruction-complete/ready state advances. Only
then test the ordinary DTR sequence to read `DLR_EL0`, followed by a write/readback of the known
pre-lock reload address. If those pass, the real flight replaces that address with the staged m1n1
physical entry and restarts CPU0. **[I]** No sleep or KTRR bypass is then needed: CPU0 was already
stopped before its KTRR writes.

This route is deliberately ranked as cheap, not likely. Arm documents an on-chip debugger such as a
second PE as using the memory-mapped external-debug interface, which is the interface CPU1 already
used. Bonobo reaches a different view through DAP AP 1 (`dbgbase 0xc2010000` / `0xc2110000`), whereas
our A10 alias is `0x202210000`; AP-1 addresses are not established SoC physical addresses that the
AOP can map. **[P]+[I]** More importantly, in state L the CPU1 write already reaches EDITR and the
core itself reports EDSCR.ERR, so a different requester is unlikely to repair it. The one-NOP test is
still worthwhile because it settles the only requester-ID hypothesis without a takeover flight.

Public references:

- <https://support.arm.com/documentation/102120/0101/External-debug?lang=en>
- <https://raw.githubusercontent.com/lambdaconcept/bonobo-configs/master/t8010.cfg>

### Hybrid B: use debug as a fail-closed catch around event 7

If the AOP-to-EDITR NOP fails, the debug controls still make the event-7 route safer and
deterministic: **[I]**

1. Stage m1n1 and use the AOP to replace event 7's two IORVBAR data values as described below.
2. Arm halt-after-reset for CPU0 before entering system sleep. Whether that level survives the deep
   power transition is **[U]** and must be logged; the AOP entry hook may be able to arm it later if
   ordering permits.
3. On wake, event 7 installs the chosen IORVBAR. CPU0 enters debug state at its first instruction
   instead of racing through the reset vector.
4. The return-side AOP hook reads IORVBAR, the halt acknowledge and the relevant locks into retained
   memory. If and only if IORVBAR equals the staged m1n1 vector, it writes halt-register restart bit
   30. CPU0 then executes m1n1's first instruction with KTRR still clear. A mismatch remains held or
   is restarted only when the register is exactly the verified stock vector.

This does **not** make a refused write to locked event-7 SRAM succeed. It removes the race and gives
the first real redirect a verification point before any AP instruction executes. It also avoids
depending on a jailbroken userspace process resuming after sleep; the matching firmware provides the
return-side AOP callback. **[B]+[I]**

### Hybrid C: measure the wake window while the AP is held

If the event-7 SRAM write is refused, arm the same catch and make the two AOP hook invocations log,
without modifying them: AMCC lock, reconfiguration lock, CPU0/CPU1 IORVBAR, halt state and a
monotonic timestamp. **[I]** That directly answers whether the return callback ever observes:

- AMCC writable, allowing a reset-vector patch before a second reset;
- IORVBAR unlocked, allowing a direct reset-vector-register write; or
- reconfiguration SRAM unlocked after consumption, useful only for the *next* sleep.

Debug only widens these windows; it does not change any permission. If both AMCC and IORVBAR are
already locked at every return-side sample, this fallback is closed. No timing variants should be
tried after that result. **[I]**

### Phase A: fail closed

Run `a10-krw aopcheck`. It performs device reads only (apart from the temporary user PTE mappings
already used by the probe) and checks: **[S]**

- the exact firmware signature, target and relative veneer;
- the live TTBR0/TTBR1 values and a consecutive pair of unused TTBR0 descriptors;
- whether the veneer and TTBR0 pages are outside iBoot's configured reconfiguration lock range;
- all eight live reconfiguration sequence addresses; and
- event 7's bytecode, including the exact physical data slots for both IORVBAR writes.

Any mismatch aborts. The command does not patch AOP SRAM, an AOP PTE, the sequence or IORVBAR.

### Phase B result: the missing permission is absent

Reuse Trigon's two-page design: one shared DRAM command/shellcode page and one physical target
mapping. Install only the two previously-zero PTEs; do **not** copy Trigon's broad
`aop_set_ttbr0_rwx()` step, which relaxes every existing valid TTBR0 mapping and is unnecessary for
the new executable page. Redirect the unique veneer only after the live values match, wait for the
hook to report ready, then restore the pointer and both exact PTE values. First target a 32-bit
aligned padding word after event 7's parsed end marker but still inside the locked range. It is
eligible only if the parsed extents of all eight sequences and the table prove that the word belongs
to none of them; otherwise this test aborts. The live run selected the unused/uninitialized event-3
word at `0x210ed8300`. The AP control write was rejected; the hook then executed, read the word and
completed a same-value write, but its different-value AOP write was also rejected. The original word
remained present and hook cleanup passed. **[M]** This cleanly rejects an ordinary AOP-master bypass
of the asserted SRAM lock without modifying a command consumed by the reconfiguration engine.

The next work therefore retains the proven AOP execution primitive and measures the later
power-state callback relative to reconfiguration replay and IORVBAR locking. A direct IORVBAR write
in a measured unlocked window is the principal AOP fallback; guessing timing variants is not. **[I]**

### Phase C: conditional one-shot flight

1. Allocate/pin retained DRAM, copy the m1n1 reset trampoline and payload, and clean it to PoC.
2. Use only a primitive proved by the remaining ladder: a direct IORVBAR write in a measured
   unlocked callback window, a sequence value installed before lockdown, or a separately-proved
   non-AOP writer. The after-lock event-7 edit is no longer a candidate.
3. Keep the bounded AOP return hook as the autonomous verifier/controller where useful: sample the
   selected vector and locks, restore the veneer, and release a held CPU only on the exact expected
   value. Its temporary PTEs and backing pages remain reserved until m1n1/Linux proves the AOP has
   left the hook and clears them, or deliberately reloads the AOP.
4. Enter m1n1 once; iOS is not expected to resume.

The remaining warm-entry work is ordinary m1n1 hygiene: a physical reset stub, known stack,
DAIF/cache/TLB cleanup, retained payload, and no dependence on iOS virtual addresses. **[I]**

## 6. What was completed

- Added `scripts/kpp/a10-aop-offline.py`. It reproduces Trigon's exact scans, requires unique
  matches, validates the SRAM/TTBR bounds, and round-trips the veneer redirection arithmetic. **[S]**
- Added and strictly compiled `scripts/kpp/aop-recfg-read.c`, which has no write path. Its live A9
  run validates the event-7 parser and both IORVBAR slots while clearly reporting that Pongo left the
  SRAM lock unset. **[S]+[M]**
- The offline scan passes on the matching 18A8395 image. The file correctly reports that TTBR0 is
  zero-filled on disk and runtime PTE availability is a live-only fact. **[B]**
- Added the read-only `aopcheck` and `sleepwatch` commands to
  `tools/ios-kpp-probe/a10-krw.m`; strict syntax checking passes. Its AOP-SRAM 64-bit values are now
  read as pairs of aligned 32-bit transactions, matching the recovered Apple loader contract. **[S]**
- Built and ad-hoc signed `build/kpp/iphone7/a10-krw`, SHA-256
  `c34c9a1a7024506d4c7366ac6702c4db9e5cd118336f97a758106e3300f8f9cd`. **[B]**
- Saved names/comments for the matching AOP power-state worker, transition manager and veneer calls
  in its Ghidra project. The matching XNU reset/WFI and iBoot reconfiguration functions were also
  decompiled for this result; their exact addresses and semantics are recorded above rather than
  relying on session-local labels.
- Built and installed a paid-development-signed iOS 14 Trigon lab app. On D101/18A8395, its live
  inventory, reversible shared-DRAM hook and cleanup all passed. **[M]**
- Ran both AP and AOP-originated different-value writes to the automatically-selected inert locked
  word. Both were rejected and the original remained intact; this closes only the after-lock SRAM
  edit. **[M]**
- The first CPU-debug read attempt caused an immediate reset/disconnect while using the unvalidated
  `0x403` normal-memory descriptor. No completion record exists, so it is recorded as inconclusive,
  not as an AOP/debug denial. **[M]**
- Added modes 6 and 7 to validate Apple's live wrapper device descriptor and then read CPU0
  IORVBAR. Mode 7 uses a test-only ARM `LDRD` extension rather than two separate callbacks; the
  architecture may still unpack it into two word transactions. The original A9 payload remains
  byte-for-byte unchanged. `scripts/kpp/check-aop-read64-shell.py` reassembles
  the extension and proves it byte-identical to the embedded words on every build. The assembled
  read64 payload SHA-256 is
  `8ba0c418068bf82d1825c40bc3cb93752a4186fba27c9161f72664830bbc09bf`. EDITR uses the same validated
  device attributes and cannot run if that source is absent. **[S]+[B]**
- Corrected mode 3 to use only the measured answering CPU0 debug block at `0x202210000`.
  `0x202310000` aliases CPU0 on retail T8010 and is not a CPU1 block; the old draft comment was
  wrong. The mode still never halts or restarts a core and refuses the NOP unless CPU0 is already
  halted at EL1 with ITR ready and ERR clear. **[M]+[S]**
- Added mode 8, a bounded LR/r0/r1-only wake trace. Its ARM overlay preserves every byte of the
  working command payload at `0x004..0x1cb`, records the two exact caller LRs in one data-cache
  line, tail-calls Apple's original target, and waits for an ordered deep-entry/return pair before
  restoring the veneer and PTEs. `scripts/kpp/check-aop-trace-shell.py` reassembles the source and
  proves it byte-identical to the embedded words on every build. The overlay SHA-256 is
  `b6f62f138c3ec474b4b818708ecf7ab4ae57e448696ea62b1b947a1e278d4887`. **[S]+[B]**
- The final rebuilt signed binary is SHA-256
  `9c5113652eb33d7ea8665523e05e17f737eaebd94b97f99d408886a003f860e0`; the IPA is
  `f04661b60c5e6e219d0f739dcaaccc0f810831c6a12caa8460bba9a68a610909`. **[B]**

## 7. Remaining evidence gates

1. **[M, complete]** Exact live inventory, free PTE pair, lock placement and both event-7 slots.
2. **[M, complete]** Reversible AOP shared-DRAM execution and full pointer/PTE cleanup.
3. **[M, complete negative]** Ordinary AOP writes do not bypass the asserted reconfiguration-SRAM
   lock.
4. **[U]** Mode 6: existing wrapper VA and a temporary alias made with the copied `…447` device
   attributes both return the same wrapper identity.
5. **[U]** Mode 7: after gate 4, the AOP can read CPU0 IORVBAR with one aligned `LDRD` instruction
   without a fabric reset; this does not prove a single 64-bit bus access.
6. **[U]** Only after gates 4-5, retry the one-NOP AOP-to-EDITR discriminator with a core already in
   the required halted/ready state.
7. **[U]** Mode 8 first proves that the bounded resident hook observes an ordered deep-entry/return
   pair across a real sleep while recording only LR/r0/r1. A later sampler may add read-only
   IORVBAR/AMCC/lock state once this lifecycle rung passes.
8. **[U]** Select and fly the smallest proved redirect into retained m1n1; no after-lock event-7
   mutation is permitted.

The signed artifacts for gates 4-6 are built. The phone must first return from the reset/offline
state; no live action is attempted while it is absent from USB.
