# Swarm 2 — historical Apple KTRR/CTRR methods, translated to D101/A10

Date: 2026-12-13. Research only: no device access, no source edits, no flight.

Target: iPhone9,3 / D101AP / T8010 / iOS 14.1 build 18A8395.

Inputs read first: `AGENTS.md`; `docs/kpp/A10-WARM-JUMP-LEDGER.md`;
`docs/kpp/research/lane7-historical-a10-primitives-20261213.md`;
`docs/kpp/experiments/a10-ktrr-locked-20261126.md` (especially §9 and §15);
`docs/kpp/experiments/a10-debug-inbound-20261127.md`;
`docs/kpp/experiments/a10-aop-sleep-entry-20261210.md`;
`docs/kpp/experiments/a10-gfx-foreign-requester-20261210.md`;
`docs/kpp/experiments/a10-el1-editr-rop-20261212.md`.

Binary inputs: the exact 18A8395 kernelcache
`build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`
(size 40,189,952 bytes, SHA-256
`ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419`);
the local XNU 8796 tree (`third_party/xnu-8796.141.3`; used for the public
source shape of `check_instruction`, `ctrr_test` and the KTRR reset code, not as
a byte source for 18A8395); the local pongoOS tree (`third_party/pongoOS`); the
local Dopamine dmaFail source and momentarius source.

Public primary sources are cited by URL in §9. Marks:

- **[B]** read in a binary here (path/VA given);
- **[S]** Apple or vendor source;
- **[P]** public primary write-up;
- **[M]** a device measurement already recorded in this project;
- **[I]** inference from the above;
- **[N]** new proposal in this document, not yet measured.

The purpose of this lane is not to re-run the closed candidates. It is to separate
five things that the literature and the project both call "KTRR bypass", explain
which one each historical technique actually is, and rank the mechanisms that can
still produce one pre-KTRR CPU0 redirect into retained m1n1.

---

## 0. Answer first

1. **"KTRR bypass" is overloaded.** Five distinct primitives appear in the
   literature: (a) a true write to the protected physical range; (b) a pre-lock
   patch/execution that prevents the lock from being applied; (c) debug
   instruction injection into a halted core; (d) protected-code ROP that runs
   only inside the locked executable range; and (e) a PPL/SPTM page-table bypass.
   They have different success criteria and different target requirements. Most
   "KTRR bypass" claims are (b), (c), (d) or (e), not (a).

2. **Only three public methods have ever defeated the KTRR design's code/data
   separation.** Yalu/iOS 10.1.1 used a range off-by-one to execute a pinst
   instruction that should have been non-executable, then remapped protected
   data. KTRW used A11 external debug to single-step the reset vector and skip
   the lock, running a core with KTRR never armed. checkm8/pongoOS patched the
   boot chain before the lock. None of them wrote the protected physical range
   at runtime.

3. **dmaFail/Gallium is one PPL bypass, not a KTRR/CTRR bypass.** "Gallium" is
   the Coruna exploit-kit name for the dmaFail-class exploit (CVE-2023-38606,
   iOS 14.x). It uses undocumented AGX/GPU DMA-cache registers to modify
   PPL-protected page tables. The GPU has no DART covering that path, so the
   write bypasses the CPU-side PPL check. When the same transaction is aimed at
   the CTRR read-only range, the write-back reaches AMCC and is rejected. That is
   the exact distinction the project measured in mode 54, not a second mechanism.

4. **momentarius is the same class as dmaFail/Gallium.** It uses the GPU firmware
   (`IOMobileFramebuffer` power/reset) to write PPL page tables. It is not a KTRR
   bypass, and A10 has no PPL. Its methodology was already reused for the
   data-only Fender store; the AMCC destination remains closed.

5. **On 18A8395 the reset vector has no writable pre-lock branch.** The only
   writable input before the lock is `lockdown_done` at `+0x438`, and its consumer
   is `cbz w17, .` — a self-loop, not a skip. The bounds are read-only and their
   zero checks also self-loop. The lock writes at `+0x45c..+0x468` are
   unconditional. Even a perfect KTRW-style debug injection that sets `x17 = 0`
   would hang this vector, not skip the lock. A10 needs a PC/instruction change,
   not a data change.

6. **KTRW works on A11 because A11 exposes the external debug unit and the
   A11 vector's lock check is skippable.** `DBGAUTHSTATUS_EL1` reads `0xf`;
   `DBGWRAP` can halt after reset; `EDITR` executes instructions in debug state;
   `EDECR.SS` single-steps; `DBGWRAP` bit 30 restarts. Azad sets `x17 = 0` at the
   `cbz` so the lock writes are skipped, replaces `x0` at `msr ttbr1_el1`, and
   restarts with `(1 << 30) | (1 << 26)`. The AMCC range stays read-only; the core
   simply never locks its MMU range and runs from a new TTBR1 outside the AMCC
   range.

7. **On A10 the KTRW recipe is unavailable in three places.** Halt, restart,
   halt-after-reset and outbound DTR reads work; `EDITR` accepts a write in state
   L but sets `EDSCR.ERR` and retires nothing; `EDECR` reads 0, so there is no
   single-step; and the A10 vector's `cbz` is a self-loop. The exact KTRW
   sequence therefore cannot be ported. The remaining runtime idea is a reduced
   one: halt a parked core, get one instruction to execute, set PC/DLR to the
   m1n1 physical entry, restart. The missing primitive is instruction execution,
   not halt or data transfer.

8. **The strongest new transferable mechanism is a boot-chain-enabled warm
   entry through the AOP reconfiguration sequence.** pongoOS already prevents
   `reconfig_lock()`, and its `recfg_soc_w64` callback intercepts the AOP's
   IORVBAR writes. If that callback writes a retained m1n1 physical address
   instead of preserving the current IORVBAR, then the next system sleep/wake
   makes the AOP install `IORVBAR = m1n1` at the legitimate time. The AP core
   starts at m1n1 with its KTRR registers clear; the XNU reset vector never runs.
   This is a pre-lock patch, not the closed runtime AOP write. It costs one DFU
   boot; probability is estimated at 55–70% **[N]**.

9. **A second boot-chain mechanism is a reset-vector trampoline.** pongoOS can
   patch the kernelcache's `LowResetVectorBase + 0x404` to a four-instruction
   branch to a retained m1n1 physical entry before XNU locks AMCC. The next CPU0
   idle/deep-sleep reset executes the patched vector with the MMU off and KTRR
   clear, and enters m1n1. This is also a pre-lock patch, not a protected write;
   probability is estimated at 45–60% **[N]**.

10. **A true protected physical write remains unproven and is not the next
    step.** Mode 54's AMCC error is the exact negative; dmaFail's one-time
    `__TEXT_EXEC` "undefined instruction" was a transient cache-line effect, not
    a persistent, read-back write. No known A10 requester writes the AMCC range
    and reads it back. The SmartIO read is the current gate, and it belongs to
    lane 4.

11. **PAC, PPL and SPTM did not replace KTRR because they protect different
    assets.** KTRR/CTRR protects the physical bytes of kernel/driver code and
    const data against every bus master. PAC protects pointers. PPL/SPTM protect
    page tables and code-signing state from a compromised kernel. PPL/SPTM cannot
    protect themselves from a physical write; KTRR/AMCC is the layer that keeps
    their code and page tables immutable. Apple kept KTRR because it is the only
    one of the four that filters a DMA-capable peripheral's write to the code
    range by physical address, and because it is cheap enough to leave on for
    every access.

---

## 1. Exact target evidence

### 1.1 Kernelcache layout and the reset vector

The exact 18A8395 Mach-O segments **[B]**:

| Segment | VA range | File range | Permission |
|---|---|---|---|
| `__TEXT_EXEC` | `0xfffffff007128000..0xfffffff00776c000` | `0x124000..0x768000` | r-x |
| `__LASTDATA_CONST` | `0xfffffff00776c000..0xfffffff007770000` | `0x768000..0x76c000` | r-- |
| `__LAST` | `0xfffffff007770000..0xfffffff007774000` | `0x76c000..0x770000` | r-x |
| `__LAST.__pinst` | `0xfffffff007770000..0xfffffff007770040` | `0x76c000..0x76c040` | r-x |
| `__KLD` | `0xfffffff007774000..0xfffffff007778000` | `0x770000..0x774000` | rw- |
| `__DATA` | `0xfffffff007778000..0xfffffff007824000` | `0x774000..0x7b0000` | rw- |

`LowResetVectorBase` is page-aligned at VA `0xfffffff007138000`
(file offset `0x134000`). The page entry is a single branch, and the reset
entry is at `+0x400`:

```text
0xfffffff007138000:  b    0xfffffff007138400      ; RVBAR/VBAR page entry
0xfffffff007138400:  msr  oslar_el1, xzr          ; reset_vector
0xfffffff007138404:  msr  daifset, #0xf
0xfffffff007138408:  movk x0, #0x4455, lsl #48
0xfffffff00713840c:  movk x0, #0x4055, lsl #32
0xfffffff007138410:  movk x0, #0x6666, lsl #16
0xfffffff007138414:  movk x0, #0x6677
0xfffffff007138418:  bl   0xfffffff00713c58c
0xfffffff00713841c:  movk x0, #0x4545, lsl #48
0xfffffff007138420:  movk x0, #0x101, lsl #32
0xfffffff007138424:  movk x0, #0x6767, lsl #16
0xfffffff007138428:  movk x0, #0x101
0xfffffff00713842c:  bl   0xfffffff00713c564
0xfffffff007138430:  adrp x17, 0xfffffff0077d0000
0xfffffff007138434:  ldr  w17, [x17, #0xe98]    ; lockdown_done
0xfffffff007138438:  cbz  w17, 0xfffffff007138438 ; SELF-LOOP, not a skip
0xfffffff00713843c:  adrp x17, 0xfffffff0070e3000
0xfffffff007138440:  add  x17, x17, #0xb20     ; ctrr_begin
0xfffffff007138444:  ldr  x17, [x17]
0xfffffff007138448:  cbz  x17, 0xfffffff007138448 ; SELF-LOOP
0xfffffff00713844c:  adrp x19, 0xfffffff0070e3000
0xfffffff007138450:  add  x19, x19, #0xb28     ; ctrr_end
0xfffffff007138454:  ldr  x19, [x19]
0xfffffff007138458:  cbz  x19, 0xfffffff007138458 ; SELF-LOOP
0xfffffff00713845c:  msr  ctrr_a_lwr_el1, x17    ; KTRR lower
0xfffffff007138460:  msr  ctrr_a_upr_el1, x19    ; KTRR upper
0xfffffff007138464:  mov  x17, #1
0xfffffff007138468:  msr  ctrr_b_ctl_el1, x17    ; KTRR lock
0xfffffff00713846c:  ...                           ; post-lock CPU-data lookup
```

This is the exact 18A8395 disassembly, not the 15.8.8 layout. It agrees with
lane 7's listing and with the earlier §15 pass **[B]**. The key facts:

- the lock is 26 instructions after the reset entry;
- the only writable input read before the lock is `lockdown_done`
  (`0xfffffff0077d0e98`, u32 in `__DATA`), and its only consumer is a self-loop;
- the bounds are read from `__DATA_CONST` (`0xfffffff0070e3b20/0e3b28`), which is
  inside both the CPU and AMCC ranges;
- the lock writes are unconditional;
- the reset vector page itself is inside the AMCC range (measured live; §1.3).

### 1.2 `__LAST.__pinst`

The exact 18A8395 pinst page **[B]**:

```text
0xfffffff007770000:  msr  ttbr1_el1, x0 ; ret
0xfffffff007770008:  msr  vbar_el1, x0  ; ret
0xfffffff007770010:  msr  tcr_el1, x0   ; ret
0xfffffff007770018:  msr  sctlr_el1, x0 ; ret
0xfffffff007770020:  msr  spsel, #1     ; ret
0xfffffff007770028:  msr  sp_setup_gl1, x0 ; ret   ; lane 7: s3_4_c15_c2_0
0xfffffff007770030:  msr  sp_setup_gl2, x0 ; ret   ; lane 7: s3_4_c15_c2_1
0xfffffff007770038:  msr  vmsa_lock_el12, x0 ; ret ; lane 7: s3_4_c15_c2_6
```

The first four are the KTRR-sensitive instructions. `__LAST` starts at
`0xfffffff007770000`; the CPU KTRR range ends at the end of `__TEXT_EXEC`,
`0xfffffff00776bfff`, so all of pinst is outside the CPU range and inside the
AMCC range. That is the design Siguza describes: pinst is executable only with
the MMU off, and non-writable at all times after AMCC lockdown.

The kernel does not branch to pinst directly. It uses a `check_instruction`
thunk in `__TEXT_EXEC` that reads the 8 bytes at the target and spins if they do
not equal the expected pair. For `msr ttbr1_el1, x0; ret` the expected 64-bit
constant is `0xd65f03c0d5182020` **[S]** (`osfmk/arm64/pinst.s`). This is the
Yalu fix: a write to pinst that changes the pair trips the guard, and the guard
constant lives in a different protected segment.

The eighth pinst entry, `msr vmsa_lock_el12, x0`, is present in 18A8395 but this
lane did not establish a caller or a use for it on A10. It is not evidence of PPL
on A10 and it does not change the KTRR analysis; treat it as an open detail.

**Terminology note.** In this project's usage, KTRR names the A10/A11
configuration and CTRR the A12+ configuration; the underlying register
interface is the same `S3_4_C15_C2_3/4` pair, and the AMCC RoRgn is common. The
18A8395 disassembler already names those registers `CTRR_A_LWR_EL1`,
`CTRR_A_UPR_EL1` and `CTRR_B_CTL_EL1`, while XNU's A10/A11 build macro is
`KERNEL_INTEGRITY_KTRR` and the A12+ macro is `KERNEL_INTEGRITY_CTRR`. They are
not two independent protections. The AMCC RoRgn is the physical half; the CTRR
registers are the core half.

### 1.3 Live AMCC range and the reset vector

The corrected mode-1 flight `179711847738843` measured **[M]**:

- live `gPhysBase = 0x800000000`;
- AMCC raw page limits `0x72e..0xf7a`, lock `0x1`;
- physical range `[0x801cb8000, 0x803de8000]`;
- CPU0 event-7 IORVBAR `0x8037b0001`;
- vector PA `0x8037b0000`, DRAM-relative 16 KiB page index `0xdec`;
- `covered=yes`.

The reset vector is therefore inside the AMCC range. The earlier test59
`covered=no` is invalid (it mixed kernelcache-relative and DRAM-relative
indices); do not cite it.

### 1.4 The exact AMCC rejection

Mode 54 flight `179710774079614` changed only the mode-53 leaf destination to
zero padding at `__LAST+0x100`, unslid VA `0xfffffff007770100`, PA
`0x804a14100` on that boot **[M]**. The phone panicked immediately:

- `AMCC Error! AMCC_IRERRDBG_INTSTS=0x1800000`;
- `MCCAFERRLOG[0]=0x04a14100`, the low physical address of the intended target;
- panicked task `pid 1042: Trigon`.

This is a true protected-write attempt: the target was zero padding, not live
code, so the rejection is the AMCC write filter, not the KTRR instruction-fetch
rule. The GFX requester can write ordinary DRAM (mode 53) but not this range.

### 1.5 A10 debug state, measured

From `a10-debug-inbound-20261127.md` and the ledger **[M]**:

| Item | Value / result |
|---|---|
| `EDSCR` while running | `0x02013c02`; CPU not halted, ITR not ready, no error |
| `EDPRSR`/`+0x314` in state L | `0x211`; powered, halted, OS lock clear, double lock clear |
| `DBGAUTHSTATUS`/`+0xfb8` | `0xf`; non-secure invasive and non-invasive debug enabled |
| `DBGLAR`/`+0xfb4` | `1`; lock implemented, unlocked |
| `EDECR`/`+0x024` | accepts writes, reads 0; standard catch enables and single-step are not implemented |
| `EDITR`/`+0x084` in state L | write accepted, `EDSCR.ERR` sets (`0x3053d13 -> 0x3053d53`), no instruction retires |
| `EDITR`/`+0x084` in state R/N | bus error |
| `HALT`/`0x202240000` | halt bit 31 and restart bit 30 work; bit 29 halt-after-reset arms; bit 28 ack |

This is the complete A10 debug picture that matters for KTRW translation. Halt
and outbound data work; instruction execution and single-step do not.

### 1.6 The target's `check_instruction` guard

The 18A8395 pinst bytes for `msr ttbr1_el1, x0; ret` are exactly
`20 20 18 d5 c0 03 5f d6` **[B]**. The guard constant is
`0xd65f03c0d5182020` **[S]**. A write that changes either word without changing
the guard makes the core spin. This is why a one-shot write primitive is not
enough for the Yalu route on this build.

---

## 2. Terminology: five different things called "KTRR bypass"

The following table is the core of this document. Each row is a different
primitive with a different success criterion. A technique that succeeds in one
row does not automatically succeed in another.

| Primitive | Asset attacked | Enforcement point | Success looks like | Does **not** give | Historical example | A10/D101 status |
|---|---|---|---|---|---|---|
| **True protected physical write** | The bytes in `[AMCC base, AMCC end]` | AMCC, downstream of every bus master | A write survives write-back, is read back changed, and does not panic | Code execution by itself; the core fetch rule still applies if MMU on | None public on A10/A11; dmaFail's one transient `__TEXT_EXEC` hit is a cache effect, not this | **CLOSED** (mode 54) |
| **Pre-lock patch / pre-lock execution** | The lock decision or the first instructions after reset | Before `ctrr_b_ctl_el1 = 1` | A core runs attacker code with KTRR clear | Writable AMCC range; persistent kernel-text patch after lock | Yalu half 1; KTRW; checkm8/pongoOS | **OPEN**; debug per-reset limited; boot-chain open |
| **Debug instruction injection** | A halted core's instruction stream / registers | External debug (EDITR/DTR/DBGWRAP) | An instruction executes in debug state or PC/register is changed | A memory write; any effect after restart except the injected state | KTRW on A11 | **PARTIAL**: halt/read/restart work; EDITR execution and single-step do not |
| **Protected-code ROP** | Control flow inside the locked executable range | MMU KTRR fetch rule | A chain of existing in-range gadgets runs; data/state changes | Execution of new code or of pinst (`ttbr1`/`sctlr`) | Yalu half 2 (with a range bug); project ROP0 | **PROVEN data/state only**; code outside range **CLOSED** |
| **PPL/SPTM page-table bypass** | Page tables / monitor metadata | PPL/SPTM (CPU-side), not AMCC | A PTE can be changed to map a chosen PA with chosen permissions | A write to the CTRR range; an EL1 fetch outside the CTRR range | dmaFail/Gallium; momentarius | **N/A on A10** (no PPL/SPTM); page-table-only route blocked by KTRR |

### 2.1 True protected physical write

Define the acceptance test narrowly: write a chosen 4-byte value to a physical
address inside the AMCC range, force the write-back, then read the same address
back through an independent master or after cache eviction and observe the new
value, with no AMCC error. A dirty cache line that is visible to a fetch before
eviction does not satisfy this test; it is a cache alias, not a protected write.

KTRR is implemented in two places (Siguza **[P]**, confirmed by the A10
kernelcache and the project measurements):

- **MMU KTRR**: per-core `CTRR_A_LWR_EL1`, `CTRR_A_UPR_EL1`, `CTRR_B_CTL_EL1`.
  Once locked, EL1 writes inside the range and EL1 fetches outside the range
  fault regardless of page-table permission bits.
- **AMCC RoRgn**: a physical range in the memory controller. Writes from any bus
  master inside the range are discarded and raise an AMCC error. The range is
  programmed by iBoot and locked during kernel bootstrap (XNU's
  `rorgn_lockdown` on A10/A11); it is one-way until SoC reset.

A true protected write must defeat the AMCC half. The MMU half does not matter
for a bus master; it matters for the core that later executes the bytes.

The public record has no persistent A10/A11 protected write. dmaFail's GPU cache
write can transiently place modified bytes in a cache line, and Kaspersky saw one
`__TEXT_EXEC` "Undefined Kernel Instruction" panic at the expected address; the
same test produced AMCC panics other times. That is exactly the cache-alias
behavior, not a persistent write. The project's mode 54 is the clean A10
negative: exact target PA, exact AMCC error, no landed marker. No public
technique is known to write the CTRR range persistently either; dmaFail's
transient cache hit is the closest claim, and it does not satisfy the read-back
test.

### 2.2 Pre-lock patch / pre-lock execution

This is the class that historically works. The attacker changes the lock
decision, the reset address, or the first instructions before the core writes
`CTRR_B_CTL_EL1 = 1`. Two subclasses:

- **Cold boot-chain patch**: iBoot/pongoOS/checkra1n patches the boot chain, the
  kernelcache, the device tree, or the AOP reconfiguration sequence before XNU
  runs. This is the checkm8 class. It can leave IORVBAR unlocked, patch the
  reset vector, or change the AOP's stored wake commands. It requires a DFU boot.
- **Per-reset debug patch**: KTRW halts a core at reset and modifies its
  registers/instruction stream before the lock. It requires a working external
  debug unit and a skippable lock check.

A pre-lock patch does **not** make the AMCC range writable. It gives execution
with the core's KTRR clear, which is enough to run m1n1 from ordinary DRAM and
to set up new page tables outside the AMCC range. It is the correct primitive
for the project's goal; a true protected write is not required.

### 2.3 Debug instruction injection

This is a control-flow/register primitive, not a memory-write primitive. A
halted core executes instructions fed through `EDITR` (`+0x084`) and exchanges
data through the DTR registers (`+0x080`/`+0x08c`). On A11, KTRW uses this to
read/write GPRs, read `DLR_EL0` for PC, and single-step through the reset vector.
The instruction executes in the core's own pipeline at EL1, so it can execute
`msr ttbr1_el1, x0` even though no such instruction is executable in memory.

On A10 the interface is partially implemented: halt, restart, halt-after-reset,
status and outbound DTR reads work; `EDITR` accepts a write but raises
`EDSCR.ERR` and retires nothing; `EDECR` reads 0. That is not a permission
problem (the same write is accepted in state L), and it is not a missing address
(the same address accepts the write). It is the core-side instruction execution
that is unavailable on this production unit.

### 2.4 Protected-code ROP

This is ROP/JOP using only instructions inside the locked executable range. It
can call existing kernel functions and gadgets, write writable data, change
`TTBR0_EL1`, `TCR_EL1`, `CPACR_EL1`, perform `TLBI`, and branch to a chosen PC
*if that PC is inside the locked range*. It cannot execute `msr ttbr1_el1` or
`msr sctlr_el1`, because those instructions exist only in `__LAST.__pinst`,
outside the CPU range and non-executable with the MMU on. It cannot execute
attacker code in ordinary DRAM; the measured gateway flight proved this with
`ESR 0x8600000f` even after installing an executable leaf and clearing parent
PXN.

Yalu's second half is a special case: an off-by-one made `msr ttbr1_el1`
executable *inside* the MMU range, so a protected-code ROP chain could use it to
install a shadow TTBR1 and remap `__DATA_CONST` writable. That is a policy bug,
not a property of protected-code ROP. On 18A8395 the range is correct and the
`check_instruction` guard is present, so the bug is closed.

### 2.5 PPL/SPTM page-table bypass

PPL (A12–A14) and SPTM (A15+/M2+, iOS 17+) are privileged monitor domains
that mediate page-table and code-signing updates. They are not the memory
controller's physical-range filter. A foreign bus master that can write the
physical page containing a PTE — and whose path is not covered by a
DART/IOMMU — can modify the page table without going through PPL/SPTM. That is
the dmaFail/momentarius class.

It is not a KTRR/CTRR bypass. The page-table pages are outside the CTRR range;
AMCC permits the write. The CTRR range itself is still read-only, and the core
fetch rule still rejects EL1 execution outside it. Apple's own `ctrr_test`
demonstrates this directly **[S]** (`osfmk/arm64/platform_tests.c`): it maps a
CTRR read-only page as EL1 RW in the page table and still takes a permission
fault on write; it maps a page outside CTRR as EL1 RX and still takes an
instruction abort on fetch. Page-table permission bits do not override CTRR.

That is why a PPL/SPTM page-table primitive cannot, by itself, make m1n1
executable on A10: there is no PPL/SPTM to bypass, and the CTRR fetch rule is
independent of the page tables.

### 2.6 What is not a KTRR bypass

- **Kernel physical read/write (Trigon, CVE-2023-32434)**: gives arbitrary
  physical access, but AMCC still rejects protected writes and CTRR still
  rejects outside fetches. It is the delivery primitive, not a bypass.
- **PAC bypass**: defeats pointer authentication, not code-byte integrity. A10
  has no PAC.
- **JTAG/SWD**: external debug can halt and control the core; it is a physical
  access primitive, not a software KTRR bypass.
- **Fault injection / rowhammer**: hardware attacks; not in scope.

---

## 3. Historical methods, re-read against 18A8395

### 3.1 Yalu / iOS 10.1.1 (A10)

Two components (Siguza **[P]**, Azad **[P]**, project §9 **[B]**):

1. **Writable data in the reset path.** iOS 10.1.1's `LowResetVectorBase` read
   the kernel's virtual/physical base from the `BootArgs` struct, which was
   writable. An attacker could change it and gain control flow after every
   reset — after the lock, with the MMU on. This is a persistence hook, not a
   pre-lock redirect.
2. **Range off-by-one.** The MMU KTRR range accidentally included
   `__LAST.__pinst`, so `msr ttbr1_el1, x0` was executable with the MMU on. A
   ROP payload used it to install a shadow TTBR1 that remapped `__DATA_CONST`
   writable. `__TEXT_EXEC` remained read-only because the AMCC range still
   protected the original physical pages.

On 18A8395 **[B]**:

- `BootArgs` is read from `__DATA_CONST` (`0xfffffff007103370` in the 15.8.8
  build), which is inside the locked range; the 18A8395 `__DATA_CONST` segment
  has the same protection. Half 1 is closed.
- The CPU range end is computed as `phys(__LAST) - size(__LASTDATA_CONST) - 1`,
  i.e. the last byte of `__TEXT_EXEC`, `0xfffffff00776bfff`. Pinst starts at
  `0xfffffff007770000`, outside the CPU range. Half 2 is closed.
- `check_instruction` guards the pinst pair with a constant in `__TEXT_EXEC`.
  Even if the range were wrong, a pinst patch would spin unless the guard
  constant were also patched in a different protected segment.

Classification: protected-code ROP plus a policy bug. It is not a true protected
write and not a pre-lock patch. Transfer to 18A8395: **closed**. Do not re-derive
the pinst/range route.

### 3.2 KTRW / A11 (Brandon Azad)

The exact A11 sequence, from Azad's write-up and the KTRW source **[P]**:

1. Read `DBGAUTHSTATUS_EL1` (`ED+0xfb8`); A11 reads `0xf`, so non-secure
   invasive and non-invasive debug are enabled.
2. Write `0xc5acce55` (`ARM_DBG_LOCK_ACCESS_KEY`) to `ED+0xfb0`; require
   `ED+0xfb4` bit 1 clear.
3. Write `1 << 29` (halt after reset) to the UTT/`DBGWRAP` register (`+0x30000`).
4. Wait for the core to reset and halt; `EDPRSR`/`+0x314` bit 4 shows halted.
   The core is about to execute the first instruction of `LowResetVectorBase`;
   the KTRR registers are not yet initialized.
5. Write 0 to `ED+0x300` (OS lock clear).
6. Single-step through the reset vector using `EDECR` (`+0x024`) bit 2. On each
   step, read PC via `DLR_EL0` (`mrs x7, dlr_el0`; `0xD53B4527`).
7. At the KTRR block, set `x17 = 0` so the `cbz x17, Lskip_ktrr` skips the lock
   writes. At `msr ttbr1_el1, x0`, replace `x0` with the attacker's TTBR1 root.
   Stop at `msr sctlr_el1, x0`.
8. Write `ED+0x024 = 0`; write `(1 << 30) | (1 << 26)` to `DBGWRAP` (restart,
   and keep the core from resetting while plugged in and awake).
9. The core continues with KTRR never locked on its MMU. It runs from the
   attacker's TTBR1, which maps the kernel onto fresh writable physical pages
   outside the AMCC range. The AMCC range still protects the original pages, so
   KTRW does not patch the original kernel text; it remaps a copy.

Why it works: the external debug unit is enabled on production A11; `EDITR`
executes instructions in debug state; `EDECR` single-steps; `DBGWRAP` halts and
restarts; and the A11 reset vector's lock check is a skippable branch. The
technique is a **pre-lock patch** implemented by **debug instruction injection**.
It is not a true protected write; it never needs to write the AMCC range.
Project Zero's 2020 survey counts Yalu and KTRW as the two public KTRR bypasses;
dmaFail came later and is a PPL bypass, not a third KTRR bypass **[P]**.

Translation to 18A8395 **[B]+[M]**:

| KTRW requirement | A11 | A10/D101 | Consequence |
|---|---|---|---|
| Debug authentication | `0xf` | `0xf` | present |
| Unlock debug block | `+0xfb0` | `+0xfb0` accepted | present |
| Halt at reset | bit 29 | bit 29 arms; halt ack works | present |
| Halt a running/parked core | bit 31 | bit 31 + ack work | present |
| Read PC | `DLR_EL0` via `mrs` | outbound DTR reads work | present |
| Execute instruction | `EDITR` works | `EDITR` accepted but `EDSCR.ERR`, no retire | **missing** |
| Single-step | `EDECR.SS` | `EDECR` reads 0 | **missing** |
| Write a register | DTR works | DTR write untested | **unproven** |
| Restart | bit 30 | bit 30 works | present |
| Skip the lock by `x17=0` | A11 branch skips | 18A8395 `cbz w17, .` self-loops | **wrong shape** |

The last row is the one that is easy to miss. On 18A8395, setting `x17 = 0`
does not skip the lock; it hangs the core forever. The vector was hardened after
Yalu: the `lockdown_done` check is a self-loop, the two bounds checks are
self-loops, and the lock writes are unconditional. A10 therefore needs a PC
change past `+0x468`, or an injected branch to m1n1, not a data change.

The debug state also matters: a core halted at reset (state R) has not executed
`msr oslar_el1, xzr`, so the core-side OS lock is still set; the outside write to
`ED+0x300` may not clear the copy that gates `EDITR`. That is consistent with the
state-R bus error and with the state-L acceptance (the vector has cleared OSLK
by then). The reduced A10 plan must park the core in state L, not catch it at
reset, if it wants `EDITR` to be accepted. But state L is *before* the lock and
*after* the first instruction, which is exactly the window the project already
uses.

### 3.3 checkm8 / pongoOS / palera1n (A10 is vulnerable)

The boot-chain class is the only publicly proven way to run arbitrary code on an
A10 with KTRR disabled. The relevant local pongoOS code **[S]**:

- `iorvbar_yeet` patches iBoot's `and/orr` pair so iBoot writes the IORVBAR
  address but not the lock bit. A10 IORVBAR registers are `0x202050000` and
  `0x202150000`; bits [35:11] are the address, bit 0 is the lock.
- `recfg_yoink` nops the `reconfig_lock()` call in `platform_bootprep_darwin()`.
  The A10 reconfiguration registers are `AOP_CFG_TABLE 0x210000100`,
  `AOP_SRAM_LOCK_RANGE 0x21000011c`, `AOP_SRAM_LOCK_SET 0x210000120`,
  `AOP_SRAM_BASE 0x210800008`.
- `recfg_soc_sync` then walks the eight AOP sequences and patches IORVBAR
  writes. Its `recfg_soc_w64` callback currently preserves the *current* IORVBAR
  value (and clears the lock bit) rather than the value the AOP sequence wanted.
- `palera1n -d` / checkra1n demote clears the working production-status bit for
  the boot so XNU takes the debug-fused path. The fuse lock at `0x2102bc004`
  bit 31 is set by SecureROM; the demote is per boot.

The project's A10 AOP work has already established the exact event-7 slots:
`0x210edeff0` and `0x210edf018` contain the two 64-bit IORVBAR values, and event
7 replays them on wake **[M]**. The A9 sibling measurement on a Pongo boot read
`AOP_SRAM_LOCK_SET=0`, event 7 at `0x87edf5000` with 632 commands, and both
IORVBAR slots containing `0x87aadc001` — an independent validation of the
two-slot replay mechanism **[M]**. The A10 doc's own conclusion is that editing
event 7 *after* `AOP_SRAM_LOCK_SET` is refused, but "arrange the event-7 data
before the lock is asserted during an earlier boot/sleep phase" remains open
**[M]+[I]**.

This is the opening for the two boot-chain mechanisms in §7. They are
**pre-lock patches**, not the closed runtime AOP write. They use the boot chain's
authority before the SRAM lock, and they require one DFU boot. They do not write
syscfg, NVRAM or boot-firmware storage; the patch is in RAM (AOP SRAM /
kernelcache), so a cold reboot restores the stock state.

### 3.4 dmaFail / Gallium (A12–A16)

"dmaFail" and "Gallium" are the same vulnerability/exploit class, not two
independent methods. Kaspersky disclosed CVE-2023-38606 after Operation
Triangulation; Google's Coruna analysis later showed the same exploit was used in
that kit under the name **Gallium**, targeting iOS 14.x and fixed in 15.7.8/16.6
**[P]**. The Dopamine 2.x implementation is the public code.

The mechanism **[P]**:

- undocumented AGX/GPU MMIO at `0x206040000`, `0x206140000`, `0x206150000`;
- the GPU has no DART covering this path, so it can write cache lines for
  arbitrary physical addresses;
- the exploit writes a 64-byte aligned cache line, triggers write-back, and gets
  a physical write primitive;
- it uses that primitive to patch PPL-protected page tables (and `__PPLDATA`),
  which is a complete PPL bypass on the affected A12–A16 range (with an extra
  register needed on A15/A16 for some versions);
- when aimed at `__TEXT_EXEC`/CTRR, the write-back reaches AMCC and is rejected.
  Kaspersky saw one transient `__TEXT_EXEC` modification ("Undefined Kernel
  Instruction" panic at the expected address) and AMCC panics on the other
  attempts. The Apple Wiki summarizes it exactly: "the AMCC will reject the write
  as it is within the read-only kernel code region. This is why there were
  initial rumours of dmaFail being a KTRR bypass."

On A10 there is no AGX debug/DMA block: the Trigon `Exploit/info.c` populates
`gDeviceInfo.agx` only for A12 and newer, and the local GFX requester study
confirms there is no established A10 equivalent **[B]**. A10's closest
requester is the Fender/GFX firmware cache poisoning used in modes 51–55, which
is a different primitive: it can write ordinary DRAM, but AMCC rejects the
locked-range destination (mode 54) and L2 rejects the CPU debug aperture (mode
55). Do not port the dmaFail register block to A10; those addresses are not the
same block and are unsupported.

### 3.5 momentarius (A12/A13 PPL)

momentarius is a PPL bypass by the same broad class: an `IOMobileFramebuffer`
client drives the GPU firmware across a power/reset edge, continuously
republishes a poisoned cache line, and uses a firmware-side store to write PPL
page tables; `momentarius_tlb_flush` makes the PTE change effective. It targets
the PPL page tables, not the CTRR range.

The project reused the methodology for the data-only Fender store (mode 51) and
the dual-cache PTE poison (mode 53). Those proved a Fender/GFX-requester 32-bit
write to chosen ordinary DRAM, then AMCC rejected the same store at the locked
range (mode 54). On A10 there is no PPL, so the only analogous target is the
AMCC range, which is closed. momentarius contributes a methodology, not an A10
KTRR bypass.

### 3.6 Trigon / CVE-2023-32434 (A9–A16)

Trigon is the project's delivery primitive, not a KTRR bypass. It gives kernel
physical read/write through the `mach_make_memory_entry`/`vm_map` integer
overflow. On A10 it uses the AMCC limit registers to find the kernel base (A11
panics on page tables inside the range), and IORVBAR as an alternative oracle on
non-KTRR devices. The project already has Trigon → libkrw; do not re-port it.
The one transferable artifact is the `iboot-handoff` page, a retained DRAM page
that contains its own physical address and survives sleep — useful as the m1n1
handoff record, not as a redirect.

### 3.7 PAC/PPL/SPTM bypasses (A12+)

- **PAC bypasses** (e.g. Coruna's `breezy`/`seedbell`) defeat pointer
  authentication. They do not change code bytes or page tables. A10 has no PAC.
- **PPL bypasses** other than dmaFail: Coruna's `Quark` (iOS 13), `Carbone`
  (15.0–16.7.6), `Sparrow` (17.0–17.3), `Rocket` (17.1–17.4). These are page-table
  or PPL-metadata primitives. They are useful on A12+; A10 has no PPL.
- **SPTM** (A15+/M2+, iOS 17+) is a higher-privilege monitor at GL2 using the
  Guarded Execution Feature; it is the sole authority for memory retyping and
  page mapping. The public dmaFail/Gallium record predates SPTM and is a PPL
  bypass. Do not claim a measured SPTM bypass from it. The structural argument
  (foreign master, no DART) is not enough, because SPTM's memory-ownership rules
  may cover the target; that would need its own evidence.

### 3.8 Hardware debug/JTAG and fault injection

The Bonobo/OpenOCD T8010 config uses DAP AP1 at `0xc2010000`/`0xc2110000` and
halts via `0x202040000`/`0x202140000`. A live SWD/JTAG port would bypass KTRR
entirely (halt at reset, set PC, run), but it requires opening the phone and is a
physical-access primitive. Siguza's attack list also includes rowhammer, voltage
faults and power glitching; none is a practical software path here. Record them
as out of scope, not as candidates.

### 3.9 Closed candidates (do not reopen)

The following are already measured closed or structurally impossible on this
target. They are listed so the next reader does not re-derive them:

| Candidate | Why closed |
|---|---|
| Direct `EDITR` instruction injection | Accepted write, `EDSCR.ERR`, no retire; all states tested |
| GFX/Fender as an alternate `EDITR` requester | Exact 4-byte Device PIO reached L2, rejected as `addr map hole/size mis-match`; requester class blocked |
| PMP direct write into locked AOP SRAM | Status `0x13`; original word unchanged |
| dmaFail/Gallium as an A10 KTRR solution | A12+ AGX block absent; A10 Fender write rejected by AMCC (mode 54) |
| Post-lock private-DRAM execution | `ESR 0x8600000f` with executable leaf and parent PXN clear |
| Reset vector outside AMCC | Corrected live read: `covered=yes`, page index `0xdec` |
| AMCC lock open after system sleep | `0x2000007ec` reads `0x1` before and after `IOPMSleepSystem` |
| Late IORVBAR/PMP-at-P0 write | IORVBAR already `0x033e8001` (lock=1) at the earliest P0 sample |
| Pre-lock data-dependent control pointer | Only `lockdown_done`, a self-loop; bounds self-loop; handlers validated |
| Yalu pinst/range bug | Pinst outside CPU range; `check_instruction` guard present |
| Re-porting Trigon/libkrw | Finished dependency |

---

## 4. Why dmaFail/Gallium bypasses PPL/SPTM but AMCC rejects CTRR

The shortest correct picture is a path diagram:

```text
CPU (EL1) ──MMU / PPL / SPTM──┐
                              ├── fabric ── AMCC ── DRAM
GPU / AGX ──(no DART)─────────┘
```

- **PPL/SPTM are on the privileged-monitor path.** They mediate the kernel's
  page-table and code-signing updates. They do not see a transaction issued by
  the GPU unless a DART/IOMMU on the GPU path translates or filters it. On the
  dmaFail target the GPU has no DART covering the AGX debug path, so its cache
  write reaches the page-table physical page without a PPL/SPTM check. The
  page-table page is ordinary DRAM, outside the CTRR range, so AMCC permits the
  write. The PTE changes, the CPU's next table walk sees it, and the PPL bypass
  is complete.

- **CTRR/KTRR is on the memory-controller path.** AMCC sees every master, CPU or
  GPU. It does not care about page tables, PPL or SPTM; it only checks the
  physical address against the RoRgn. A GPU write to `__TEXT_EXEC` reaches AMCC
  and is discarded, with an AMCC error. That is why the same primitive that
  defeats PPL is stopped by CTRR.

- **The cache nuance.** The GPU writes a cache line, not DRAM directly. A CPU
  fetch can transiently see the modified line before write-back, which explains
  Kaspersky's one-time `__TEXT_EXEC` "Undefined Kernel Instruction" panic. When
  the line is evicted, AMCC rejects the write-back and panics. This is not a
  persistent, read-back protected write, and it is not a reliable patch
  primitive. The acceptance test in §2.1 is deliberately stricter than "the
  bytes were visible once."

- **Why a page-table bypass alone cannot execute m1n1 on A10.** Even with a
  perfect PTE primitive, the core's CTRR check still rejects an EL1 fetch
  outside the locked range, and still rejects an EL1 write inside it. Apple's
  `ctrr_test` proves the PTE bits are overridden **[S]**. On A12+, a PPL bypass
  is still valuable because it lets the attacker modify PPL data, code-signing
  state and user mappings, and because the kernel's own page-table writes are
  otherwise mediated; it is not valuable as a way to make the CTRR range
  writable or executable.

- **SPTM caveat.** The public dmaFail/Gallium evidence is PPL (iOS 12–16.5). SPTM
  appears on A15+/M2+ with iOS 17; it is a higher-privilege monitor with its own
  memory-ownership and retyping rules. The same "foreign master, no DART"
  structural argument may or may not apply; do not claim a measured SPTM bypass
  without evidence. What is safe to say is that the *class* (a page-table write
  that does not go through the CPU monitor) is the class SPTM is designed to
  govern, and that CTRR/AMCC remains a separate, downstream check either way.

---

## 5. Why Apple added PAC/PPL/SPTM without eliminating KTRR

Apple's own platform-security table makes the layering explicit **[P]**:

| Feature | A10 | A11 | A12–A14 | A15–A18 | M1 | M2–M4 |
|---|---|---|---|---|---|---|
| Kernel Integrity Protection (KTRR/CTRR) | yes | yes | yes | yes | yes | yes |
| Fast Permission Restrictions (APRR) | — | yes | yes | yes | yes | yes |
| Pointer Authentication (PAC) | — | — | yes | yes | yes | yes |
| Page Protection Layer (PPL) | — | — | yes | (SPTM from iOS 17) | yes | — |
| Secure Page Table Monitor (SPTM) | — | — | — | yes | — | yes |

A10 also has no EL2 or EL3 (the debug ID register reads `0x12` **[M]**), so there
is no higher-privilege monitor level to host a PPL/SPTM-style layer; KTRR is the
only hardware integrity layer on that SoC. That is why the A12+ page-table
bypasses have no A10 analogue.

The layers protect different assets:

| Layer | Asset | Attacker it stops | Enforcement | Cost |
|---|---|---|---|---|
| KTRR/CTRR + AMCC | Physical bytes of kernel/driver code and const data; EL1 execute range | Any bus master writing code; any EL1 fetch outside the range | Core range registers + memory controller | Cheap range check |
| PAC | Function pointers, return addresses, thread state | Memory-corruption control-flow hijack | Pointer signatures | Per-pointer sign/verify |
| PPL/SPTM | Page tables, code-signing state, PPL data | A compromised kernel rewriting translations | Higher-privilege monitor / GL2 | Slow-path traps |
| APRR | Per-thread execute permission | JIT/executable-memory attacks | Fast permission registers | Very cheap |

Why they are complementary, not substitutes:

1. **KTRR protects bytes; PAC protects pointers; PPL/SPTM protect translations.**
   A kernel attacker with an arbitrary write can (a) patch code, (b) corrupt a
   function pointer, or (c) rewrite a PTE. KTRR stops (a); PAC raises the bar on
   (b); PPL/SPTM stop (c). Removing KTRR would reopen (a) while leaving (b) and
   (c) protected — a strictly worse trade.

2. **PPL/SPTM build on a lower immutable root.** Apple describes PPL as
   building on KIP and Fast Permission Restrictions; the monitor's code and the
   kernel page tables it protects must be immutable against bus-master writes.
   KTRR/CTRR + AMCC is that root. If KTRR were removed, a kernel or DMA attacker
   could patch the monitor's backing code or the kernel page tables and collapse
   the higher layer. Apple's design keeps the root of trust below the monitor.

3. **KTRR/AMCC is the only layer that filters all bus-master writes by
   physical address.** PPL/SPTM mediate CPU accesses and may own DARTs for some
   devices, but a no-DART path bypasses them. The dmaFail history is the proof:
   the same primitive defeated PPL but not AMCC. Removing AMCC/KTRR would turn
   every no-DART peripheral into a kernel-code patch primitive.

4. **KTRR is cheap; PPL/SPTM are expensive.** A range check on every EL1 access
   is negligible; trapping every page-table update is not. Keeping KTRR lets the
   fast path stay fast while the monitor handles rare privileged operations.

5. **Independent failure modes.** A bug in PAC doesn't imply a KTRR bypass; a bug
   in PPL doesn't imply a KTRR bypass. Layering forces an attacker to chain
   multiple primitives, which is exactly what the historical record shows:
   Yalu needed a range bug plus protected-code ROP; KTRW needed debug plus a
   skippable lock; dmaFail needed a no-DART GPU plus PPL page tables. Each layer
   forces a new primitive.

6. **CTRR is the evolution, not the removal.** A12+ keeps the AMCC read-only
   region and the same `S3_4_C15_C2_3/4` range registers; XNU's `ctrr_test` uses
   them for the same RO/NX checks. Apple renamed/hardened the core-side
   implementation and added APRR/PAC/PPL around it. The KIP feature is still
   listed for A10 through A19/M5. The premise "added PAC/PPL/SPTM without
   eliminating KTRR" is true because KTRR/CTRR is the base layer, not a legacy
   feature.

A causal reading of the history:

- Yalu (A10, iOS 10.1.1) exploited writable reset-path data and a range
  off-by-one. Apple fixed the range, moved boot args to read-only memory, and
  added `check_instruction` guards around pinst.
- KTRW (A11, iOS 12–13) exploited the external debug unit. A12 no longer
  exposes that aperture on production silicon and added PAC and PPL; the debug
  registers no longer work on A12.
- dmaFail/Gallium (A12–A16) exploited a no-DART GPU path to bypass PPL. Apple
  fixed the MMIO ranges and kept AMCC/CTRR; the PPL bypass did not become a
  KTRR bypass.
- SPTM (A15+, iOS 17) moved page-table authority to a higher privilege level and
  added TXM; KIP/CTRR remains underneath.

This is defense in depth with distinct assets, not a sequence of replacements.

---

## 6. Translation table: what each method needs on D101/A10

| Method | Primitive class | A10 has it? | Exact target evidence | Verdict |
|---|---|---|---|---|
| Yalu half 1 (writable reset-path data) | pre-lock data/control | No | `BootArgs` in `__DATA_CONST`; only `lockdown_done` writable, self-loop | **Closed** |
| Yalu half 2 (pinst range bug + ROP) | protected-code ROP | No | CPU range ends `0xfffffff00776bfff`; pinst at `...770000`; guard `0xd65f03c0d5182020` | **Closed** |
| KTRW (A11 debug) | debug injection + pre-lock patch | Partial | Halt/read/restart work; `EDITR` ERR; `EDECR` 0; vector self-loop | **Open, reduced**; missing instruction execution/single-step |
| checkm8/pongoOS (`iorvbar_yeet`, `recfg_yoink`) | boot-chain pre-lock patch | Yes (DFU) | A10 IORVBAR 0x202050000/0x202150000; AOP 0x210000100/11c/120; event-7 slots 0x210edeff0/0x210edf018 | **Open**; best enabler |
| dmaFail/Gallium (AGX DMA) | PPL/SPTM page-table bypass | No | No A10 AGX block; Fender write to AMCC rejected (mode 54) | **N/A / closed** |
| momentarius (GPU firmware) | PPL page-table bypass | No PPL | Fender data-only store proven; AMCC destination rejected | **N/A / closed** |
| Trigon | kernel physical R/W | Yes | Already integrated; AMCC base oracle | **Proven delivery** |
| PAC bypass | pointer integrity | No PAC | A10 has no PAC | **N/A** |
| PPL/SPTM bypass (Carbone/Sparrow/Rocket) | page-table | No PPL/SPTM | A10 no PPL; page-table-only blocked by CTRR | **N/A** |
| JTAG/SWD | physical debug | Unknown | Bonobo T8010 config; requires case open | **Out of scope** |

---

## 7. Ranked transferable mechanisms for the m1n1 warm jump

The ranking is by estimated probability of producing **one** entry into retained
m1n1 in this project's constraints. It is not a claim that any of these has been
flown. The estimates are subjective and are marked **[N]**.

Two costs are shown separately because they change the ranking:

- **DFU cost**: one checkm8/pongoOS boot per test session (the patch is in RAM;
  a cold reboot restores stock).
- **Runtime cost**: no DFU, from a jailbroken iOS.

### M1. Boot-chain AOP reconfiguration IORVBAR redirect — 55–70% **[N]**

**Mechanism.** Use pongoOS `recfg_yoink` to prevent `reconfig_lock()`, then
modify `recfg_soc_w64` so the AOP's IORVBAR write installs a retained m1n1
physical address instead of the current XNU vector. Boot iOS normally (the
initial boot is expected to use iBoot's IORVBAR, not event 7; verify this in the
first test). Stage/load m1n1 in a reserved DRAM region and reserve it in the
device tree/boot args so iOS does not allocate it. Trigger a system sleep/wake
(`IOPMSleepSystem`, mode 50). On wake, event 7 (`AOP_DDR_AWAKE_POST`) writes
`IORVBAR = m1n1`; the AP core starts at m1n1 with its KTRR registers clear. The
XNU reset vector never runs.

**Why it is a different mechanism from the closed runtime AOP write.** The
closed result is: editing event 7 *after* `AOP_SRAM_LOCK_SET` is refused
(status `0x13`, original word unchanged) **[M]**. M1 edits the sequence *before*
the lock, through `recfg_yoink`, which is exactly the window pongoOS owns. It is
a boot-chain pre-lock patch, not a late AP/AOP write. The project's own A10 doc
lists "arrange the event-7 data before the lock is asserted during an earlier
boot/sleep phase" as still open **[M]+[I]**.

**Exact patch.** In `third_party/pongoOS/src/drivers/recfg/recfg_soc.c`,
`recfg_soc_w64` currently does:

```c
*data = *(volatile uint64_t*)iorvbar & 0x0000ffffffffffff;
```

Change the IORVBAR value to the m1n1 PA, preserving the read-only upper bits and
clearing the lock bit:

```c
uint64_t cur = *(volatile uint64_t*)iorvbar;
*data = (cur & 0xfffffff000000000ULL) |
        (m1n1_pa & 0x0000000ffffff800ULL);   /* bits [35:11], lock=0 */
```

The event-7 data slots `0x210edeff0` and `0x210edf018` contain the two values
**[M]**; the callback intercepts the writes to the corresponding IORVBAR
registers. The AOP does the final write at the legitimate time; no race with the
register is needed.

**Missing primitives.**

1. A pongoOS build with the `recfg_soc_w64` substitution above (research/spec
   only here; the owner builds).
2. An m1n1 image at a fixed physical address that survives the sleep and is not
   reused by iOS. pongoOS can reserve/load it before boot; or iOS stages it at a
   fixed reserved PA. The project already has the m1n1 image and retained-DRAM
   work.
3. A trigger that runs event 7: a real system sleep/wake. The project has a
   reliable `IOPMSleepSystem` path (mode 50).
4. A recovery path if m1n1 fails: DFU/palera1n can restore; the patch is RAM-only.
5. Verification that the initial iOS boot does not consume the patched event-7
   value. If it does, the AP enters m1n1 before iOS; that is still an m1n1 entry,
   but it changes the test sequence.

**Smallest decisive test.** Boot the patched pongoOS; confirm iOS boots and that
the live IORVBAR is still the XNU vector (`0x8037b0001`-style, lock bit set or
clear) before sleep. Then call `IOPMSleepSystem`; after wake, look for m1n1's
USB/serial or its first retained-DRAM cookie. If the AP never reaches m1n1,
read the event-7 slots and IORVBAR through a second boot to see whether the AOP
consumed the patched value.

**Risks.** The AOP sequence may be used on the initial boot; the m1n1 region may
be clobbered by DDR restore; m1n1 may need the AP's MMU-off entry state and a
known stack. All are testable in one DFU cycle. This is a boot-chain workstream,
not a runtime KTRR bypass; label it accordingly.

### M2. Boot-chain reset-vector trampoline — 45–60% **[N]**

**Mechanism.** Patch the kernelcache's `LowResetVectorBase + 0x404` to a
four-instruction branch to a retained m1n1 physical entry, before XNU locks
AMCC. The page entry at `+0x0` still branches to `+0x400`; the first instruction
`msr oslar_el1, xzr` clears the OS lock; the patch at `+0x404` replaces
`msr daifset` and the first three `movk`s with:

```text
movz x0, #(m1n1_pa >>  0) & 0xffff
movk x0, #(m1n1_pa >> 16) & 0xffff, lsl #16
movk x0, #(m1n1_pa >> 32) & 0xffff, lsl #32
br   x0
```

That is 16 bytes at file offset `0x134404` (VA `0xfffffff007138404`). m1n1 must
mask interrupts early because `DAIFSET` was overwritten; alternatively patch at
`+0x400` with five instructions and clear OSLAR in m1n1. The patch is inside
the AMCC range but is written before lockdown; after lockdown it is read-only
and persists. XNU does not rewrite the vector page.

**Why it works.** The next CPU0 idle/deep-sleep reset enters the patched vector
with the MMU off and KTRR clear, and branches to m1n1 before the lock writes.
The AMCC range is already locked, but m1n1 runs from ordinary DRAM and does not
need to write kernel text.

**Missing primitives.**

1. A pongoOS/checkra1n kernelcache patcher that writes the 16-byte trampoline
   before XNU boots. This is the same class as existing checkra1n kernel patches;
   the exact patch site is known.
2. A fixed m1n1 physical address within the `movz`/`movk` encoding (any 64-bit
   PA; low DRAM is fine).
3. A CPU0 reset trigger (idle reset or system sleep) and a recovery path.
4. Verification that the patch is not overwritten by XNU's boot or by the
   kernelcache's own relocation. The vector page is not a relocation target.

**Smallest decisive test.** Boot with the patched kernelcache; let iOS run;
trigger one CPU0 idle reset (or system sleep) and look for m1n1. If the phone
panics at the vector, the patch was not installed at the executed physical
address or the branch target was wrong; the panic PC/FAR tells which.

**Risks.** Patching kernel text is more invasive than M1; a wrong branch target
can hang the boot. But the patch is in RAM, and DFU recovers. It does not write
syscfg/NVRAM/boot-firmware storage.

### M3. KTRW-shaped A10 debug pre-lock PC steering — 25–35% **[N]**

**Mechanism.** Boot demoted (`palera1n -d`) so the production status is clear and
XNU maps/unlocks the documented CoreSight windows. Park CPU0 in the pre-lock
loop (`lockdown_done = 0`), halt it (state L), and use the debug unit to set PC
to the m1n1 physical entry, then restart. This is KTRW's *idea* (pre-lock PC
change) without KTRW's exact recipe (single-step + `x17=0`).

**Why it is lower than M1/M2.** It requires the A10 debug unit to execute an
instruction or write a PC register, and the measurements say it does neither
reliably: `EDITR` sets `EDSCR.ERR` in state L; `EDECR` reads 0; the vector's
`cbz` self-loops, so setting `x17=0` is not a skip. The only path is a direct PC
change via DLR/ELR or an injected branch, which still needs instruction
execution or a working DTR write. Halt, restart and outbound DTR reads are
proven, so the failure is narrow but central.

**Missing primitives.**

1. Demoted boot (one DFU) to separate production fuse from architectural reduce.
2. `EDITR` execution in state L (currently `EDSCR.ERR`), or a working DTR write
   to a PC register (`DLR_EL0`/`ELR_EL1`).
3. A way to set PC past `+0x468` or directly to m1n1; `x17=0` is wrong for this
   vector.
4. Single-step is not strictly required if PC can be set directly; but without
   instruction execution, there is no way to set it.
5. Restart (bit 30) works; keep it.

**Smallest decisive test.** Demoted boot; park CPU0 in state L; try one `nop`
through `EDITR` and one `msr dlr_el0, xN`/readback. Pass = instruction retires
with `EDSCR.ERR` clear, or DLR accepts the m1n1 PA. Then restart and observe.
This is the same hardware question as lane 7 R1/R2; this lane adds the exact
vector-shape correction and the missing-primitive list, not a new flight.

### M4. True AMCC protected write via a new requester — 5–10% **[N]**

**Mechanism.** Find a bus master that can write a word inside
`[0x801cb8000, 0x803de8000]` and read it back, without an AMCC error. The known
requesters are closed: GFX/Fender (mode 54), Fender to EDITR (mode 55), PMP to
locked AOP SRAM. The only open requester class is the SmartIO firmware mapper
(lane 4), which has a 36-bit LPAE path and may share the AOP/PMP fabric
authority. The current gate is a harmless read of the AOP wrapper identity at
`0x210800008`; do not test a write until that read passes.

**Acceptance test.** First write the existing value of a chosen protected word and
read it back (safety rung). Then write a different value and read it back; only
the different-value read-back proves a true write. A same-value read-back alone
is not enough; it could be a cache alias. Any AMCC error is a negative. This is
the strict §2.1 test.

**Why it is low.** Every measured requester that reaches AMCC is rejected at the
protected boundary. The SmartIO path is unproven even for a read. A true write
would also need to survive the core fetch rule if used for code, and would need
to patch both pinst and the `check_instruction` guard if used for Yalu-style
execution. That is a two-segment atomic write, which is a much higher bar.

**Do not duplicate.** Lane 4 owns the SmartIO discriminator; lane 6 owns the
fabric/L2 requester analysis. This lane only records the acceptance test and the
fact that no known requester qualifies.

### M5. PPL/SPTM page-table bypass — 0% on A10 for this goal

A10 has no PPL/SPTM. Even a perfect page-table primitive would still be stopped
by the CTRR fetch rule (Apple's `ctrr_test` shows PTE permissions do not
override CTRR). A page-table primitive can map ordinary DRAM, but m1n1 is
already in ordinary DRAM and can be entered with the MMU off; the problem is the
core's fetch check after KTRR is locked, not the mapping. This class is relevant
to A12+ jailbreaks, not to the A10 warm jump.

### M6. Protected-code ROP / Yalu — 0% for code execution, data/state only

The project's saved-context ROP is proven and useful for data/state preparation
and for calling in-range XNU gadgets. It cannot execute m1n1 or pinst. The
gateway flight already measured the exact failure (`ESR 0x8600000f`) with an
executable leaf and parent PXN clear. Do not fly it again. Yalu's range bug is
closed on 18A8395; do not re-derive it.

### M7. IORVBAR/AOP runtime writes — 0% (closed)

The PMP-at-P0 IORVBAR write is already locked (`0x033e8001`), the known AOP
callback never observes an unlocked vector, and editing event 7 after
`AOP_SRAM_LOCK_SET` is refused. Do not reopen these. M1 is different: it patches
the sequence *before* the lock, through the boot chain.

### M8. Hardware debug port (JTAG/SWD) — high if exposed, physical access required

The Bonobo/OpenOCD T8010 config and the documented per-CPU halt/EDITR windows
would give a complete solution (halt at reset, set PC, run) if the production
SoC exposes a live SWD/JTAG port. It requires opening the phone; the owner
decides. Not a software lane.

### Ranking summary

| Rank | Mechanism | Class | DFU cost | Runtime? | Probability | Missing primitive |
|---|---|---|---|---|---|---|
| 1 | AOP reconfig IORVBAR redirect (M1) | boot-chain pre-lock patch | one | no (warm wake after setup) | 55–70% | pongoOS `recfg_soc_w64` substitution; fixed m1n1 PA; sleep trigger |
| 2 | Reset-vector trampoline (M2) | boot-chain pre-lock patch | one | no (warm reset after setup) | 45–60% | kernelcache patch at `+0x134404`; m1n1 PA; reset trigger |
| 3 | KTRW-shaped A10 debug PC steering (M3) | debug injection + pre-lock patch | one (demote) | yes | 25–35% | `EDITR` execution or DTR PC write; PC set past `+0x468` |
| 4 | True AMCC write via new requester (M4) | true protected write | maybe | yes | 5–10% | requester write + readback inside AMCC; SmartIO read gate |
| 5 | PPL/SPTM page-table bypass (M5) | page-table | — | — | 0% on A10 | no PPL/SPTM; CTRR fetch rule still applies |
| 6 | Protected-code ROP / Yalu (M6) | protected-code ROP | — | yes | 0% code exec | pinst/range bug absent; only data/state |
| 7 | Runtime IORVBAR/AOP write (M7) | late protected write | — | yes | 0% | already locked/refused |
| 8 | JTAG/SWD (M8) | physical debug | — | — | high if exposed | case open, live port |

If the project requires a **pure runtime** jump with no DFU, the ranking is
M3 (25–35%) → M4 (5–10%) → M5/M6/M7 (0%). If a **single DFU boot per session** is
acceptable, M1 and M2 are the highest-probability ways to actually enter m1n1.
They do not weaken the runtime KTRR model; they use the boot chain's pre-lock
authority to install the entry.

---

## 8. Falsifiers — what would change these rankings

- **M1 is not the intended post-iOS jump** if the patched AOP sequence is
  consumed on the initial boot (it becomes an early m1n1 entry), if the AOP
  rewrites IORVBAR from another source after the event-7 write, if the m1n1
  region is clobbered by DDR restore, or if m1n1 cannot start from the AP's
  MMU-off post-wake state. A single DFU boot with a read-only IORVBAR sample
  before/after sleep decides the first two.
- **M2 fails** if the kernelcache patch is not applied at the executed physical
  address, if XNU rewrites the vector page, or if the branch target is wrong.
  The panic PC/FAR from one boot decides it.
- **M3 fails** if a demoted boot still gives `EDSCR.ERR` on a `nop` and DLR
  rejects a write. Then the A10 debug block is architecturally reduced for
  instruction execution, and only M1/M2/M4 remain.
- **M4 fails** if the SmartIO read of `0x210800008` does not return the AOP
  identity, or if a same-value write cannot be read back. Do not test a
  different-value write before the read gate.
- **The whole model changes** if a checkra1n/pongoOS boot is found to leave
  KTRR/CTRR unlocked (read `lockdown_done`, `ctrr_begin/end`, AMCC lock on such
  a boot). The project's model assumes the kernel locks both; a boot-chain patch
  that skips the lock would be a different, much easier world. Verify before
  relying on it.
- **If the reset-vector page is found outside AMCC** on a future boot, M2 could
  be done at runtime with a Fender store; the corrected live read says
  `covered=yes`, so this is not the current expectation.

---

## 9. Sources

### Local primary sources (read here)

- `AGENTS.md` — boot chain, Ghidra policy, device-write rules.
- `docs/kpp/A10-WARM-JUMP-LEDGER.md` — measured state, mode 54/55, closed
  candidates, flight log.
- `docs/kpp/research/lane7-historical-a10-primitives-20261213.md` — Yalu/KTRW/
  dmaFail summaries, A10 differences, ranked mechanisms.
- `docs/kpp/experiments/a10-ktrr-locked-20261126.md` — §9 KTRW details, §15
  exact 18A8395 addresses and reset vector.
- `docs/kpp/experiments/a10-debug-inbound-20261127.md` — A10 ED states, `EDITR`
  refusal, `EDECR` read 0, status words.
- `docs/kpp/experiments/a10-aop-sleep-entry-20261210.md` — AOP event-7 slots,
  `AOP_SRAM_LOCK_SET` negative, open "before lock" route.
- `docs/kpp/experiments/a10-gfx-foreign-requester-20261210.md` — no A10 AGX
  debug block; Fender requester differs.
- `docs/kpp/experiments/a10-el1-editr-rop-20261212.md` — direct EDITR negative.
- `docs/kpp/experiments/a10-ktrr-locked-20261126.md` §15.1–15.5 — exact
  18A8395 addresses, CPU-data offsets, debug plan.
- `build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3` —
  disassembly of `LowResetVectorBase` and `__LAST.__pinst` (this lane; SHA-256
  in the header).
- `third_party/xnu-8796.141.3/osfmk/arm64/pinst.s` — `check_instruction`,
  pinst constants.
- `third_party/xnu-8796.141.3/osfmk/arm64/platform_tests.c` — `ctrr_test` RO/NX
  semantics (CTRR independent of PTE bits).
- `third_party/xnu-8796.141.3/osfmk/arm64/start.s` — KTRR reset path and
  `pinst_spsel_1`.
- `third_party/pongoOS/src/boot/patches.S` — `iorvbar_yeet`, `recfg_yoink`,
  A10 IORVBAR/AOP addresses.
- `third_party/pongoOS/src/drivers/recfg/recfg_soc.c` — `recfg_soc_w64`
  IORVBAR callback and `recfg_soc_sync`.
- `third_party/dopamine/Application/Dopamine/Exploits/dmaFail/dmaFail.c` — A12–
  A16 GFX DMA primitive, `physwritebuf_ppl`.
- `third_party/momentarius/src/momentarius.c` — PPL page-table write methodology.

### Public primary sources

- Siguza, "KTRR" (2018): <https://blog.siguza.net/KTRR/> — MMU and AMCC ranges,
  pinst design, attack checklist.
- Brandon Azad / Project Zero, "KTRW: The journey to build a debuggable iPhone"
  (2019): <https://googleprojectzero.blogspot.com/2019/10/ktrw-journey-to-build-debuggable-iphone.html>
  — A11 debug sequence, A10 "partially functional" note.
- Project Zero, "A survey of recent iOS kernel exploits" (2020):
  <https://googleprojectzero.blogspot.com/2020/06/a-survey-of-recent-ios-kernel-exploits.html>
  — counts the two public KTRR bypasses (Yalu, KTRW).
- Kaspersky, "Operation Triangulation: The last (hardware) mystery" (2023):
  <https://securelist.com/operation-triangulation-the-last-hardware-mystery/111669/>
  — AGX DMA, PPL bypass, AMCC rejection, the one-time `__TEXT_EXEC` result.
- The Apple Wiki, "dmaFail":
  <https://theapplewiki.com/wiki/DmaFail> — GFX no DART, AMCC rejects CTRR,
  Gallium naming.
- Google Threat Intelligence, "Coruna: The Mysterious Journey of a Powerful iOS
  Exploit Kit" (2026):
  <https://cloud.google.com/blog/topics/threat-intelligence/coruna-powerful-ios-exploit-kit>
  — Gallium = CVE-2023-38606, iOS 14.x; PPL bypass table.
- Apple Platform Security, "Operating system integrity" (2026):
  <https://support.apple.com/guide/security/operating-system-integrity-sec8b776536b/web>
  — KIP, APRR, PAC, PPL, SPTM table and descriptions.
- Steffin & Classen, "Modern iOS Security Features — A Deep Dive into SPTM, TXM,
  and Exclaves" (2025): <https://arxiv.org/abs/2510.09272> — SPTM at GL2, GXF,
  SPTM as sole memory-retyping authority.
- lambdaconcept, Bonobo T8010 OpenOCD config:
  <https://raw.githubusercontent.com/lambdaconcept/bonobo-configs/master/t8010.cfg>
  — external debug/JTAG geometry.

### Project measurements reused (not re-flown)

- `build/kpp/a10-aop-trigon/logs/179711847738843-inventory/...` — AMCC range,
  IORVBAR, `covered=yes`.
- `build/kpp/a10-aop-trigon/logs/179710774079614-gfx-amcc-cookie/...` — mode 54
  AMCC error and `MCCAFERRLOG`.
- `build/kpp/a10-aop-trigon/logs/179711489623283-gfx-editr-nop/...` — mode 55
  L2 rejection.
- `build/kpp/a10-aop-trigon/logs/PMP-EDSCR-PROOF.txt` — EDSCR `0x02013c02`.
- `docs/kpp/experiments/a10-debug-inbound-20261127.md` §2.7 — state L/R/N status
  words and `EDITR` behavior.
- `docs/kpp/experiments/a10-aop-sleep-entry-20261210.md` §2 — event-7 slots
  `0x210edeff0`/`0x210edf018`; A9 Pongo `AOP_SRAM_LOCK_SET=0` sibling read.

---

## 10. One-line hand-offs

- **Orchestrator:** M1 and M2 are the highest-probability m1n1 entries but are
  boot-chain-enabled (one DFU). M3 is the only pure-runtime candidate and is
  gated on A10 `EDITR` execution/DTR PC write. M4 is lane 4's SmartIO gate.
- **Lane 1 (reset vector):** the 18A8395 vector is a self-loop at `+0x438`;
  `x17=0` is not a skip. A PC change past `+0x468` is required.
- **Lane 2 (AOP):** the "before lock" event-7 route is open; pongoOS
  `recfg_yoink` + `recfg_soc_w64` is the concrete mechanism. Do not confuse it
  with the closed after-lock write.
- **Lane 3 (debug):** halt/read/restart work; `EDITR` execution and `EDECR`
  single-step do not. The reduced path needs a PC/DLR write, not `x17=0`.
- **Lane 4/6 (requesters):** a true AMCC write needs a read-back acceptance
  test; no known requester passes. Do not test a different-value write before
  the SmartIO read gate.
- **Lane 8 (pre-lock data pointers):** there are none outside the protected
  range; M1/M2 change code/control, not data, so they are not a reopening.
