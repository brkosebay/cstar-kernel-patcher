# Swarm 2 — A10 pre-KTRR debug/reset adversarial synthesis

Date: 2026-12-13. Research only: no phone, no source edit, no flight.
Target: iPhone9,3 / D101AP / T8010 / iOS 14.1 18A8395.
Inputs read first: `AGENTS.md`, `docs/kpp/A10-WARM-JUMP-LEDGER.md`,
`docs/kpp/research/lane7-historical-a10-primitives-20261213.md`,
`docs/kpp/experiments/a10-debug-fabric-aliases-lane3-20261213.md`,
`docs/kpp/experiments/a10-debug-inbound-20261127.md`,
`docs/kpp/experiments/a10-ktrr-locked-20261126.md`,
`third_party/xnu-8796.141.3/osfmk/arm64/{dbgwrap.c,cpu.c,proc_reg.h}`,
`build/m1n1-armv7-a6/src/smp.c`, `third_party/project-cascadia/tools/cpudbg.c`.
The exact 18A8395 kernelcache was read in the shared Ghidra project
`build/ghidra-iphone7-kc-141-live` (`:8784`); the exact 18A8395 iBoot was
loaded as a raw image in `build/ghidra-iphone7-iboot18raw` (`:8777`); the
19H422 iBSS control is in `build/ghidra-iphone7-ibss` (`:8782`). No REA, no
Hopper, no phone.

Marks: **[M]** a device measurement already in this project; **[B]** read in
the named 18A8395 binary here (Ghidra address/offset); **[S]** local or
public source; **[A]** Arm architecture; **[I]** inference; **[T]** proposed
test. Nothing here is promoted to `PROVEN`.

Goal of this lane: one pre-KTRR CPU0 PC redirect into retained m1n1 from the
measured debug/reset primitives, **without re-proposing the closed EDITR
route as the candidate**. The ordinary reset vector has no writable pre-lock
redirect (lane 7); the edit/DLR route is closed in states L and R; post-lock
private-DRAM execution is closed. The synthesis therefore has to answer one
question: *is there a non-EDITR way to change the reset PC or a pre-lock
exception return?* The answer is narrow: **the IORVBAR reset-vector register
is the only non-EDITR PC control point that can exist on this SoC**. The new
work in this note is the exact 18A8395 evidence that IORVBAR is a normal
readback-verified 64-bit register, the exact lock-clear test, and the
`EDPRCR.CWRR` warm-reset primitive that was flagged untested by the earlier
A10 study. The debug-fabric families (DTR/DCC, exception injection,
breakpoints/watchpoints, CTI, vector catch, PC sample) are re-evaluated and
shown to be halt/receipt tools, not redirects.

---

## 0. Answer first

1. **The only architectural non-EDITR PC change is the reset-vector fetch.**
   On A10 the core's PC can be set by a reset (from IORVBAR), by an exception
   return (ELR), or by instruction execution. EDITR is closed. There is no
   memory-mapped PC/DLR, no PC-sample write, and no exception-injection
   register on a v8.0 unit. The reset vector is the only remaining control
   point.
2. **18A8395 iBoot proves IORVBAR is a normal 64-bit read/write register at
   boot.** `FUN_00006f60` (image offset `0x6f60`) builds
   `addr & ~0x7ff | 1`, writes both `{0x202050000, 0x202150000}` from the
   table at `0x69cb0`, executes a DSB, and then *verifies the readback*:
   `(*puVar3 & 0xfffffff) == uVar2`, otherwise it panics. There is no fuse,
   no one-way gate, and no secure-monitor call in that path. The lock bit is
   the only software-visible gate. **A same-value write with bit 0 cleared
   has never been flown and is the smallest decisive test in this lane.**
3. **The lock bit is still expected to be the blocker.** The AOP/iBoot
   convention and m1n1's own `RVBAR_LOCK` check treat it as one-way. The
   honest probability that an EL1 64-bit write clears it is about 10 %
   (5–15 %), not the <2 % of the earlier "IORVBAR-side games" estimate: that
   estimate assumed the lock semantics, while the 18A8395 iBoot readback is
   direct evidence that the register itself is writable and reports what was
   written.
4. **`EDPRCR.CWRR` (offset `0x310`, bit 1) is a new, untested reset
   primitive.** The project's own A10 note already named it ("warm-reset
   request … the offset exists, the function is [ARM] and untested"); the
   local A5 debug tool uses exactly this bit. It gives a deterministic
   pre-KTRR reset without the idle/WFI race. The architecture says a warm
   reset resets the core but not the debug logic; whether this is true on
   A10, and whether the halt-at-reset bit survives, is an inference until
   T2/D1. It does not change PC by itself. It is the enabler for candidate B
   (write IORVBAR in the reset window) and for the *diagnostic* D1 (retry
   one EDITR `nop` in the warm-reset state), which is explicitly not counted
   as a non-EDITR candidate.
5. **Everything else is 0 % for a redirect.** DTR/DCC is data only;
   exception injection is absent on v8.0 and would vector to the reset page
   anyway; breakpoints/watchpoints/CTI/vector catch only halt; the PMU
   `PMSR` is read-only; `ELR_EL1`/`ERET` post-lock cannot fetch m1n1 because
   of the KTRR physical-fetch rule; the per-core `+0x30/+0x38/+0x2030`
   tuning words have no PC semantics.
6. **Ranked probabilities for the target event** (details in §6):
   - A. IORVBAR lock clear + trampoline/m1n1 + CWRR: **8–12 %**;
   - B. IORVBAR lock becomes clear in the CWRR reset window: **3–5 %**;
   - C. post-lockdown monitor `SMC 0x800`: **1–2 %**;
   - D. Fender/SmartIO PIO to IORVBAR: **2–3 %**;
   - E. VBAR preservation + synchronous exception injection: **1 %**;
   - F. CWRR + EDITR diagnostic (reopens EDITR): **8–10 %**, excluded from
     the non-EDITR total but worth one flight only if the orchestrator wants
     to settle the debug-unit question;
   - overall non-EDITR: **~12 % (9–16 %)**.

---

## 1. Fixed facts and what is not reopened

The ledger's fixed set is assumed, not re-derived:

- CPU0 can be caught at the qualified reset state and restarted **[M]**.
- The ordinary reset vector has no writable pre-lock branch target. Before
  the KTRR lock it reads only `lockdown_done`, `ctrr_begin`, `ctrr_end`, and
  two immutable `__pinst` words; the only writable input is a `cbz` hang
  gate **[B]** (lane 7 §1).
- Post-lock saved-context ROP works, but it can only execute protected XNU
  text; a private-DRAM fetch after the lock faults with `ESR 0x8600000f`
  **[M]**.
- Direct EDITR instruction execution is closed in states L and R; the
  DLR/PC write is only reachable through an injected `msr DLR_EL0` **[M]**.
- The AMCC RosRgn covers the reset-vector page; the GFX/Fender locked-range
  store is rejected **[M]**; the PMP-at-P0 IORVBAR window is too late **[M]**.

Not reopened here: direct EDITR injection as the proposed mechanism; GFX/
Fender requester variants aimed at the debug aperture; PMP/AOP event-7
IORVBAR writes; private-DRAM execution after the lock; `dmaFail`/Gallium;
re-porting Trigon/libkrw. The CWRR diagnostic is deliberately separated in
§3.2/§4.6 so it cannot be mistaken for a non-EDITR candidate.

---

## 2. Exact 18A8395 code

### 2.1 XNU debug code — the only PC path is EDITR/DLR

The release kernelcache is stripped, but the functions are identifiable by
their exact XNU source shape and by their callers. The relevant 18A8395
addresses:

| Function | Address | What it does |
| --- | --- | --- |
| `ml_dbgwrap_halt_cpu` | `0xfffffff007273a30` | `*(u64 *)(cpu_data+0x1c0) = 0x80000000` (UTT+0), then polls UTT bit 28 (DBGACK) with a timeout. 18A8395 cpu_data offsets: ED `+0x1a8`, XNU's `CORESIGHT_PMU` slot `+0x1b8`, UTT `+0x1c0`; the older `+0x1a0/+0x1b8` figures are a different build. |
| `ml_dbgwrap_halt_cpu_with_state` | `0xfffffff007273b88` | Writes `0xc5acce55` to `ED+0xfb0`, halts, checks `EDPRSR+0x314` bit 5 (OSLK), then injects instructions and reads the DTR. |
| `ml_dbgwrap_stuff_instr` | `0xfffffff007274144` | `str w1,[ED+0x84]`; polls `EDSCR+0x88` bit 24 (ITE); on bit 6 (`ERR`) writes `4` to `ED+0x90` (EDRCR.CSE); max 16 retries. |
| `configure_coresight_registers` | `0xfffffff007272694` | Maps ED (+0), the PMU block (+0x20000) and (debug-fused only) the UTT (+0x30000) from `coresight-reg` or `cpu_regmap_paddr`; writes the EDLAR key. The architectural CTI offset is +0x10000; this code does not map it here. |
| `cpu_machine_idle_init` | `0xfffffff007272d78` | Reads `/chosen/effective-production-status-ap`; sets `coresight_debug_enabled` only when the value is 0; sets the `start_cpu`/`resume_idle_cpu` physical addresses. No `MONITOR_SET_ENTRY` SMC appears in this function. |
| KTRR/AMCC lockdown | `0xfffffff007271db8`, `0xfffffff007276930` | Post-boot lockdown: `UnkSytemRegWrite(3,4,0xf,2,3/4/2)` with the live `ctrr_begin/end`, AMCC lock writes, TLBI. Not a per-reset path. |

The **PC read** in `ml_dbgwrap_halt_cpu_with_state` is exact and worth
quoting because it disproves every "memory-mapped PC sample" idea:

```text
0xfffffff007273f6c  mov  w9, #0x4512
0xfffffff007273f70  movk w9, #0xd53b, lsl #16   ; 0xd53b4512 = mrs x18, DSPSR_EL0
0xfffffff007273f74  str  x8, [x19, #0xf8]
0xfffffff007273f78  orr  w1, w9, #0x20          ; 0xd53b4532 = mrs x18, DLR_EL0
0xfffffff007273f80  ... call ml_dbgwrap_stuff_instr
0xfffffff007273f94  mov  w1, #0x412
0xfffffff007273f98  movk w1, #0xd513, lsl #16   ; 0xd5130412 = msr dbgdtrtx_el0, x18
```

The value then appears in `EDDTRRX (0x80)` / `EDDTRTX (0x8c)`. The CPSR is
read the same way through `mrs x18, DSPSR_EL0` (`0xd53b4512`). There is no
readable PC register in the block: the 18A8395 code itself uses an injected
`mrs` because the architecture has none. The only PC **write** is the
architectural pair `msr DLR_EL0, x18` (`0xd51b4532`; the A9 flight used
`0xd51b4521` for `x1`), and it requires the same instruction transfer.

The 18A8395 `configure_coresight_registers` also shows why the retail
kernel never unlocks the UTT: the production status is 1, `coresight_debug_enabled`
stays 0, and the UTT mapping is skipped. The block still answers to manual
mapping (the project's measurements), so this is a kernel policy, not a
hardware absence.

### 2.2 18A8395 iBoot — IORVBAR is a normal readback-verified register

The exact 18A8395 iBoot image is
`build/firmware/iphone7/iboot-18A8395/18A8395__iPhone9,3/Firmware/all_flash/iBoot.d10.RELEASE.im4p.dec`
(SHA-256 `cffb13287da7c89acfed841e0354176ddb7ef606a1aa555e3908840200f9f471`).
Loaded as a raw AArch64 image at base 0 in the shared Ghidra project. The
IORVBAR writer is `FUN_00006f60` at image offset `0x6f60`:

```c
void FUN_00006f60(ulong entry)
{
    ulong v = entry & 0xfffffffffffff800 | 1;
    for (int i = 0; i < 0x10; i += 8) {
        ulong *p = *(ulong **)((char *)&DAT_00069cb0 + i);
        *p = v;
        dsb();                          /* thunk_FUN_000005c4 */
        if ((*p & 0xfffffff) != v)
            panic(...);                 /* FUN_000252ac */
    }
}
```

The pointer table at `0x69cb0` is exactly `{0x202050000, 0x202150000}`
(CPU0/CPU1 IORVBAR), and the single caller is `FUN_0001770c` at `0x1770c`,
the boot-to-Darwin path, which passes `_DAT_00091300 & ~0xfff` (the kernel
entry page). The helper writes both CPUs with lock bit 1 and **verifies the
readback**. No per-core-idle caller exists in this image; the AOP wake path
is the separate system-sleep writer (old note) **[B]/[I]**.

Consequences:

- The register is a normal 64-bit read/write register at boot. A hardware
  write-once fuse is not visible in the code; the bit-0 lock is the only
  gate.
- The iBoot helper's readback mask is `0xfffffff` (bits 27:0), i.e. the
  low address bits plus bit 0. PongoOS documents the full layout as bits
  [35:11] = address, bit 0 = lock, bits [63:36] = an unexplained read-only
  tag. A safe write preserves the tag and changes only bits [35:11] and
  bit 0.
- The 19H422 iBSS control (`:8782`, `FUN_1800b5c10`) is the same function
  with the same write/readback shape; the 18A8395 helper is the exact
  target-build evidence.

### 2.3 PMGR/reset code — a trigger, never an address

- m1n1's `smp_start_cpu` (`build/m1n1-armv7-a6/src/smp.c:114-180`) starts a
  core with `write32(pmgr + 0x4, 1 << (4*cluster+core))` and
  `write32(pmgr + 0x8 + 4*cluster, 1 << core)`; the start block is
  `0x20e0d4000` on this family. There is no address field: the core starts
  at IORVBAR.
- XNU's sleep path (`cpu_sleep`/`ml_arm_sleep`) clears `EDPRCR` bit 0 before
  the WFI so the core may power down, then enters the deep WFI with
  `CYC_OVRD`; on A7–A11 the core restarts at RVBAR/IORVBAR, not at the
  instruction after WFI **[S]/[A]**. The A10 note measured the same reset
  shape **[M]**.
- The AOP reconfig engine rewrites IORVBAR on **system** sleep/wake
  (event-7, locked AOP SRAM) **[M]/[S]**. A core idle reset or an
  `EDPRCR.CWRR` warm reset does not go through the system-sleep reconfig
  path, so no AOP event is expected; the register value written before the
  core reset should be the value the core fetches **[I]**.

### 2.4 The exact pre-lock window (18A8395)

`LowResetVectorBase` is at VA `0xfffffff007138000`, image offset `0x134000`;
the mode-1 event-7 IORVBAR value is `0x8037b0001` and the vector PA is
`0x8037b0000` (kernel physical base `0x802470000` + `0x134000`) **[M]**. The
P0/PMP register read in a different boot was low-32 `0x033e8001`; the two
agree on the page-base-plus-lock shape, not on the slide. The page entry at
+0x0 is `b reset_vector`; the reset
code at +0x400 does:

```text
+0x400  msr oslar_el1, xzr
+0x404  msr daifset, #0xf
+0x408..+0x42c  two __pinst permission sequences
+0x430  adrp x17, ...; ldr w17, [x17, #0xe98]   ; lockdown_done, WRITABLE
+0x438  cbz w17, .                              ; zero => spin forever
+0x43c  ldr x17, [ctrr_begin]                   ; RO, AMCC
+0x44c  ldr x19, [ctrr_end]                     ; RO, AMCC
+0x45c  msr s3_4_c15_c2_3, x17                  ; KTRR_LOWER
+0x460  msr s3_4_c15_c2_4, x19                  ; KTRR_UPPER
+0x464  mov x17, #1
+0x468  msr s3_4_c15_c2_2, x17                  ; KTRR_LOCK  <-- window ends
```

The only pre-lock read outside the AMCC range is the `lockdown_done` word;
its only consumer is `cbz -> self`. The post-lock handler is validated to
exactly `resume_idle_cpu` or `start_cpu`. This is lane 7's exact result and
is not re-derived here. The practical consequence: a reset-vector redirect
must happen **before +0x468** and cannot be a data write into the vector's
inputs; it has to replace the vector itself (IORVBAR) or change the PC by a
debug primitive (closed).

---

## 3. Mechanism analysis

### 3.1 A. Direct IORVBAR lock-clear + reset (primary non-EDITR candidate)

**Mechanism.** If bit 0 of CPU0's IORVBAR can be cleared from EL1, write the
physical address of a page containing a trampoline (or m1n1's entry branch),
then reset CPU0 with `EDPRCR.CWRR`. The core fetches the first instruction
from that page with the MMU off and KTRR clear; the vector at +0x468 never
runs. No EDITR, no AMCC write, no private page after the lock. The
trampoline can write a DRAM cookie and spin, which proves the redirect even
before m1n1 is staged.

**Why this is not a re-run of the closed IORVBAR routes.** The closed routes
were (a) the AOP/event-7 write, which happens before the AP can observe an
unlocked value, and (b) the PMP-at-P0 sample, which is already late. This
candidate is a direct EL1 access to the register, on a core reset that does
not involve the AOP. It is also not the closed "AMCC locked-range write":
the target is a CPU implementation register, not DRAM, and the reset vector
page is not written.

**The exact gate.** A same-value 64-bit write with bit 0 cleared:

```c
u64 v = *(volatile u64 *)0x202050000;          /* live value, e.g. 0x8037b0001 */
u64 w = v & ~1ULL;                             /* only the lock bit changes */
*(volatile u64 *)0x202050000 = w;
__asm__ volatile("dsb sy; isb");
u64 r = *(volatile u64 *)0x202050000;
/* PASS iff (r & 1) == 0; FAIL iff r == v (ignored) or a PIO panic. */
*(volatile u64 *)0x202050000 = v;              /* restore if the readback changed */
__asm__ volatile("dsb sy");
```

This is the **smallest decisive test** for the whole IORVBAR family and it
requires no reset. It is crash-only in the sense that the CPU-complex page
may reject the write with an L2 PIO error; in that case the panic address is
the receipt.
A 64-bit access is mandatory: iBoot and m1n1 both use 64-bit stores, and the
old PMP read was 64-bit. Do not try a 32-bit half-write.

**If the readback shows the lock clear**, the redirect write is:

```c
u64 v = *(volatile u64 *)0x202050000;
u64 np = (v & ~0xFFFFFF800ULL) | (tramp_pa & 0xFFFFFF800ULL);
np &= ~1ULL;                                   /* bits [35:11] address, bit 0 lock */
*(volatile u64 *)0x202050000 = np;
__asm__ volatile("dsb sy; isb");
```

The mask `0xFFFFFF800` is bits [35:11]; it preserves the read-only tag in
bits [63:36]. The trampoline page must be at least 2 KiB aligned (4 KiB is
safer); the core starts at offset 0 of the page.

**The reset.** `EDPRCR.CWRR` (bit 1) or the proven idle reset. CWRR is
preferred because it is immediate and does not race the idle path. If the
core is parked/held, CWRR resets it; if the halt-at-reset bit 29 survives,
the core stops at the trampoline's first instruction and can be restarted
with bit 30. If bit 29 does not survive, the core simply runs the
trampoline, which is the intended outcome.

**Probability.** P(lock clear) ≈ 10 % (5–15 %). P(reset fetch/reach the
trampoline | lock clear) ≈ 85–90 % (CWRR accepted, debug unit/reset
coherent, trampoline fetched). Overall **8–12 %**. The prior <2 % estimate
was for a different premise (an unlocked window without a direct write);
this test is the missing measurement.

### 3.2 B. IORVBAR in the CWRR reset window (and the CWRR primitive)

`EDPRCR` is at `ED+0x310`. Bit 1 is `CWRR`, the Core Warm Reset Request
**[A]**. The local A5 debug tool uses exactly this bit:

```c
wr(LAR, 0xc5acce55);
wr(PRCR, rd(PRCR) | (1u << 1));   /* DBGPRCR.CWRR */
```

and the A10 note already flagged "ED+0x310 bit 1; the offset exists [B], the
function is [ARM] and untested". The write is a request; the bit reads as 0,
so a readback cannot confirm it. The confirmation is the core reset itself
(and, if bit 29 is armed, the reset-catch halt).

**Why it matters.** CWRR gives the program a deterministic pre-KTRR reset
without waiting for CPU0 to idle. The architecture specifies that a warm
reset resets the core without resetting the debug logic; if that holds on
A10, it produces a state that has never existed in the EDITR tests: state R
was reached by an idle power-down, state L is a post-reset loop. CWRR may
give a fully-powered reset catch.

**The combinations:**

| Write | Meaning | Candidate or diagnostic |
| --- | --- | --- |
| `EDPRCR = 2` | CWRR only | reset trigger, no redirect |
| `UTT = 1<<29`, then `EDPRCR = 2` | halt-after-reset + warm reset | deterministic state R; timing fix |
| `EDPRCR = 1` before CWRR | CORENPDRQ, no power-down request | diagnostic: keep debug logic alive |
| `UTT = 1<<29`, `EDPRCR = 2`, then one EDITR `nop` | warm-reset state + instruction transfer | D1, reopens EDITR; not counted |
| IORVBAR write, then `EDPRCR = 2` | redirect | B, the non-EDITR candidate |

`CORENPDRQ` (bit 0) is the bit XNU clears before sleep to allow power gating
(`cpu.c` comment: "Grab debug lock EDLAR and clear bit 0 in EDPRCR, tell
debugger to not prevent power gating"). Setting it may keep the core from
powering down; a warm reset is not a power-down, so the first CWRR test
should leave bit 0 at 0 (the reset default) and only add it if the reset
does not happen.

**Probability.** P(CWRR accepted/reset observed) ≈ 80 % (the register is
architectural and the block is manually mapped; the risk is a production
gate or a rejected PIO). P(IORVBAR becomes writable only after the warm
reset) ≈ 5 %; combined with the reset/fetch probability, **3–5 %** for B.
P(EDITR works in the warm-reset state) ≈ 10–15 %; combined with CWRR this
is **8–10 %** for F, which is a diagnostic and is not counted in the
non-EDITR total.

### 3.3 C. Post-lockdown monitor `SMC 0x800` (low)

XNU's public `machine_routines.c` calls `MONITOR_SET_ENTRY` (SMC `x0=0x800`,
`x1=phys(LowResetVectorBase)`) at boot, and `MONITOR_LOCKDOWN` (`x0=0x801`)
later. The A10 note says the monitor is outside the kernelcache and its
IORVBAR behavior cannot be recovered from the kernel artifact. No SMC
appears in the 18A8395 `cpu_machine_idle_init`/bootstrap functions examined,
so this build may not expose the call at all; the 16.7.10 `0x72d859c` site
is a different build. If a post-lockdown `SMC 0x800` is still accepted, it
could rewrite IORVBAR with secure privilege, which would bypass the EL1
lock. If the monitor enforces lockdown, it will refuse or panic. **1–2 %**;
do not spend a flight unless a 18A8395 SMC site or monitor gadget is found.
Crash-only.

### 3.4 D. Fender/SmartIO PIO to IORVBAR (low)

The corrected Fender flight proved the requester can issue an exact 4-byte
Device PIO to `0x202210084`, but the L2 rejects it as
`addr map hole/size mis-match from snoop`. IORVBAR is at `0x202050000`, a
different aperture in the same CPU complex. The L2 map may reject an
external store there for the same reason, but this is a different address
and has not been measured. A **read** of IORVBAR through Fender is a cheap
discriminator (if the read is rejected, the write is dead); a **write** is
crash-only and should only be a same-value write after a passing read.
SmartIO (lane 4) has the AOP/PMP fabric authority and might be a better
requester; its next gate is the AOP wrapper read, not IORVBAR. **2–3 %** for
Fender, **<2 %** for SmartIO; hand-off, not a primary.

### 3.5 E. VBAR preservation + exception injection (very low)

The A10 debug unit is v8.0: `EDDEVARCH = 0x09106a15` in the measured dump
and the block decode says "version-8.0 processor debug unit". The
exception-injection register (`EDEIR`) is an Armv8.4 feature and is not in
the 18A8395 register map; `EDECR` reads 0 on this unit (the standard
single-step/vector-catch enables are not implemented). The only exception
controls are breakpoints/watchpoints (halt) and EDECR vector catch (halt).

Even if an exception could be injected, it would vector to `VBAR_EL1`.
On reset, VBAR is loaded from RVBAR/IORVBAR (the reset page) **[A]/[I]**;
the pre-lock vector's exception stubs are `b .` at
+0x200/+0x280/+0x300/+0x380, and the vector masks DAIF at +0x404
(`msr daifset,#0xf`). An IRQ/FIQ/SError is either masked or vectors to a
reset-page hang stub; a synchronous exception would be needed, and nothing
in the pre-lock window can raise one. A warm reset preserving VBAR_EL1 is
untested and unlikely; even if it did, there is no synchronous source.
**1 %**. Crash-only; do not build.

### 3.6 F. Breakpoint/watchpoint, CTI, vector catch (0 % for redirect)

- The unit reports 6 breakpoints and 4 watchpoints (`+0xd28 = 0x10305f06`).
  External `DBGBVR/DBGBCR` can halt the core at a chosen address, e.g. the
  KTRR lock at +0x468, giving a deterministic pre-lock halt. It cannot
  change PC: a breakpoint is taken before the instruction, DLR holds the
  breakpoint address, and restart re-executes it. XNU's `MDSCR.KDE` is
  cleared and panics if it survives; that closes the architectural
  self-hosted breakpoint route.
- CTI/cross-trigger can only request halt/restart; it has no address or PC
  field. XNU's comment says the cross-trigger block is absent on production
  chips.
- Vector catch (`EDECR.VC`) would halt on an exception; it does not inject
  or redirect. EDECR reads 0 on this unit.

These are timing/receipt tools for other candidates, not redirects. **0 %**.

### 3.7 G. DTR/DCC and PC sample (0 % for redirect)

The 18A8395 `ml_dbgwrap_halt_cpu_with_state` uses `EDDTRRX (0x80)` /
`EDDTRTX (0x8c)` for x0–x30, fp, lr, sp, PC and CPSR. The DTR is a data
channel; the ARMv7 DCC is the same idea. There is no PC field in the DTR
path. The only PC read is `mrs DLR_EL0`; the only write is `msr DLR_EL0`,
both through the instruction register.

The one DTR path that touches memory is the debug unit's memory-access mode
(`EDSCR.MA`, bit 20). With MA=1 a DTR write makes the core perform a store
to `[x0]` and post-increment x0, and a DTR read performs a load. That is a
store alias, not a PC write, and it is not usable here for three reasons:
(i) the target address must already be in x0; at the pre-lock reset halt x0
is the permission constant left by the vector, not IORVBAR, and setting x0
requires an instruction (EDITR) or an exception, both closed; (ii) the A10
MA mode is unproven in every measured state, and XNU clears MA before
injecting because with MA=1 every EDITR write sets ERR; (iii) the A10
refuses the instruction-transfer class entirely in the measured held states,
so the MA mode's internal load/store is the same class under another name.
DTR/DCC remains **0 %** for a redirect.

The Armv8 PMU `PMSR` snapshot can capture a PC on a counter overflow and is
read-only; it is useful to observe the pre-lock window, not to write PC.
There is no memory-mapped PC sample/write register in the 18A8395 block.
**0 %**.

### 3.8 H. `ELR_EL1` / `ERET` post-lock (0 % for pre-lock m1n1)

The saved-context ROP can write `ELR_EL1` and execute an `eret` gadget in
protected XNU text, but the target is fetched with KTRR already locked. A
DRAM target faults with `ESR 0x8600000f`; only the locked XNU executable
range is fetchable. The reset vector uses `blr x0` validated to exactly
`resume_idle_cpu`/`start_cpu`, not ELR. There is no pre-lock `eret` from
which to return to m1n1. **0 %**.

### 3.9 I. Per-core `+0x30/+0x38/+0x2030` tuning words (<1 %)

The iBoot 18A8395 tunable tables write `+0x30` (fields 62:60, bit 25),
`+0x38` (bit 44) and `+0x2030` (bit 3) in the block next to IORVBAR. They
are chip-revision tuning values, not a debug/PC interface; no source names
them as an execution control, and writing them blind on a live core is a
crash with no expected redirect. **<1 %**; not a candidate.

---

## 4. Exact sequences and smallest tests

All tests run from CPU1 against CPU0, with the existing Trigon/libkrw
environment. Map the three MMIO pages as Device-nGnRnE with the existing
Device leaf/`ml_io_map` helper: `0x202050000` (IORVBAR), `0x202210000`
(ED), `0x202240000` (UTT). The trampoline uses the Gate B wired Normal-WB
page. Journal every stage to DRAM and `fsync` before a possibly fatal write.

Caveat that T0 must settle: **no AP-side read of `0x202050000` has been
recorded**. The existing IORVBAR receipts are event-7 (AOP) and PMP reads;
m1n1 writes the register from the boot CPU at boot. CPU1's access to CPU0's
cpu-impl page may be allowed (the debug block at `0x202210000` is reachable
from CPU1) or may be an L2 map hole like the documented `0x202010000`
window. If T0's read panics, run T0/T1 on CPU0 before parking it, or use the
PMP/AOP read path only as a diagnostic; the write test still needs an
AP-originated store.

A self-reset variant removes the cross-core question: CPU0 itself writes
its IORVBAR and then writes its own `EDPRCR.CWRR`; the core warm-resets into
the trampoline and CPU1 reads the cookie. A core can map and write its own
debug block (XNU does on debug-fused parts), but a self-issued CWRR is
untested; the store may reset the core before it retires. Keep it as the
fallback if T0's CPU1 read fails, not as the first test.

### 4.1 T0 — read-only inventory (no risk)

```text
v   = *(u64*)0x202050000        ; IORVBAR, expect ...|1
edlar = *(u32*)(0x202210000+0xfb0)
lsr   = *(u32*)(0x202210000+0xfb4)
auth  = *(u32*)(0x202210000+0xfb8)
prsr  = *(u32*)(0x202210000+0x314)
edscr = *(u32*)(0x202210000+0x088)
utt   = *(u64*)0x202240000
```

Pass for the rest of the lane: `v & 1 == 1`; `auth == 0xf`; `lsr` bit 0 = 1,
bit 1 = 0; `prsr` bit 0 = 1. This also re-confirms the working alias and
the current lock value per boot. Read-only, safe.

### 4.2 T1 — IORVBAR lock probe (crash-only; the decisive gate)

```text
v = *(u64*)0x202050000
w = v & ~1ULL
*(u64*)0x202050000 = w
dsb sy; isb
r = *(u64*)0x202050000
if ((r & 1) == 0)  PASS: lock clear
else               FAIL: lock enforced or write ignored
*(u64*)0x202050000 = v     ; restore if it changed
dsb sy
```

Risk: the CPU-complex page may reject the store with an L2 PIO error. The
panic (address `0x202050000`, requester cpu1/snoop) is itself a clean
negative for EL1 writability. No reset is issued. If the readback changed
but bit 0 is still 1 (partial write), restore `v` and treat it as FAIL.

### 4.3 T2 — `EDPRCR.CWRR` reset + halt (crash-only; independent of T1)

Use the proven CPU0 park/hold state if available; otherwise accept that a
busy CPU0 reset may panic. Do not reset a CPU0 that is in the middle of a
critical kernel operation if it can be avoided.

```text
*(u32*)(ED+0xfb0) = 0xc5acce55        ; EDLAR
*(u64*)UTT        = (1ULL << 29)      ; halt-after-reset
prcr = *(u32*)(ED+0x310)              ; preserve existing power bits
*(u32*)(ED+0x310) = prcr | 2          ; EDPRCR.CWRR
poll up to 10 ms: (*(u32*)(ED+0x314) & (1<<4)) != 0
r_prsr  = *(u32*)(ED+0x314)
r_edscr = *(u32*)(ED+0x088)
r_utt   = *(u64*)UTT
*(u64*)UTT = (1ULL << 30)             ; restart
poll up to 10 ms: (*(u32*)(ED+0x314) & (1<<4)) == 0
```

Pass: halted (bit 4), `EDSCR` status `0x27` (reset catch), `UTT` bit 28
(ack) and bit 29 set; restart clears bit 4 and the phone lives. Fail modes:
no halt (CWRR ignored or bit 29 cleared by the reset), a running status
`0x02`, or a reboot (the reset path was not prepared). This is the test that
settles whether CWRR exists on this unit. If T2 is ambiguous (no halt but
the phone lives), T3 with a passing T1 is the decisive CWRR test; do not
declare CWRR dead from T2 alone. Crash-only.

### 4.4 T3 — trampoline redirect (crash-only; only after T1 PASS)

Stage a trampoline in a wired, page-aligned DRAM page outside the AMCC range
(e.g. the Gate B 16 KiB page). Publish it to PoC with the proven Gate B
wired-page maintenance and `dsb sy`; do not introduce a new `dc civac`
recipe, because m1n1's A10 feature set disables `DC MVA` (`features_a10
.disable_dc_mva = true`). The trampoline writes a cookie to a known
ordinary-DRAM PA and spins:

```asm
    movz x0, #(cookie_pa >> 0)  & 0xffff
    movk x0, #(cookie_pa >> 16) & 0xffff, lsl #16
    movk x0, #(cookie_pa >> 32) & 0xffff, lsl #32
    movk x0, #(cookie_pa >> 48) & 0xffff, lsl #48
    movz w1, #0x4758
    movk w1, #0x5431, lsl #16          ; cookie 0x54314758 ("GXT1")
    str  w1, [x0]
    dsb  sy
1:  b    1b
```

Then:

```text
v = *(u64*)0x202050000
np = (v & ~0xFFFFFF800ULL) | (tramp_pa & 0xFFFFFF800ULL)
np &= ~1ULL
*(u64*)0x202050000 = np
dsb sy; isb
r = *(u64*)0x202050000
if ((r & 1) || ((r & 0xFFFFFF800ULL) != (tramp_pa & 0xFFFFFF800ULL))) FAIL
prcr = *(u32*)(ED+0x310)
*(u32*)(ED+0x310) = prcr | 2          ; CWRR; no halt needed
poll the cookie PA for ~100 ms from CPU1
```

Pass: cookie `0x54314758` appears. This proves the IORVBAR write + reset
fetch end-to-end without m1n1. The core spins; the watchdog will reboot the
SoC; the cookie is the terminal receipt. Crash-only.

### 4.5 T4 — m1n1 flight (crash-only; only after T3 PASS)

Stage the retained m1n1 body at a page-aligned PA, with a one-instruction
`b m1n1_entry` at the IORVBAR page base (or point IORVBAR at a page whose
base is the m1n1 reset entry). Publish with the same Gate B path, write
IORVBAR as in T3, CWRR.
m1n1 runs with KTRR clear and the MMU off; its own USB/serial receipt is the
proof. This is the program's target event, not a new mechanism.

### 4.6 D1 — EDITR diagnostic in the warm-reset state (optional; reopens EDITR; crash-only)

Only if the orchestrator explicitly wants to settle the debug-unit question.
It is **not** a non-EDITR candidate.

```text
*(u32*)(ED+0xfb0) = 0xc5acce55
*(u64*)UTT = (1ULL << 29)
prcr = *(u32*)(ED+0x310)
*(u32*)(ED+0x310) = prcr | 2
wait for EDPRSR bit 4
*(u32*)(ED+0x300) = 0                 ; clear OS lock
*(u32*)(ED+0x90)   = 4                ; clear sticky ERR
w = 0xd503201f                        ; nop
*(u32*)(ED+0x84) = w
poll EDSCR bit 24; read EDSCR
```

Pass: `EDSCR` bit 24 = 1, bit 6 = 0. If it passes, the existing
`movz/movk/br` instruction sequence can branch to m1n1; if it still sets
ERR, the A10 debug unit refuses instruction transfer in the warm-reset
state too, and the debug-PC family is closed for all reset states.
Crash-only.

---

## 5. Crash-only separation

| Step | Can it panic/reboot? | What survives | How to make the receipt |
| --- | --- | --- | --- |
| T0 read-only | no | everything | DRAM journal |
| T1 IORVBAR write | yes: L2 PIO error if the page is not writable | iOS; the register is unchanged if rejected | journal before/after; panic address `0x202050000` |
| T1 restore write | yes, same as above | iOS | restore only if the readback changed |
| T2 CWRR | yes: CPU0 warm reset, unprepared resume path, watchdog | iOS | journal `cwrr-armed`, `halted`, `restarted`; panic log if reboot |
| T2 restart | yes: if the halt is not released, watchdog | iOS | journal `restart`; phone alive check |
| T3 trampoline | yes: CPU0 spins, watchdog | iOS | cookie + journal; reboot expected |
| T4 m1n1 | yes: m1n1 can hang/panic | iOS (if no persistent write) | m1n1 serial/USB + cookie |
| D1 EDITR | yes: ERR/panic, or a bad PC | iOS | EDSCR before/after; panic log |
| C monitor SMC | yes: monitor refusal/panic | iOS | SMC return/panic |
| D Fender/SmartIO | yes: L2 PIO error | iOS | L2 error record/panic |
| E exception injection | yes: vector to a hang stub | iOS | no receipt likely; do not build |

Never write: syscfg, NVRAM, boot-firmware storage. The trampoline/m1n1
pages are ordinary DRAM and are overwritten each boot; no persistent state.

---

## 6. Probabilities and recommended order

Point estimates for "this yields the required pre-KTRR CPU0 PC redirect
into retained m1n1 under the project's constraints", with the main gate:

| # | Mechanism | P(point) | P(range) | Gate / smallest test |
| --- | --- | --- | --- | --- |
| A | IORVBAR lock clear from EL1, then CWRR/trampoline | **10 %** | 8–12 % | T1 readback bit 0; then T3 |
| B | IORVBAR writable in the CWRR reset window | **4 %** | 3–5 % | T2 + T1 after the warm reset |
| C | Post-lockdown monitor `SMC 0x800` rewrites IORVBAR | **1.5 %** | 1–2 % | find a 18A8395 SMC site first |
| D | Fender/SmartIO PIO writes IORVBAR | **2.5 %** | 2–3 % | Fender read of IORVBAR; then same-value write |
| E | VBAR preservation + synchronous exception injection | **1 %** | 0.5–2 % | EDEIR absent on v8.0; no source |
| F | CWRR + EDITR `nop` (diagnostic; reopens EDITR) | **9 %** | 8–10 % | D1; excluded from the non-EDITR total |
| G | CWRR + CORENPDRQ + EDITR (diagnostic) | **6 %** | 5–8 % | D1 with `EDPRCR=1`; excluded |
| H | breakpoint/watchpoint/CTI/vector catch/DTR/DCC/PC sample | **0 %** | 0 | no PC field |
| I | `+0x30/+0x38/+0x2030` tuning words | **<1 %** | 0–1 % | no PC semantics; blind write only |

The A/B/F/G estimates overlap: B is the fallback if A's running write fails
but the reset window clears the lock; F/G are the same CWRR state with the
closed EDITR transfer. The **non-EDITR union** is about **12 % (9–16 %)**,
dominated by A. If the orchestrator rejects the IORVBAR lock premise
entirely, the non-EDITR union falls to ~4 % (C+D+E).

Recommended order:

1. **T1** — one 64-bit store, no reset. It is the cheapest decisive test in
   the lane and the only one that can turn the primary candidate from an
   inference into a measurement. If it panics, the panic address is the
   verdict.
2. **T2** — CWRR + halt. Independent of T1; settles a primitive the project
   has already named but never flown. If T2 works, it also improves every
   later pre-lock state.
3. **T3** — trampoline, only if T1 passes. The cookie is the end-to-end
   redirect proof without m1n1.
4. **T4** — m1n1, only if T3 passes.
5. **D1** — only if the orchestrator wants to settle the debug-unit
   question and accepts that a positive reopens EDITR. It is not the
   program's candidate.

Do not fly C, D or E before A/B are settled: their probabilities are too
low and their crash signatures are ambiguous. If T1 fails and T2 shows the
lock stays set across a warm reset, the non-EDITR program is effectively
out of options on this build; the remaining work is the boot-chain (demote/
pongoOS) path or a new requester, not another debug-register variant.

---

## 7. Falsifiers

- **T1 readback still has bit 0 = 1** → the lock is enforced or the write is
  ignored. A is dead unless the CWRR window clears it (B). Do not retry with
  32-bit writes, other addresses, or adjacent registers.
- **T0's read of `0x202050000` panics** → CPU1 cannot reach CPU0's cpu-impl
  page; the read/write test must run on CPU0 before parking, or the page is
  not AP-accessible at all. A cross-core access failure is not the same as a
  lock failure.
- **T1 panics with an L2 PIO error at `0x202050000`** → the CPU-complex page
  is not EL1-writable; A and B are dead; the monitor/Fender paths are the
  only remaining IORVBAR ideas.
- **T2 never halts and `EDPRSR` bit 0 stays 1** → CWRR is ignored or the
  production gate blocks the reset request; CWRR/F/G are dead unless T3
  (with a passing T1) still produces a cookie, which would prove CWRR reset
  without the halt. If the phone reboots instead, CWRR may have reset but
  the halt/resume path was not prepared; repeat only with the CPU0 park/hold
  state.
- **T2 halts but T3 produces no cookie** → the IORVBAR write or the reset
  fetch failed; read IORVBAR after the reset. If it still points at the
  trampoline but no cookie, the fetch/cache/trampoline is wrong, not the
  lock.
- **D1 still sets `EDSCR.ERR`** → the A10 debug unit refuses instruction
  transfer in the warm-reset state too. The debug-PC family is closed for
  both measured reset states; only A/B remain.
- **The live IORVBAR does not match `kernel_base + 0x134000 | 1`** → the
  vector-page assumption is wrong for this boot; re-derive before any
  trampoline write.

---

## 8. Sources / evidence index

18A8395 binaries:

- Kernelcache `build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`,
  Ghidra project `build/ghidra-iphone7-kc-141-live` (`:8784`):
  `0xfffffff007273a30` (halt), `0xfffffff007273b88` (halt+state, PC via
  `mrs DLR_EL0` at `0x7273f6c..0x7273f78`), `0xfffffff007274144`
  (stuff instr), `0xfffffff007272694` (coresight map), `0xfffffff007272d78`
  (idle init/production gate), `0xfffffff007271db8`/`0xfffffff007276930`
  (lockdown). [B]
- iBoot `iBoot.d10.RELEASE.im4p.dec`, SHA-256
  `cffb13287da7c89acfed841e0354176ddb7ef606a1aa555e3908840200f9f471`,
  Ghidra project `build/ghidra-iphone7-iboot18raw` (`:8777`):
  `FUN_00006f60` at `0x6f60`, table `0x69cb0`, caller `FUN_0001770c` at
  `0x1770c`. [B]
- 19H422 iBSS control, `build/ghidra-iphone7-ibss` (`:8782`):
  `FUN_1800b5c10`/`0x1800b5bc0` (same write/readback shape). [B]

Local source:

- `third_party/xnu-8796.141.3/osfmk/arm64/dbgwrap.c` (halt, EDLAR,
  EDPRSR/OSLK, EDITR/DTR, `mrs DLR_EL0`/`DSPSR_EL0`), `cpu.c` (EDPRCR bit 0
  before sleep, production gate), `proc_reg.h` (EDPRCR `0x310`, DBGLAR
  `0xfb0`). [S]
- `build/m1n1-armv7-a6/src/smp.c` (`smp_start_cpu`, PMGR `+0x4/+0x8`,
  `RVBAR_LOCK`, `apple_sysregs_unlocked`), `chickens.c` (A10 features),
  `utils.c` (`deep_wfi` reset-to-RVBAR). [S]
- `third_party/project-cascadia/tools/cpudbg.c` (`DBGPRCR.CWRR` bit 1,
  `wreset`). [S]

Project measurements:

- `docs/kpp/A10-WARM-JUMP-LEDGER.md` (fixed facts; mode-1 IORVBAR
  `0x8037b0001`; mode-39/50/54/55; ROP/KTRR negatives). [M]
- `docs/kpp/research/lane7-historical-a10-primitives-20261213.md` (exact
  reset vector, no writable pre-lock pointer, IORVBAR geometry, AOP wake).
  [B]/[M]
- `docs/kpp/experiments/a10-debug-fabric-aliases-lane3-20261213.md`
  (EDSCR/EDPRSR decode, three-requester refusal, A9 control flight). [M]
- `docs/kpp/experiments/a10-debug-inbound-20261127.md` (state L/R/N,
  `+0x024` reads 0, `+0xfb8=0xf`, production fuse). [M]
- `docs/kpp/experiments/a10-ktrr-locked-20261126.md` (register map,
  `+0x310` bit 1 untested, reset vector, AMCC). [M]/[B]

Architecture:

- Armv8-A external debug: EDPRCR `CWRR` bit 1, `EDPRSR` bit 4 halted /
  bit 5 OS lock; DLR/DSPSR are system registers; EDEIR is v8.4; PMSR is a
  read-only snapshot; breakpoints/watchpoints/CTI/vector catch only halt.
  [A]
