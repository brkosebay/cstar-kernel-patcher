# Swarm 2 — the minimum data-only / protected-code capability for a D101 warm m1n1 entry

Date: 2026-12-13. Research only: no device, no phone, no source or ledger edits.

Target: iPhone9,3 / D101AP / T8010 (A10), iOS 14.1 build 18A8395,
kernelcache `build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`
(size 40,189,952 B, SHA-256
`ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419`,
UUID `597E91FD-B237-853B-BAE5-E2E6DEBD2289`).

Inputs read first: `AGENTS.md`; `docs/kpp/A10-WARM-JUMP-LEDGER.md`;
`docs/kpp/experiments/a10-ktrr-locked-20261126.md` (§8, §9, §15);
`docs/kpp/experiments/a10-cpu1-saved-context-rop-20261211.md`;
`docs/kpp/experiments/a10-aop-sleep-entry-20261210.md`;
`docs/kpp/research/lane7-historical-a10-primitives-20261213.md`;
`docs/kpp/research/swarm2-historical-methods-20261213.md`;
`docs/kpp/research/swarm2-sio-sleep-reset-20261213.md`;
`docs/kpp/experiments/a10-debug-fabric-aliases-lane3-20261213.md`.
Binary and source: the exact 18A8395 kernelcache above (shared Ghidra `:8784`,
plus a local byte scanner); `third_party/xnu-8796.141.3` (`osfmk/arm64/start.s`,
`pinst.s`, `locore.s`) for the public source shape only, never as a byte source
for 18A8395; `build/third_party/orchard-m1n1` (`src/start.S`, `src/memory.c`,
`src/warm_*`) as the local m1n1 tree (the deployed tree is the HoolockLinux
`idevice` branch; the `_start`/`mmu_init` contract is the same upstream one).

Marks: **[B]** read in the exact 18A8395 binary (address given); **[S]** Apple or
vendor source in this workspace; **[M]** device measurement already in the repo;
**[P]** public primary write-up; **[I]** inference, not measured.

Scope of this lane: characterise the **smallest primitive** that would complete
a running-iOS → m1n1 → Linux transition, and either give the concrete chain or
prove that one irreducible capability is missing. This lane does **not** propose
another EDITR attempt, another GFX/Fender AMCC-range write, another private-DRAM
fetch, or another AOP/PMP IORVBAR timing experiment. Where it names one of those
families it changes the mechanism and says how.

---

## 0. Answer first

**The irreducible missing primitive is one pre-lock PC value on a resetting
core.** In Apple's terms: one accepted write to the per-CPU `IORVBAR`
(`0x202050000` / `0x202150000`) with bit 0 clear, *or* any equivalent pre-lock
branch input inside `LowResetVectorBase`. Everything else the chain needs
already exists in this project.

Two end states must be kept apart, because the project's goal is the second:

| End state | What it needs | Available from a running iOS 14.1? |
|---|---|---|
| m1n1 executing at EL1, **MMU off**, KTRR locked but unenforced | one EL1 fetch of an in-range page that contains an `msr sctlr_el1, x0` (or an `SCTLR` write), or a reset into our code | **No** in the measured surface; one unmeasured structural candidate (AMCC/CTRR boundary, §5) |
| Linux executing at EL1, **MMU on** | a core whose KTRR registers were never locked, i.e. pre-lock PC control | **No**; this is the irreducible primitive |

The reason the second is irreducible is exact and short:

1. With the MMU on, KTRR 1 permits an EL1 instruction fetch only when the
   fetched **physical address** is inside `[ctrr_begin, ctrr_end]`; EL0 and
   MMU-off fetches are exempt [P, and the exact 14.1 trap handler in §2.5].
2. The locked range contains no writable page: the AMCC `rRorgn`
   (`0x801cb8000..0x803de8000` on the test60 boot [M]) is expected to cover it
   — the reset-vector page is measured covered [M], and the full-range
   containment is inferred from the two independent range computations; §5's
   D1 read is exactly the check. The AMCC lock is one-way [P].
3. The only `msr sctlr_el1` in the whole image is at
   `__LAST.__pinst + 0x18` (`0xfffffff007770018`) [B], which is outside the CPU
   range and is only executable with the MMU off; its `check_instruction` thunk
   is reached only from the reset path [B].
4. The reset path's only writable input before the lock is `lockdown_done`
   (`0xfffffff0077d0e98`), and its consumer is `cbz w17, .` — a self-loop, not
   a skip [B].
5. After the lock, the writable inputs are data (`TPIDR_EL1`, `SP_EL1`,
   `SP_EL0`, the thread pointer) or the per-CPU reset handler, which is
   compared against two **physical constants** computed PC-relatively from the
   vector itself [B].

So the minimum data-only capability is literally **one MMIO store**:

- `*(u64 *)0x202150000 = m1n1_pa;` (CPU1; or `0x202050000` for CPU0), with
  bit 0 clear, then start/reset that core; or
- `*(u32 *)0x2000007ec = 0;` (AMCC `rRorgnLock`), then store `b m1n1_pa` into
  the reset vector page or into `ctrr_begin/end`, then reset a core.

The minimum protected-code capability is one jump to either in-range KTRR
writer (`0xfffffff00713845c` or `0xfffffff007271ee0`) with controlled
`x17/x19` (or `x9/x10`) **if** the CTRR lock did not freeze the range
registers. Siguza says it does; the exact build has no self-test for it; §8
makes it a 1–2 % test.

**Overall estimate for a complete data-only/protected-code-only Linux entry
from a running iOS 14.1: ≈5–8 %.** For reaching m1n1 with the MMU off:
~10 % (dominated by the §5 boundary hole). With a boot-chain assist
(checkm8/pongoOS, which unlocks IORVBAR at boot) the same chain is ~95–100 %
and is outside this lane's "no general KTRR bypass" constraint.

---

## 1. What "minimum" is being asked about

The ledger's target is "one pre-KTRR CPU0 PC redirect into retained m1n1".
This lane decomposes the transition into states and asks which state edge is
missing. The decomposition is deliberately independent of *how* the data is
written (libkrw `kwrite`, a user PTE alias, the saved-context ROP, or a
protected-text gadget), because those are all already proven somewhere in the
repo.

| State | Contents | Evidence |
|---|---|---|
| **S0** | iOS 14.1 running; libkrw kernel R/W; the finite saved-context ROP reaches a caller-selected protected PC and restores LR/SP | ledger `PROVEN` (Gate B, finite ROP, arbitrary private-page PC) |
| **S1** | m1n1 body staged in retained DRAM, cleaned to PoC; AMCC/KTRR untouched | existing loader design (`M1N1-ORCHARD-WARM-ENTRY.md`), `PROVEN` components |
| **S2** | ROP installs a chosen `TTBR0` root, runs `TLBI VMALLE1IS` + barriers, and branches to a caller-selected PC | ledger `PROVEN` (three gateway flights reached the exact PC) |
| **S3** | the target PC is an EL1 fetch of an **in-range** page whose contents can be made to execute `msr sctlr_el1, x0` (MMU-off transition), or the reset vector is entered pre-lock | **MISSING** |
| **S4** | m1n1 `_start` at EL1, MMU off, KTRR-enforced? no (MMU off) | existing A9 path `PROVEN`; on A10 only reachable from S3 |
| **S5** | m1n1 builds its own tables and sets `SCTLR_EL1.M=1` | local m1n1 `mmu_init` / `mmu_init_warm`; would fault if KTRR is locked and m1n1 is outside the range |
| **S6** | Linux runs | requires S5 to succeed, which requires a KTRR-clear core |

The whole document is about the **S2 → S3** edge, and about the second edge
**S4 → S5**, which is the real reason a KTRR-clear core is required.

### 1.1 The irreducibility argument in five steps

1. **With the MMU on, an EL1 fetch is legal only inside the CPU range.**
   Siguza states the rule; the 14.1 `check_ktrr_sctlr_trap` (`0x7131424`)
   implements the only tolerated exception, and the three gateway flights
   measured `ESR 0x8600000f` on an out-of-range executable leaf. [P]+[B]+[M]
2. **No page inside the CPU range is writable.** The AMCC read-only region is
   set by iBoot and locked once (`rRorgnLock = 1`); mode 54 measured the AMCC
   rejecting the GFX-requester store to `__LAST+0x100`; the CPU's own writes
   to the range are the same memory-controller path. The only structural
   escape is a range-boundary mismatch (§5), which is unmeasured. [P]+[M]+[I]
3. **No protected-text instruction can turn the MMU off.** The only
   `msr sctlr_el1` is `__pinst+0x18`, which is outside the CPU range and is
   reached through a `check_instruction` thunk that only the MMU-off reset
   path calls. §3's census proves there is no second site. [B]
4. **MMU-off EL1 is reachable only through a reset.** The reset path is the
   only code that writes SCTLR with the MMU off; a core reset is the only
   hardware event that starts it. [P]+[B]
5. **The reset path has no writable pre-lock PC input.** Before the
   unconditional lock at `0x713845c`, the only load from writable memory is
   `lockdown_done`, and its only consumer is a self-loop. After the lock, the
   only branch is `blr` to one of two physical constants. [B]

Therefore any successful data-only or protected-code-only chain must supply
exactly the thing step 5 says is absent: **one pre-lock PC value**. That is the
irreducible primitive. The rest of this document maps every candidate that
could supply it and its probability.

---

## 2. Exact reset / resume code in 18A8395

All addresses unslid. The binary is the exact D101/iPhone9,3 iOS 14.1
kernelcache named above. The public source shape is
`third_party/xnu-8796.141.3/osfmk/arm64/start.s`; the 14.1 binary matches it
with the KTRR branches taken and with the constants materialised.

### 2.1 `LowResetVectorBase` and the pre-lock window

`LowResetVectorBase` is at `0xfffffff007138000` (the `b` at offset 0 goes to
`0x7138400`); the physical reset address on the test60 boot was
`0x8037b0000 | 1` [M]. The pre-lock path is:

```
0xfffffff007138400  msr  oslar_el1, xzr          ; clear OS lock
0xfffffff007138404  msr  daifset, #0xf           ; mask everything
0xfffffff007138408  movk x0, #0x4455, lsl #48    ; permission pair 1
0xfffffff00713840c  movk x0, #0x4055, lsl #32
0xfffffff007138410  movk x0, #0x6666, lsl #16
0xfffffff007138414  movk x0, #0x6677
0xfffffff007138418  bl   0xfffffff00713c58c    ; check+branch -> __pinst+0x30
0xfffffff00713841c  movk x0, #0x4545, lsl #48    ; permission pair 2
0xfffffff007138420  movk x0, #0x101,  lsl #32
0xfffffff007138424  movk x0, #0x6767, lsl #16
0xfffffff007138428  movk x0, #0x101
0xfffffff00713842c  bl   0xfffffff00713c564    ; check+branch -> __pinst+0x28
0xfffffff007138430  adrp x17, 0x77d0000
0xfffffff007138434  ldr  w17, [x17, #0xe98]     ; lockdown_done
0xfffffff007138438  cbz  w17, .                  ; zero: self-loop, no reload
0xfffffff00713843c  adrp x17, 0x70e3000
0xfffffff007138440  add  x17, x17, #0xb20
0xfffffff007138444  ldr  x17, [x17]              ; ctrr_begin (locked)
0xfffffff007138448  cbz  x17, .
0xfffffff00713844c  adrp x19, 0x70e3000
0xfffffff007138450  add  x19, x19, #0xb28
0xfffffff007138454  ldr  x19, [x19]              ; ctrr_end   (locked)
0xfffffff007138458  cbz  x19, .
0xfffffff00713845c  msr  s3_4_c15_c2_3, x17      ; KTRR lower
0xfffffff007138460  msr  s3_4_c15_c2_4, x19      ; KTRR upper
0xfffffff007138464  mov  x17, #1
0xfffffff007138468  msr  s3_4_c15_c2_2, x17      ; KTRR lock = 1
```

That is the entire pre-lock window. **No load or branch before
`0x713845c` consumes a writable value except the one `ldr` at `0x7138434`;
its only consumer is `cbz`, and zero spins forever.** The two `bl` targets are
leaf `check_instruction` thunks that read the two `__pinst` words and spin on
mismatch; they use no stack and no writable memory.

### 2.2 What is consumed after the lock, before the MMU is on

```
0xfffffff00713846c  adrp x19, 0x70d8000          ; ResetHandlerData (locked)
0xfffffff007138470  add  x19, x19, #0x60
0xfffffff007138474  mrs  x15, mpidr_el1
0xfffffff007138478  and  x0, x15, #0xff
0xfffffff00713847c  ldr  x1, [x19, #8]           ; CpuDataEntries (locked ptr)
0xfffffff007138484  ldr  x21, [x1]               ; cpu_data physical ptr (locked table -> writable struct)
0xfffffff00713848c  ldr  w2, [x21, #0x1d0]       ; PHYS_ID (writable)
0xfffffff007138490  cmp  x0, x2
0xfffffff007138494  b.eq 0xfffffff0071384a8
...
0xfffffff0071384b0  ldr  x0, [x21, #0xc0]        ; reset handler (writable)
0xfffffff0071384b4  cbz  x0, 0xfffffff0071384e4  ; spin
0xfffffff0071384b8  adrp x2, 0x713c000
0xfffffff0071384bc  add  x2, x2, #0             ; PA of resume_idle_cpu
0xfffffff0071384c0  cmp  x0, x2
0xfffffff0071384c4  b.eq 0xfffffff0071384d8
0xfffffff0071384c8  adrp x2, 0x713c000
0xfffffff0071384cc  add  x2, x2, #0xc           ; PA of start_cpu
0xfffffff0071384d0  cmp  x0, x2
0xfffffff0071384d4  b.ne 0xfffffff0071384e4     ; spin (post-lock, useless)
0xfffffff0071384d8  ldr  x13, [x21, #0x30]       ; active thread (writable)
0xfffffff0071384dc  msr  tpidr_el1, x13
0xfffffff0071384e0  blr  x0
```

The two accepted values are the **physical** addresses of
`resume_idle_cpu` (`0x713c000`) and `start_cpu` (`0x713c00c`), computed with
`adrp` from a PC that is itself physical because the vector runs with the MMU
off. There is no writable branch-target field anywhere in this window.

### 2.3 The common start path and the MMU-on transition

Both handlers set a fixed `x30` and jump to `0x713c018`:

```
0xfffffff00713c018  adrp x0, 0x7139000
0xfffffff00713c01c  add  x0, x0, #0             ; PA of LowExceptionVectorBase
0xfffffff00713c020  mov  x1, x30
0xfffffff00713c024  bl   0xfffffff00713c4c4    ; VBAR := physical vector page
0xfffffff00713c028  mov  x30, x1
0xfffffff00713c02c  ldr  x22, [x20, #8]         ; boot args: virt base (locked)
0xfffffff00713c030  ldr  x23, [x20, #0x10]      ; boot args: phys base (locked)
0xfffffff00713c034  ldr  x24, [x20, #0x18]      ; boot args: mem size (locked)
0xfffffff00713c038  adrp x25, 0x70e4000         ; static page-table page (locked)
0xfffffff00713c03c  ldr  x26, [x20, #0x2d0]
0xfffffff00713c040  ldr  x0, [x21]              ; tpidrro_el0 (writable)
0xfffffff00713c044  msr  tpidrro_el0, x0
0xfffffff00713c048  ldr  x0, [x21, #0x28]       ; SP_EL1 (writable)
0xfffffff00713c04c  mov  x1, x30
0xfffffff00713c050  bl   0xfffffff00713c53c    ; SPSel #1
0xfffffff00713c054  mov  x30, x1
0xfffffff00713c058  mov  sp, x0
0xfffffff00713c05c  ldr  x0, [x21, #0x18]       ; SP_EL0 (writable)
0xfffffff00713c060  msr  spsel, #0
0xfffffff00713c064  mov  sp, x0
0xfffffff00713c068  add  x30, x30, x22
0xfffffff00713c06c  sub  x30, x30, x23         ; VA of the C entry
0xfffffff00713c070  b    0xfffffff00713c2bc
```

`0x713c2bc` then installs the translation regime from **constants and locked
globals only**:

```
0xfffffff00713c2c4  ldr  x1, [0x70e3b30]        ; TCR constant 0x226519a519
0xfffffff00713c2d0  bl   0xfffffff00713c4ec    ; __pinst+0x10 (TCR)
0xfffffff00713c2d8  and  x0, x25, #0xffffffffffff
0xfffffff00713c2e0  bl   0xfffffff00713caac    ; TTBR0 := x25 | (1<<32)
0xfffffff00713c2e8  add  x0, x25, #0x4000
0xfffffff00713c2f4  bl   0xfffffff00713c49c    ; __pinst+0x00 (TTBR1)
...
0xfffffff00713c340  msr  mair_el1, x0           ; MAIR constant 0x0c08044f00bb44ff
0xfffffff00713c3a4  bl   0xfffffff00713c4c4    ; VBAR := 0xffffffc000000000
0xfffffff00713c3c4  bl   0xfffffff00713c514    ; __pinst+0x18 (SCTLR)
...
0xfffffff00713c3f0  msr  cpacr_el1, x0          ; 0x300000
0xfffffff00713c3f4  msr  tpidr_el1, xzr
```

with `x0 = 0x0000_0000_3454_593d` (the SCTLR value) built as immediates at
`0x713c3ac..0x713c3b8`. `x25` is the page address `0x70e4000` in
`__DATA_CONST` (locked), so TTBR0 and TTBR1 are fixed static tables, not
per-CPU or writable data.

`0x713caac` is the only direct `msr ttbr0_el1` helper in protected text:

```
0xfffffff00713caac  orr  x0, x0, #0x100000000
0xfffffff00713cab0  dsb  sy
0xfffffff00713cab4  msr  ttbr0_el1, x0
0xfffffff00713cab8  isb
0xfffffff00713cabc  ret
```

and `0x713cab4` is the bare `msr ttbr0_el1, x0; isb; ret` entry. These are
reachable as gadgets post-lock (they are in `__TEXT_EXEC`, in-range) and are
the clean way to install an arbitrary `TTBR0`; the ledger's gateway already
does exactly this. They do **not** change KTRR.

### 2.4 The idle-resume saved context (the only post-lock PC load)

`resume_idle_cpu` (`0x713c000`) sets LR to `arm_init_idle_cpu`
(`0xfffffff00727584c`); `start_cpu` (`0x713c00c`) sets LR to `arm_init_cpu`
(`0xfffffff007275638`). On the idle-resume path the C code reaches
`Idle_load_context` (`0xfffffff00713c920`):

```
0xfffffff00713c920  mrs  x0, tpidr_el1
0xfffffff00713c924  ldr  x1, [x0, #0x4d8]       ; thread -> saved ctx
0xfffffff00713c944  ldr  x30, [x0, #0x68]       ; saved PC
...
0xfffffff00713c9b4  ret                         ; and SP from [ctx+0x70]
```

This is the one place where a data-only write (to a quiesced CPU1 thread's
saved context) becomes a post-lock PC and SP. It is a genuine protected-text
ROP entry and is documented in
`a10-cpu1-saved-context-rop-20261211.md`. It is **not** a KTRR bypass: the
target PC must itself be an in-range fetch, and every gadget it can use is
subject to the same fetch rule.

### 2.5 The exact KTRR fetch rule in this build

The public source states it and the 14.1 binary implements the corresponding
trap:

```
/* third_party/xnu-8796.141.3/osfmk/arm64/locore.s, check_ktrr_sctlr_trap */
 * We may abort on an instruction fetch on reset when enabling the MMU by
 * writing SCTLR_EL1 because the page containing the privileged instruction
 * is not executable at EL1 (due to KTRR).
```

The 14.1 binary's handler is `check_ktrr_sctlr_trap` at
`0xfffffff007131424`; it accepts exactly `ESR & ~0x3f == 0x86000000` and
`ELR == physical(0xfffffff00777001c)` (`__pinst+0x1c`, the `ret` after the
SCTLR write), then `msr elr_el1, x30; eret` back to the caller
(`0x7131444..0x7131468`). This is the measured `ESR 0x8600000f` geometry of
the three gateway flights [M], and it is the hardware statement the whole
lane rests on:

- **EL1 + MMU on + fetch PA outside `[ctrr_begin, ctrr_end]` → instruction
  abort, regardless of the leaf's PXN/UXN/AP.**
- **EL1 + MMU off → no check** (the reset path executes `__pinst`, which is
  outside the CPU range, after the lock is already written).
- **EL0 → no check** (user code executes from DRAM normally).

### 2.6 The KTRR registers and their two writers

`__pinst` at `0xfffffff007770000` is eight `msr ..., x0; ret` pairs:

| Offset | Instruction | Used by XNU? |
|---|---|---|
| `+0x00` | `msr ttbr1_el1, x0` | reset path only (thunk `0x713c49c`) |
| `+0x08` | `msr vbar_el1, x0` | reset path only (thunk `0x713c4c4`) |
| `+0x10` | `msr tcr_el1, x0` | reset path only (thunk `0x713c4ec`) |
| `+0x18` | `msr sctlr_el1, x0` | reset path only (thunk `0x713c514`) |
| `+0x20` | `msr spsel, #1` | reset path only (thunk `0x713c53c`) |
| `+0x28` | `msr s3_4_c15_c2_0, x0` | reset path only (thunk `0x713c564`) |
| `+0x30` | `msr s3_4_c15_c2_1, x0` | reset path only (thunk `0x713c58c`) |
| `+0x38` | `msr s3_4_c15_c2_6, x0` | **no caller in 14.1** (thunk `0x713c5b4` has only a data reference) |

The permission registers are the A10 "APRR/old permission" pair written by the
vector before the lock; the lock/lower/upper registers are
`s3_4_c15_c2_2/3/4`. The second writer of the KTRR triple is the boot-time
`rorgn_lockdown` at `0xfffffff007271ee0/e4/ec` (the single caller is
`machine_lockdown` at `0xfffffff007198a28`).

---

## 3. Protected-text register census — why there is no in-range MMU-off gadget

This is the correction that kills the most attractive "protected-code
bootloader" idea. A full scan of every 4-byte word of `__TEXT`,
`__DATA_CONST`, `__TEXT_EXEC`, `__LAST`, `__KLD`, `__PRELINK_TEXT`,
`__PLK_TEXT_EXEC` and the other mapped segments (script in §10) finds:

| Register | Sites | Segment | In CPU range? |
|---|---|---|---|
| `msr sctlr_el1, xN` | **`0xfffffff007770018` only** | `__LAST.__pinst` | **no** |
| `msr ttbr1_el1, xN` | `0xfffffff007770000` only | `__LAST.__pinst` | **no** |
| `msr vbar_el1, xN` | `0xfffffff007770008` only | `__LAST.__pinst` | **no** |
| `msr tcr_el1, xN` | `0x7770010`, plus exception entry/exit at `0x713041c`, `0x713049c`, `0x713051c`, `0x713059c`, `0x71319e4` | mixed | `__pinst` no; others yes but values are constants |
| `msr ttbr0_el1, xN` | `0x713cab4`, `0x713caac` (helper), `0x7130408/488/508/588/19f0` | `__TEXT_EXEC` | **yes** |
| `msr cpacr_el1, xN` | `0x713c3f0` | `__TEXT_EXEC` | yes (reset path) |
| `msr mair_el1, xN` | `0x713c340` | `__TEXT_EXEC` | yes (reset path) |
| `msr s3_4_c15_c2_2/3/4` | `0x713845c/60/68` (reset) and `0x7271ee0/e4/ec` (boot) | `__TEXT_EXEC` | **yes** |
| `mrs sctlr_el1` | none | — | — |

Two corrections to older text follow.

1. `0xfffffff00713cab4` is **`msr ttbr0_el1, x0`**, not `ttbr1`. The reset
   path calls the `0x713caac` helper with `x25 & 0xffffffffffff` and ORs in
   bit 32; `x25` is the fixed static-table page `0x70e4000` in
   `__DATA_CONST`. Not steerable.
2. `0xfffffff00713cac0` is **`msr actlr_el1, x0; isb; ret`**, not an SCTLR
   write. It has no code xref (a dead helper next to the live TTBR0 helper).
   ACTLR controls implementation-defined core tuning; it is not the MMU.

**Consequence.** There is no protected-text instruction that can turn the MMU
off post-lock. The only `msr sctlr_el1` is in `__pinst`, and the thunk that
would branch to it (`0x713c514`) computes the target with `adrp` from its own
PC. With the MMU on that target is `0xfffffff007770018`, whose physical page
is outside the CPU range, so the branch itself faults before the `msr` (the
exact trap in §2.5). With the MMU off the branch works, but the only caller
with the MMU off is the reset path, whose `x0` is the constant
`0x3454593d`.

The `s3_4_c15_c2_6` entry is the one unattributed instruction in `__pinst`.
It has no caller in this build; XNU never writes it. It is recorded here as an
unknown, not a candidate: writing an unidentified IMPLEMENTATION DEFINED
register from a ROP chain has no defined effect and is not testable
non-destructively.

One further consequence, already established by lane 7: even a successful
write into the AMCC range is not enough to reach an SCTLR gadget. Every
`__pinst` instruction is reached only through a `check_instruction` thunk that
re-reads the instruction pair and spins on mismatch; the expected constant
lives in `__TEXT_EXEC`. So the 10.1.1-style "patch `__pinst` and ROP to it"
needs **two** protected segments patched in the same power-on window, and the
`__pinst` page is also outside the CPU range. That is why §7.2 B (patch the
*reset vector*, which has no guard) is the interesting AMCC variant.

---

## 4. The writable / executable segment map

14.1's load commands (`otool -l`) give the protections that matter:

| Segment | VA | Permission | Inside CPU range? | Inside AMCC? |
|---|---|---|---|---|
| `__TEXT` | `0x7004000..0x7097fff` | `r-x` (5) | yes | yes |
| `__DATA_CONST` | `0x709c000..0x7127fff` | `r--` (1) | yes | yes |
| `__TEXT_EXEC` | `0x7128000..0x776bfff` | `r-x` (5) | yes | yes |
| `__LASTDATA_CONST` | `0x776c000..0x776ffff` | `r--` (1) | **no** | yes |
| `__LAST` (`__pinst`) | `0x7770000..0x7773fff` | `r-x` (5) | **no** | **yes** (mode 54) |
| `__KLD` | `0x7774000..0x7777fff` | **`rw-` (3)** | **no** | boundary (§5) |
| `__DATA` | `0x7778000..` | `rw-` (3) | no | no |

`__KLD` is new relative to the 15.8.8 layout: it moved above `__LAST` and is
writable, and it **contains real code** (a function at `0xfffffff007774000`
that calls `0xfffffff00766ddf4`, `0xfffffff00774a42c`,
`0xfffffff00768de6c`, and a table of function pointers). Its only xref is a
data pointer at `0xfffffff0078bdf26`, so it is a boot/linker table, not a
runtime dispatch target. It is **outside** the CPU range (which ends at
`0x776bfff`), so even if it were mapped executable, EL1 fetches there with the
MMU on would fault. It is a dead end for execution, and it is a useful
confirmation that Apple deliberately keeps executable-looking code out of the
writable segments.

No segment is both writable and inside the CPU range. The only way to get such
a page is the range-boundary question in §5.

---

## 5. The one unmeasured structural candidate: AMCC vs CPU range at the bottom

The CPU range is computed at boot from segment data, not from the AMCC:

```
ctrr_begin = kvtophys(segLOWESTRO)                 ; 0xfffffff0070e3b20
ctrr_end   = kvtophys(__LAST) - sizeof(__LASTDATA_CONST) - 1
                                                    ; 0xfffffff0070e3b28
```

(14.1: `arm_vm_init`/lockdown preflight `0xfffffff007271470`, stores at
`0x727166c` and `0x72716b8`; `kvtophys` is the `AT S1E1R`/`PAR_EL1` helper
`0xfffffff00713cae4`.) The AMCC range is the iBoot-programmed pair read by
`rorgn_stash_range` and stored at `0xfffffff007814a00`/`08`. On the test60
boot [M]:

```
gPhysBase = 0x800000000
AMCC raw  = base 0x72e, end 0xf7a  ->  [0x801cb8000, 0x803de8000]  (16 KiB pages)
vector PA = 0x8037b0000, index 0xdec, covered
```

`segLOWESTRO` is written **once** in this build, with `__PRELINK_TEXT`'s VA
`0xfffffff00564c000` (`0x727735c`; the 15.8.8 "second lowering" at
`0x72e1934` has no 14.1 equivalent that writes `0x70e3f78`). With the test60
geometry, `phys(__PRELINK_TEXT) = 0x801cc4000`, i.e. `ctrr_begin` is
**0xc000 above** the AMCC begin. The 3-page margin is the static trust cache /
EXTRADATA that iBoot includes in the AMCC read-only region but that is data,
not code. **So the expected answer is "AMCC ⊇ CPU range, no hole."**

The decisive read is four 8-byte words (zero risk, libkrw):

```
u64 ctrr_begin = *(u64 *)(0xfffffff0070e3b20 + slide);
u64 ctrr_end   = *(u64 *)(0xfffffff0070e3b28 + slide);
u64 rorgn_beg  = *(u64 *)(0xfffffff007814a00 + slide);
u64 rorgn_end  = *(u64 *)(0xfffffff007814a08 + slide);
```

If `ctrr_begin < rorgn_begin`, the interval `[ctrr_begin, rorgn_begin)` is
**writable and executable at EL1 with the MMU on**: outside the memory
controller's write filter, inside the CPU's executable range. That would be
the first post-lock arbitrary EL1 code execution on this device, and it needs
no reset, no debug, no GFX requester and no AMCC-range write:

1. map the hole's physical page writable into the process (the route-A leaf
   trick already documented) and store a 20-byte stub
   `movz x0, #0x0800; movk x0, #0x30d5, lsl #16; msr sctlr_el1, x0; isb; br x30`
   at page offset 0, with `x30 = m1n1_pa` staged by the ROP;
2. the proven saved-context ROP installs a `TTBR0` mapping with
   **VA = PA** of that page (identity, EL1 RX) and branches to `PA + 0`;
3. the stub's first fetch is an in-range PA → allowed; the `msr sctlr_el1`
   with `M=0` (and C/I clear, RES1 bits kept: `0x30d50800`) disables
   translation; the following `isb`/`br` are fetched at the same PA (MMU off)
   and land in m1n1 at `x30`.

What this buys: **m1n1 at EL1, MMU off, KTRR locked but unenforced** — the A9
`warm` end state. What it does **not** buy: Linux. m1n1's `mmu_init` would set
`SCTLR_EL1.M=1`, and the next fetch of m1n1's canvas (DRAM, outside
`[ctrr_begin, ctrr_end]`) would fault exactly as the three gateway flights
did. The hole is at most the trust-cache margin (~0x0..0xc000, a few pages),
far too small for the 1.2 MiB m1n1 body, let alone Linux.

Probability that the hole exists: **5–10 %** (the static relation says no; the
only reason to look is that the 14.1 layout moved `__KLD` and that the two
range computations are independent code paths). This is the cheapest read in
the lane and should be done first.

---

## 6. The m1n1 side: why a protected entry stub cannot relocate

Local m1n1 (`build/third_party/orchard-m1n1`, `src/start.S`; the deployed
HoolockLinux `idevice` branch was re-fetched from
`raw.githubusercontent.com/HoolockLinux/m1n1/idevice/src/start.S` on
2026-12-13 and has the same `_start` contract):

- `_start` is position independent: `adrp x1, _stack_bot; mov sp, x1`,
  `adrp x0, _base` + `apply_rela`, then `_start_c(x0 = boot args, x1 = base)`.
  It runs at **any** physical address with the MMU and caches off.
- `mmu_init()` (`src/memory.c`) returns early if `SCTLR_EL1.M` is already set,
  then builds tables and executes `write_sctlr(sctlr)` with `M|C|I`.
- The warm build's `mmu_init_warm()` **panics if translation is already on**
  and, if it is off, installs the warm mappings and then
  `msr sctlr_el1, sctlr_m` with `M=1` (`warm_mmu_stage_m`).

So m1n1 can *begin* on this A10 only in the MMU-off state, and the moment it
turns the MMU on it must already be inside `[ctrr_begin, ctrr_end]`, or the
first fetch after `msr sctlr_el1` faults. There is no "protected XNU entry
stub" that helps: the stub itself runs with the MMU on post-lock, and the
first fetch of m1n1's `_start` (in DRAM) is outside the range. A protected
stub could only help if it could turn the MMU off — which is exactly the
missing in-range SCTLR instruction of §3.

This also disposes of the "existing copied executable blobs" family for this
purpose: the only out-of-range executable bytes are `__pinst` (guarded,
AMCC-locked, MMU-off only), and the only writable code-bearing segment
(`__KLD`) is outside the CPU range. No copied blob is both writable and
in-range.

### 6.1 Firmware loaders, decompression and copy engines

The prompt names these explicitly; the exact verdict is that they move bytes
but cannot change the fetch rule.

- **AOP / PMP firmware**: the only firmware loader that touches the AP's reset
  state. Its event-7 (`AOP_DDR_AWAKE_POST`) sequence writes both `IORVBAR`s
  with the lock bit already set from AOP SRAM `0x210edeff0` / `0x210edf018`;
  the retained PMP dispatch that can run our code was measured *after* the
  lock (`0x033e8001`, lock = 1) [M]. Editing event 7 after `AOP_SRAM_LOCK_SET`
  is refused (`0x13`) [M]. The AOP is therefore an IORVBAR *writer* but not a
  post-boot-controllable one.
- **SEP / SmartIO / GFX (Fender) / ISP / display**: each runs its own core
  from its own SRAM and executes its own 32-bit or 64-bit firmware; none can
  be made to execute the ARM64 m1n1 image at EL1. Their AP-visible surfaces
  have already been measured: Fender can write ordinary DRAM (mode 53) but
  the AMCC rejects the protected range (mode 54) and the L2 map rejects its
  CPU-debug aperture (mode 55); SmartIO is unpowered in the S2R window and has
  no pre-KTRR trigger. A firmware loader is a *data copy into a coprocessor*,
  not a way to make the AP fetch DRAM.
- **Decompression / copy engines**: XNU's LZ4/memcpy/bzero routines are
  in-range protected text and can move m1n1 into DRAM (the loader already does
  this), but a copy never changes the physical fetch rule. They are useful
  as gadgets, not as a transition.

The only firmware-side idea that would complete the chain is the AOP writing
an **unlocked** IORVBAR at the legitimate wake moment; that is the boot-chain
route (`swarm2-historical-methods` §8, pongoOS `recfg_soc` callback), not a
data-only one from a running iOS.

---

## 7. The state-transition chain and the missing edge

```
S0  iOS + libkrw + saved-context ROP                         PROVEN
S1  m1n1 staged in retained DRAM, cleaned to PoC             PROVEN components
S2  ROP: TTBR0 root + TLBI + branch to chosen PC             PROVEN
S3  chosen PC must be an in-range EL1 fetch that can turn
    the MMU off, or the reset vector must be entered pre-lock  MISSING
S4  m1n1 _start, EL1, MMU off                                reachable only via S3
S5  m1n1 sets SCTLR.M=1                                      would fault on a locked core
S6  Linux                                                    requires a KTRR-clear core
```

### 7.1 The concrete chain if S3 exists via the boundary hole

```
libkrw: read ctrr_begin/end, rorgn_begin/end                       (S3 gate)
user:   map hole page writable, store 20-byte MMU-off stub         (data-only)
ROP:    install TTBR0 identity leaf (VA = PA of hole, EL1 RX)
        tlbi vmalle1is; dsb; isb
        x0 = 0x30d50800, x30 = m1n1_pa
        br  PA(hole)+0
stub:   msr sctlr_el1, x0; isb; br x30                            (MMU off)
m1n1:   _start at m1n1_pa, EL1, MMU off
```

This is a real, complete data-only chain to m1n1-MMU-off. It uses no KTRR or
AMCC bypass and no reset. It is conditional on a 5–10 % structural read.

### 7.2 The concrete chain if the locks are not one-way (the only complete ones)

**A. IORVBAR direct store (one 8-byte store).**

```
libkrw: stage m1n1, clean PoC
map PMGR page 0x202150000 (CPU1) or 0x202050000 (CPU0) read/write
store (m1n1_pa & ~0xfff) | 0      ; bit 0 clear = unlocked
read back; if it changed:
    processor_exit(cpu1) / processor_start(cpu1)   (or PMGR start)
    cpu1 enters m1n1 at m1n1_pa, EL1, MMU off, KTRR clear
```

This is the minimal complete primitive: **one store**. It is not the closed
AOP/PMP "late IORVBAR" route (that one is a retained-callback write from the
AOP, measured already-locked at P0); it is a direct AP store from a user
mapping, and the only thing that decides it is whether the lock bit is
enforced against CPU writes. iBoot's own read-back check and pongoOS's need to
patch the iBoot/AOP writes both say it is; a same-value write followed by the
m1n1 value is the decisive, recoverable test.

**B. AMCC `rRorgnLock` store (one 4-byte store).**

```
map 0x200000000 + 0x7ec; store 0; read back
if it reads 0:
    write `b m1n1_pa` (one 4-byte word) into the reset vector page at
    physical phys(0x7138400) (or write ctrr_begin/end to cover m1n1)
    reset a core (processor_exit/start, or an idle power-gate)
```

This is also **one store**, and it avoids the `__pinst` `check_instruction`
guard entirely because the reset vector reads `ctrr_begin/end` from ordinary
(would-be writable) memory. Mode 54 closed the *range* write; it did not test
the lock register itself. Probability it is writable: very low (the lock is
described as one-way), but it is the single most valuable 4-byte test in the
lane.

**C. KTRR triple via an in-range writer (one ROP jump).**

Two sites in `__TEXT_EXEC` write the triple. The cleanest is the reset
writer itself, `0xfffffff00713845c`:

```
0x713845c  msr s3_4_c15_c2_3, x17     ; new lower (caller's x17)
0x7138460  msr s3_4_c15_c2_4, x19     ; new upper (caller's x19)
0x7138464  mov x17, #1
0x7138468  msr s3_4_c15_c2_2, x17     ; lock = 1
0x713846c  ...                         ; vector continues: CPU-data lookup,
                                       ; handler validation, blr handler
```

If `x17/x19` are set to a wide range covering all of DRAM, then the vector's
own continuation is the proof: it branches to `__pinst` through the VBAR
thunk. If the lock did not freeze the range, `__pinst` is now in range and
executes with the MMU on; if it did, that branch faults (panic). The other
site, `0xfffffff007271ee0`, is a cleaner *returning* gadget (see the epilogue
condition below) but does not self-verify:

```
0x7271ee0  msr s3_4_c15_c2_3, x9      ; new lower
0x7271ee4  msr s3_4_c15_c2_4, x10     ; new upper
0x7271eec  msr s3_4_c15_c2_2, x9'     ; lock = 1
0x7271ef4  tlbi vmalle1is; dsb; isb
0x7271f58  ldp ...; ret               ; epilogue if [x8+0xa38] == 0
```

If the lock did not freeze the range, widening `[x9, x10]` to include the
m1n1 canvas and then running the already-proven gateway would complete the
chain. Siguza: "The lock register ... locks all three down" [P]; the exact
build never re-writes them after boot. Probability: 1–2 %.

### 7.3 Why every other protected-code route fails

| Route | Verdict | Exact reason |
|---|---|---|
| ROP → `__pinst` SCTLR thunk (`0x713c514`) | closed | branch to `0x7770018` faults with the MMU on; trap handler only tolerates the reset path's post-SCTLR `ret` |
| ROP → `0x713cac0` "SCTLR" | closed | it is `msr actlr_el1` |
| ROP → `0x713845c` (vector KTRR lock) | conditional | a direct jump uses the caller's `x17/x19` as the new range, then the vector's own `__pinst` VBAR branch either executes (lock mutable) or faults (lock one-way) |
| ROP → `0x7271ee0` (boot KTRR lock) | conditional | §7.2 C |
| Reset vector pre-lock branch | closed | only `lockdown_done` (spin) |
| Post-lock handler field | closed | two physical constants |
| Stacks / `tpidr` | data only | consumed after the lock; C entries overwrite the saved-LR slot |
| `Idle_load_context` | protected-text ROP only | post-lock PC/SP load, target still in-range |
| `eret` / EL0 | no | EL0 can execute DRAM but cannot touch KTRR/SCTLR; no EL2; no EL3 on A10 |
| `__KLD` writable code | no | outside CPU range |
| AOP/event-7 / PMP | closed by measurement | already locked at the earliest retained dispatch [M] |
| EDITR / DLR | closed | instruction transfer refuses (lane 3) |
| GFX/Fender AMCC range | closed | mode 54 [M] |
| Post-lock DRAM private page | closed | three gateway flights [M] |

The "exception return" idea is worth one sentence because the prompt names it:
`eret` can change EL/PSTATE (EL0/EL1, AArch32/AArch64) but it does not touch
`SCTLR_EL1` or the KTRR registers, and any EL1 target is still subject to the
same physical fetch rule. `eret` to EL0 gives user-mode execution of DRAM,
which userland already has; the only interesting sub-case is AArch32 EL1,
which requires `ID_AA64PFR0_EL1.EL1` to advertise AArch32 and the hardware to
skip CTRR for AArch32 fetches. Both are low-probability and cheap to read
(`mrs x0, id_aa64pfr0_el1` through an in-range `mrs` gadget) but do not change
the ranking.

---

## 8. Ranked discriminators, probabilities, and flight order

Probabilities are this lane's estimates for "this yields the stated end
state". They are not independent: D1–D4 all fail together if Apple's locks are
as documented.

| # | Discriminator | Risk | Yields | P |
|---|---|---|---|---|
| **D1** | read `ctrr_begin/end` + `rorgn_begin/end` (4 u64) | none | if `ctrr_begin < rorgn_begin`: a writable-in-CTRR page → MMU-off m1n1 | hole 5–10 % |
| **D2** | IORVBAR same-value write + readback, then `m1n1_pa \| 0` (one u64) | low (a wrong write moves the next reset vector; DFU recovers) | KTRR-clear core → complete Linux | 2–3 % |
| **D3** | AMCC `rRorgnLock` store 0 + readback (one u32) | low | reset vector/`ctrr` writable → complete Linux | 2–3 % |
| **D4** | ROP → `0x7271ee0` with widened range, then the proven gateway page | panic on failure | complete Linux | 1–2 % |
| **D5** | second-pair reset-address read at `0x202250000` / `0x202350000` | medium (a hole read panics) | if writable and used: start a P-core at m1n1 with KTRR clear → complete Linux | 5–10 % |
| **D6** | `ID_AA64PFR0_EL1` + AArch32-EL1 `eret` | medium | only if AArch32 EL1 exists and CTRR skips it | < 2 % |

### 8.1 The first read, concretely (D1)

```
slide = this boot's kernel slide (libkrw getKernelBase)
a = kread64(0xfffffff0070e3b20 + slide)   ; ctrr_begin
b = kread64(0xfffffff0070e3b28 + slide)   ; ctrr_end
c = kread64(0xfffffff007814a00 + slide)   ; rorgn_begin
d = kread64(0xfffffff007814a08 + slide)   ; rorgn_end
```

Expected on a normal boot (test60 geometry): `a = phys(__PRELINK_TEXT) =
0x801cc4000`, `c = 0x801cb8000`, so `a > c` and there is no hole. If `a < c`,
the interval `[a, c)` is the hole; its size is `c - a` (at most the 0xc000
trust-cache margin on the measured boot) and the next step is the §5 stub.
This read is a plain data read; it cannot panic and does not depend on any
device register.

### 8.2 The first write, concretely (D2)

```
libkrw: stage m1n1, clean to PoC
map the PMGR page of 0x202150000 (CPU1) read/write
old = read64(0x202150000)
write64(0x202150000, old)                 ; same-value write
assert(read64(0x202150000) == old)        ; the register is readable
write64(0x202150000, m1n1_pa & ~0xfff)    ; bit 0 clear
now = read64(0x202150000)
if (now == (m1n1_pa & ~0xfff)): the lock is not enforced -> complete chain
else: the lock is enforced (expected)
```

A same-value write first distinguishes "the write is ignored" from "the
address is a hole" without moving the reset vector. Only if the same-value
write and the readback are clean should the `m1n1_pa` value be tried. On a
successful write, the next `processor_start(cpu1)` enters m1n1 at EL1 with
the KTRR registers clear; nothing else is needed.

Flight order: **D1** (zero risk) → **D5** (read-only, but may panic; do it on a
fresh boot with USB attached) → **D2** (one write; stage m1n1 first) → **D3**
→ **D4** (needs the ROP flight). D2 and D3 must never be run with a staged
image that the owner cannot afford to lose, because a successful write changes
where the next reset goes. D4 is the only one that needs a panic-backed
execution test.

**Combined estimate for a complete Linux entry: ≈5–8 %.** The dominant
contributors are D2/D3/D5 (one accepted store on a one-way lock); D1 only
reaches m1n1-MMU-off. The overall uncertainty is not any single gate; it is
the prior that Apple's 2016-era locks are all one-way, which every public
source and every measurement so far supports.

What would change the verdict: a *single* positive result on D1–D3 (a hole, an
accepted IORVBAR write, or an accepted AMCC-lock write) would move the route
to "complete, pending a device flight"; a positive D4 or D5 would do the same
with more work. If all of D1–D6 are negative, no data-only or protected-code
route remains, and the only complete path is a boot-chain IORVBAR unlock —
the mechanism `swarm2-historical-methods` already ranks at 55–70 % (AOP
reconfiguration) and 45–60 % (reset-vector trampoline).

---

## 9. Reconciliation with the ledger and the other lanes

What this lane **adds**:

1. The exact 18A8395 register census of §3: there is no in-range
   `msr sctlr_el1`/`ttbr1_el1`/`vbar_el1`; the "protected-text bootloader"
   family is therefore not a way to turn the MMU off. This is a proof, not a
   re-assertion.
2. The correction that `0x713cab4`/`0x713cac0` are `TTBR0`/`ACTLR`, not
   `TTBR1`/`SCTLR`.
3. The **bottom-boundary** AMCC/CTRR comparison (§5). This is distinct from
   the ledger's test60, which measured only that the reset-vector page is
   inside AMCC. It is the only unmeasured way to get a writable page *inside*
   the CPU range, and it needs no reset.
4. The exact in-range KTRR writer gadget at `0x7271ee0` (§7.2 C) and its
   clean-epilogue condition. This is a new protected-code capability test, not
   the closed "AMCC range write".
5. The m1n1 entry-contract proof (§6): every "protected entry stub" idea
   reduces to the missing in-range SCTLR write, because m1n1's own `mmu_init`
   is the first thing that needs the KTRR-clear state.

What this lane **does not** reopen: EDITR/DLR (lane 3), GFX/Fender AMCC range
(mode 54), the AOP/PMP late-IORVBAR window (measured already-locked), the
private-DRAM gateway (three flights), and the boot-chain patches
(`swarm2-historical-methods` §8, 55–70 % and 45–60 %). It agrees with lane 7's
conclusion that "a PC/instruction change, not a data change" is what the
vector withholds, and adds the exact reason no protected-text PC change helps
either.

The one-line hand-off to the orchestrator:

> The chain is irreducible at **one pre-lock PC value**. The cheapest things
> that could still provide it are: a direct `IORVBAR` store that survives the
> lock (D2), an AMCC lock store that survives (D3), or an AMCC/CTRR
> bottom-boundary hole (D1) that provides a writable in-range page for an
> MMU-off stub. D1 is free and should be read first. If D1–D3 are all
> negative, no data-only or protected-code-only route remains; the only
> complete path is a boot-chain IORVBAR unlock.

---

## 10. Appendix — method and exact data

### 10.1 Scan

The register census in §3 was produced by a byte scanner over the exact
kernelcache, using the segment table from `otool -l`:

```
__TEXT          0xfffffff007004000  file 0        0x98000
__DATA_CONST    0xfffffff00709c000  file 0x98000  0x8c000
__TEXT_EXEC     0xfffffff007128000  file 0x124000 0x644000
__LASTDATA_CONST 0xfffffff00776c000 file 0x768000 0x4000
__LAST          0xfffffff007770000  file 0x76c000 0x4000
__KLD           0xfffffff007774000  file 0x770000 0x4000
__DATA          0xfffffff007778000  file 0x774000 0xac000
__PRELINK_TEXT  0xfffffff00564c000  file 0x890000 0x650000
__PLK_TEXT_EXEC 0xfffffff005c9c000  file 0xee0000 0x10cc000
...
```

Pattern: `w & 0xFFFFFFE0 == base` per register (Rt in bits 4:0), where the
base is the Rt=0 encoding from `clang` (`msr sctlr_el1, x0` = `0xd5181000`,
`msr ttbr0_el1, x0` = `0xd5182000`, `msr ttbr1_el1, x0` = `0xd5182020`,
`msr tcr_el1, x0` = `0xd5182040`, `msr vbar_el1, x0` = `0xd518c000`,
`msr s3_4_c15_c2_2/3/4/6` = `0xd51cf240/260/280/2c0`). The scan finds the
`__pinst` family, the reset path's permission writes, the boot-time KTRR
writer, the exception-entry TCR writes, and nothing else.

### 10.2 Addresses used in this document (unslid)

```
LowResetVectorBase            0xfffffff007138000
reset_vector                  0xfffffff007138400
spin (lockdown_done == 0)     0xfffffff007138438
KTRR lower/upper/lock writes  0xfffffff00713845c / 460 / 468
reset handler field           cpu_data+0xc0
accepted handlers             0xfffffff00713c000 (idle) / 0xfffffff00713c00c (cold)
common start                  0xfffffff00713c018
SCTLR constant                0x000000003454593d
static table page             0xfffffff0070e4000 (locked)
lockdown_done                 0xfffffff0077d0e98
ResetHandlerData              0xfffffff0070e3b80
CpuDataEntries                0xfffffff0077d0e18
ctrr_begin / ctrr_end         0xfffffff0070e3b20 / 0xfffffff0070e3b28
rorgn_begin / rorgn_end       0xfffffff007814a00 / 0xfffffff007814a08
TCR constant                  0x00000000226519a5  (stored 0xfffffff0070e3b30)
__pinst                       0xfffffff007770000
SCTLR thunk                   0xfffffff00713c514 -> 0xfffffff007770018
TTBR0 helper                  0xfffffff00713caac / 0xfffffff00713cab4
ACTLR helper (dead)           0xfffffff00713cac0
KTRR boot writer              0xfffffff007271ee0
kvtophys helper               0xfffffff00713cae4
ml_static_protect             0xfffffff00727f388
arm_init_idle_cpu             0xfffffff00727584c
arm_init_cpu                  0xfffffff007275638
Idle_load_context             0xfffffff00713c920
_ml_arm_sleep body            0xfffffff00713ce5c (wfi loop 0xfffffff00713cea0)
low exception vector          0xfffffff007139000
IORVBAR cpu0 / cpu1           0x202050000 / 0x202150000
AMCC lock                     0x200000000 + 0x7ec = 0x2000007ec
CPU debug (cpu0)              0x202210000 / halt 0x202240000
secondary reset-address pair  0x202250000 / 0x202350000 (untested)
```

### 10.3 Source statements quoted

- `third_party/xnu-8796.141.3/osfmk/arm64/pinst.s`: the `check_instruction`
  macro and the `__pinst` set, including `_pinst_set_sctlr_trap_addr`.
- `osfmk/arm64/start.s`: `LowResetVectorBase`, the `resume_idle_cpu` /
  `start_cpu` validation, `Lskip_cpu_reset_handler: b .`, and the `__start`
  trampoline comment that ties `IORVBAR` to `LowResetVectorBase`.
- `osfmk/arm64/locore.s`: `check_ktrr_sctlr_trap`, the comment "abort on an
  instruction fetch on reset when enabling the MMU ... not executable at EL1
  (due to KTRR)".
- Siguza, "KTRR" (2018-08-17): the RoRgn and KTRR register definitions, "The
  lock field, when written to, will lock down all three fields", and "If the
  CPU is at EL1 and the MMU is turned on, then any instruction fetch outside
  of that range will fail".
- `build/third_party/orchard-m1n1/src/start.S`, `src/memory.c`: `_start`,
  `apply_rela`, `mmu_init`, `mmu_init_warm`, `warm_mmu_stage_m`.

End.
