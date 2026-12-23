# Swarm 2 — protected-code ROP/JOP as a bootloader: can protected XNU code enter staged m1n1 without a KTRR/AMCC write?

Date: 2026-12-13. Research only: no device access, no source edits, no flight.

Inputs read first: `docs/kpp/A10-WARM-JUMP-LEDGER.md` (including the
2026-12-13 swarm block), `docs/kpp/experiments/a10-ktrr-locked-20261126.md`,
`docs/kpp/research/lane7-historical-a10-primitives-20261213.md`,
`docs/kpp/CPU1-WARM-CONTINUITY-DESIGN.md`,
`docs/kpp/M1N1-ORCHARD-WARM-ENTRY.md`,
`docs/kpp/WARM-M1N1-AUDIT.md`, and offline RE of
`build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`
(iOS 14.1, T8010, `kernelcache.release.iPhone9,1_3`) plus the local m1n1
source in `build/third_party/orchard-m1n1`.

Marks: **[B]** read in this binary here (address given); **[S]** public Apple
source; **[P]** public write-up or third-party source; **[M]** a device
measurement already in this project (document cited); **[m1n1]** local m1n1
source; **[I]** inference.
All addresses are unslid kernelcache VAs unless marked `img+`, where the image
base is `0xfffffff007004000` (so `img+off` is slide-independent and
`PA = K + off`, `K` = the boot's kernel physical base). The shorthand
`0x713xxxx` used in comments means `0xfffffff00713xxxx`, the project's usual
convention. Ghidra project: `:8784`
(`build/ghidra-iphone7-kc-141-live`), 83,370 functions, 5,490 symbols.

Goal of the lane: decide whether a *substantially better* finite ROP/JOP chain
that executes **only from already-KTRR-protected 18A8395 XNU code** can act as
a bootloader and enter staged m1n1 **without a true KTRR/AMCC write**. Fixed
facts from the ledger: CPU0 reset catch works; saved-context ROP restores
state; TTBR0/TLBI/exact-PC branch works; ordinary post-lock DRAM instruction
fetch faults; EDITR is closed; Fender ordinary-DRAM write works but the locked
range is rejected.

---

## 0. Answer first

1. **Verdict: preparatory only.** The protected-code chain can be a complete
   bootloader for everything *except the one instruction fetch that defines
   the entry*. Every requested capability (copy/relocate, quiesce, cache
   state, reset/power transition, exception return, protected transitions)
   exists and is reachable; none of them changes the fetch permission.
2. **The wall is one page wide.** On 18A8395 the KTRR range is
   `[ctrr_begin, cttr_end]` with
   `ctrr_end = phys(__LAST) − sizeof(__LASTDATA_CONST) − 1`
   = `K + 0x76bfff`, while `__LAST.__pinst` starts at `K + 0x76c000`.
   The pinst page is therefore exactly one 16 KiB page **above** the range,
   and the only `msr sctlr_el1` in the whole image is at `__LAST+0x18`
   (`0xfffffff007770018`, `img+0x76c018`) **[B]**. With the MMU on that page
   is not fetchable: the kernel leaf is RNX after lockdown, and the KTRR gap
   still blocks a chain-installed executable leaf. With the MMU off the only
   entry is the reset path, which has no writable-data PC. This is the
   irreducible final fetch.
3. **The complete route is conditional on one number, and that number is one
   read away.** If (and only if) the live `ctrr_end` covered the pinst `msr`
   (`ctrr_end ≥ phys(__LAST)+0x18`), the pinst page would be inside KTRR, and
   the following three-step chain would enter m1n1 without any KTRR/AMCC
   write: identity-map the pinst page at `VA = pinst PA` (executable TTBR0
   leaf), branch to the pinst `msr sctlr_el1,x0` with the cold SCTLR value,
   and let its `ret` return to m1n1's physical entry. The binary arithmetic
   says this cannot be the case (one page short), so the route is **closed**;
   the one cheap discriminator in §8 is a fail-safe way to confirm it on the
   device.
4. **No interpreter rescues it.** XNU contains no AArch64 interpreter. The
   only data-driven instruction executor is the `__pinst` guard thunk: eight
   fixed `MSR` programs whose operand comes from `x0` and whose program page
   is AMCC read-only and KTRR-non-executable. Data parsers (BPF, kxld/OSKext,
   decompressors) never execute their input. A software emulator built out of
   gadgets could in principle *emulate* m1n1, but it cannot give native EL1
   execution, which is the actual goal.
5. **No SMC/HVC.** A full-image scan finds zero `smc` and zero `hvc`
   instructions **[B]**. The Secure Monitor is unreachable from EL1, so the
   EL3 path m1n1 supports (`start_el3`) cannot be entered either.
6. **Probability.** P(the static range arithmetic is what the hardware uses)
   ≈ 98–99 %; P(any protected-code-only complete route) ≈ 0.5–1 %;
   P(the preparatory chain reaches the deterministic final fault) ≈ 95 %.
   These are estimates, not measurements.

---

## 1. The fetch-permission trilemma (why "bootloader" is the wrong verb)

To execute m1n1 at EL1 the core must fetch an instruction whose physical
address is m1n1's staged page, which is ordinary writable DRAM. There are
exactly three ways a fetch at such a PA can be allowed on A10:

| Lever | What it changes | Status on 18A8395 |
| --- | --- | --- |
| KTRR range/lock (`s3_4_c15_c2_2/3/4`) | makes the PA "inside" | true KTRR write; lock is one-way until core reset **[P][D]**; the only in-range writer reads its bounds from read-only `__DATA_CONST` **[B]** |
| `SCTLR_EL1.M = 0` | removes the stage-1 permission check that carries the KTRR rule | the only `msr sctlr_el1` is `__LAST+0x18`; its kernel leaf is remapped **RNX** at lockdown and the PA is outside KTRR, so the chain would need its own executable leaf *and* KTRR coverage **[B][S]** |
| pre-lock / MMU-off execution | fetch happens before the lock, or with no translation | the only MMU-off entry is the reset vector; it re-locks KTRR at `+0x468` before any writable per-CPU data is read, and its only writable inputs are a hang flag, TPIDR (data), and a handler validated to two physical addresses **[B][M]** |

Everything else is data preparation. That is the whole space; the rest of this
document fills in the exact 18A8395 addresses and shows that the chain cannot
manufacture a fourth lever.

Three easy-to-get-wrong points, because they change the porting of older notes:

- **AMCC ≠ KTRR.** The AMCC range (`0x2000007e4/7e8/7ec`, measured
  `[0x801cb8000,0x803de8000]` in test60) blocks *writes*. The KTRR MSR range
  (`ctrr_begin/end` at `0xfffffff0070e3b20/28`) blocks *EL1 instruction
  fetches*. A store rejection (mode 54) says nothing about the fetch rule, and
  a fetch fault says nothing about writability.
- **18A8395 segment order differs from 19H422.** In 18A8395 the order is
  `__TEXT_EXEC`, `__LASTDATA_CONST`, `__LAST`, `__KLD`, `__DATA`
  (`__TEXT_EXEC` ends at VA `0xfffffff00776c000`, `__LAST` at
  `0xfffffff007770000`, `__KLD` at `0xfffffff007774000`) **[B]**. The 19H422
  note that `__KLD` is inside the CPU range does **not** carry over: in
  18A8395 `__KLD` is above `__LAST` and outside the range. Do not copy that
  list.
- **Mach-O `initprot` is not the runtime protection.** `__LAST.__pinst` is
  `r-x` in the file but **RNX** after the KTRR/CTRR lockdown remap
  (`arm_vm_page_granular_RNX`; public `arm_vm_init.c:1697-1703`, same call
  sequence in this binary at `0x7276b0c..0x7276b84`) **[B][S]**. Likewise
  `__LASTDATA_CONST` is `r--` in the file but RWNX early and RNX after
  lockdown. Read the `arm_vm_page_granular_*` calls, not the file flags.

---

## 2. The 18A8395 KTRR range, instruction by instruction

`rorgn_stash_range` is `FUN_fffffff007271470` (writes the two globals; called
once from the boot lockdown path). The relevant tail:

```
0xfffffff007271634  adrp x8, 0xfffffff0070e3000
0xfffffff007271638  ldr  x19, [x8, #0xee8]        ; segLOWESTRO (lowest RO segment)
0xfffffff00727163c  mov  x0, x19
0xfffffff007271640  bl   kvtophys                 ; -> PA
0xfffffff007271668  str  x0, [x8, #0xb20]         ; ctrr_begin = 0xfffffff0070e3b20
0xfffffff007271674  ldr  x19, [x8, #0xf78]        ; segLASTB = __LAST vmaddr
0xfffffff007271678  mov  x0, x19
0xfffffff00727167c  bl   kvtophys                 ; -> PA
0xfffffff0072716a4  ldr  x8,  [x8, #0xf90]        ; segSizeLASTDATACONST
0xfffffff0072716ac  mvn  x8, x8                   ; ~size
0xfffffff0072716b0  add  x8, x0, x8               ; PA - size - 1
0xfffffff0072716b8  str  x8, [x9, #0xb28]         ; ctrr_end = 0xfffffff0070e3b28
```

`segLASTB` and `segSizeLASTDATACONST` are filled earlier by a Mach-O segment
lookup (`FUN_fffffff007276d0c`): the string `"__LAST"` at `0xfffffff007046fd2`
produces the vmaddr stored at `0xfffffff0070e3f78`, and
`"__LASTDATA_CONST"` at `0xfffffff007046fd9` produces the vmsize stored at
`0xfffffff0070e3f90` **[B]**. The public source agrees on what the two symbols
mean (`third_party/xnu-8796.141.3/osfmk/arm64/arm_vm_init.c:2017-2018`:
`segLASTB = getsegdatafromheader(..., "__LAST", &segSizeLAST)` and
`segLASTDATACONSTB = getsegdatafromheader(..., "__LASTDATA_CONST",
&segSizeLASTDATACONST)`) **[S]**. The Mach-O values in this exact file are:

```
__LAST             vmaddr 0xfffffff007770000  vmsize 0x4000  initprot 0x5 (r-x)
__LASTDATA_CONST   vmaddr 0xfffffff00776c000  vmsize 0x4000  initprot 0x1 (r--)
__TEXT_EXEC        vmaddr 0xfffffff007128000  vmsize 0x644000
__KLD              vmaddr 0xfffffff007774000  vmsize 0x4000  initprot 0x3 (rw-)
```

Therefore:

```
ctrr_end = phys(0xfffffff007770000) - 0x4000 - 1 = K + 0x76bfff
__LAST.__pinst starts at                            K + 0x76c000
gap = one 16 KiB page, exactly
```

The reset vector programs exactly these two values:

```
0xfffffff00713843c  adrp x17, 0xfffffff0070e3000
0xfffffff007138440  add  x17, x17, #0xb20
0xfffffff007138444  ldr  x17, [x17]        ; ctrr_begin
0xfffffff007138448  cbz  x17, .             ; zero => spin
0xfffffff00713844c  adrp x19, 0xfffffff0070e3000
0xfffffff007138450  add  x19, x19, #0xb28
0xfffffff007138454  ldr  x19, [x19]        ; ctrr_end
0xfffffff007138458  cbz  x19, .             ; zero => spin
0xfffffff00713845c  msr  s3_4_c15_c2_3, x17 ; KTRR lower
0xfffffff007138460  msr  s3_4_c15_c2_4, x19 ; KTRR upper
0xfffffff007138464  mov  x17, #1
0xfffffff007138468  msr  s3_4_c15_c2_2, x17 ; KTRR lock  <-- window ends
```

This is the whole mechanism. Two independent protections cover the pinst page
at runtime:

- **Page table:** the kernel maps `__LAST` **ROX** early and then, in the
  KTRR/CTRR lockdown block, remaps it **RNX** ("`__LAST,__pinst` should no
  longer be executable", public `arm_vm_init.c:1697-1703`) **[S]**. The same
  three-call sequence is visible in this binary at
  `0xfffffff007276b0c..0xfffffff007276b84`: `segLASTB`/`segSizeLAST`, then
  `segLASTDATA_CONSTB`, then `segKLDB`, each through the page-granular mapper
  at `0xfffffff007276470`, followed by `dsb; tlbi vmalle1is; dsb; isb`
  **[B]**; the public source names that operation RNX **[S]**. So the kernel
  mapping of the pinst page is non-executable at the leaf level, not only
  through KTRR.
- **KTRR:** the locked range ends at `K+0x76bfff`, one page below the pinst
  page **[B]**.

A chain that installs its **own executable leaf** for the pinst PA removes the
first protection; only the KTRR gap remains. That is why §7 is the only
conditional complete route and why the one-page gap is the decisive number.
The gateway flights measured the same KTRR fault class
(`ESR 0x8600000f`, permission fault level 3) after installing an executable
leaf **[M]**; the pinst page with the kernel's own leaf would fault one layer
earlier (RNX).

The pinst page itself (`0xfffffff007770000`, `img+0x76c000`) **[B]**:

```
+0x00  msr ttbr1_el1, x0 ; ret     +0x20  msr spsel, #1        ; ret
+0x08  msr vbar_el1,  x0 ; ret     +0x28  msr s3_4_c15_c2_0, x0 ; ret
+0x10  msr tcr_el1,   x0 ; ret     +0x30  msr s3_4_c15_c2_1, x0 ; ret
+0x18  msr sctlr_el1, x0 ; ret     +0x38  msr s3_4_c15_c2_6, x0 ; ret
```

The page is AMCC-protected: mode 54's write to `__LAST+0x100` was rejected with
`MCCAFERRLOG[0]` matching the target PA **[M]**. The `c2_6` stub has no
in-image caller (its thunk exists at `0xfffffff00713c5b4` but nothing calls
it) **[B]**; it is recorded only so nobody re-derives it as a lever.

### 2.1 The single SCTLR writer (the decisive scan)

Full-image scan for every system-register encoding (all segments, data
included) **[B]**:

| Register | Writers | Addresses |
| --- | --- | --- |
| `SCTLR_EL1` | **1** | `__LAST+0x18` (`0xfffffff007770018`) |
| `SCTLR_EL1` read | 0 | — |
| `SCTLR_EL2/EL3/EL12` | **0** | no `msr` or `mrs` form in the image |
| `TTBR1_EL1` | **1** | `__LAST+0x00` |
| `VBAR_EL1` | **1** | `__LAST+0x08` |
| `TCR_EL1` | 6 | `__LAST+0x10`; exception entry/exit `0x713041c`, `0x713049c`, `0x713051c`, `0x713059c`, `0x71319e4` |
| `TTBR0_EL1` | 6 | `0x713cab4` (the clean `msr ttbr0_el1,x0; isb; ret` gadget); 5 exception-entry writers |
| `SPSel` | 1×#1 | `__LAST+0x20`; `msr spsel,#0` is in-range at `0x713c060`, `0x713c3c8` |
| KTRR `c2_2/3/4` | 2 each | reset vector `0x713845c/60/68`; boot lockdown `0x7271ee0/e4/ec` (bounds from `0x70e3b20/28`, read-only) |
| KTRR `c2_6` | 1 | `__LAST+0x38` (dead) |
| `smc #0` | **0** | — |
| `hvc #0` | **0** | — |
| `eret` | **2** | `0x7131468` (SCTLR-trap return), `0x71319f8` (exception-return frame) |

Consequences, in order of importance:

- **No in-range instruction can clear `SCTLR_EL1.M`.** The only writer is the
  pinst stub; with the kernel's mapping it is RNX at the leaf and outside
  KTRR, and a chain-installed executable leaf still hits the KTRR gap. There
  is no `mrs sctlr_el1` either, so even a read-back oracle has to go through
  the MMU-off boot path.
- **No monitor call exists.** Zero `smc`/`hvc`; the Secure Monitor cannot be
  asked for anything, and m1n1's `start_el3` path is unreachable.
- **KTRR re-programming has no writable input.** The boot site loads
  `ctrr_begin/end` from `__DATA_CONST` (`0x70e3b20/28`, read-only, inside the
  locked range). The reset vector does the same. A ROP chain that jumps to
  `0x7271ee0` with controlled `x9/x10` would be a true KTRR write (excluded by
  the task) and is inert anyway once `c2_2 = 1` **[P][D]**.

### 2.2 The reset path: every pre-MMU branch, audited

`LowResetVectorBase` is at `0xfffffff007138000` (`img+0x134000`);
`reset_vector` at `+0x400`; the KTRR lock at `+0x468` **[B]**. The first VBAR
write in the common start path points at the physical V=P page
`0xfffffff007139000`; the second, immediately before the SCTLR write, sets the
runtime alias `0xffffffc000000000`, and the SCTLR-trap handler at
`0xfffffff007131424` is reached through that alias. The pre-MMU window (the
only place KTRR is clear) contains these control transfers:

```
0xfffffff007138400  msr oslar_el1, xzr
0xfffffff007138404  msr daifset, #0xf
0xfffffff007138408..14  movk x0, #0x4455..#0x6677   ; permission value 1
0xfffffff007138418  bl  0xfffffff00713c58c           ; pinst c2_1 thunk
0xfffffff00713841c..28  movk x0, #0x4545..#0x0101   ; permission value 2
0xfffffff00713842c  bl  0xfffffff00713c564           ; pinst c2_0 thunk
0xfffffff007138430  adrp x17, 0xfffffff0077d0000
0xfffffff007138434  ldr  w17, [x17, #0xe98]          ; lockdown_done (writable __DATA, BSS-class)
0xfffffff007138438  cbz  w17, .                       ; zero => self-loop
0xfffffff00713843c..58  ldr ctrr_begin / ctrr_end, cbz => self-loop
0xfffffff00713845c..68  msr KTRR lower/upper/lock     ; window ends
0xfffffff00713846c  adrp x19, 0xfffffff0070d8000
0xfffffff007138470  add  x19, x19, #0x60              ; ResetHandlerData (RO)
0xfffffff007138474  mrs  x15, mpidr_el1
0xfffffff007138478  and  x0, x15, #0xff
0xfffffff00713847c  ldr  x1, [x19, #8]                ; cpu_data_entries (RO array)
0xfffffff007138484  ldr  x21, [x1]                    ; cpu_data PA
0xfffffff00713848c  ldr  w2, [x21, #0x1d0]            ; CPU_PHYS_ID
0xfffffff007138490  cmp  x0, x2
0xfffffff007138494  b.eq 0xfffffff0071384a8
0xfffffff0071384e4  b .                               ; no entry => spin
0xfffffff0071384a8  adrp x20, 0xfffffff0070e3000
0xfffffff0071384ac  add  x20, x20, #0xb80             ; V=P offset pair (RO)
0xfffffff0071384b0  ldr  x0, [x21, #0xc0]             ; CPU_RESET_HANDLER (writable)
0xfffffff0071384b4  cbz  x0, 0xfffffff0071384e4
0xfffffff0071384b8  adrp x2, 0xfffffff00713c000       ; physical, MMU off
0xfffffff0071384c0  cmp  x0, x2
0xfffffff0071384c4  b.eq 0xfffffff0071384d8
0xfffffff0071384c8  adrp x2, 0xfffffff00713c000
0xfffffff0071384cc  add  x2, x2, #0xc                 ; 0x713c00c
0xfffffff0071384d0  cmp  x0, x2
0xfffffff0071384d4  b.ne 0xfffffff0071384e4            ; anything else => spin
0xfffffff0071384d8  ldr  x13, [x21, #0x30]             ; TPIDR_EL1 value (writable)
0xfffffff0071384dc  msr  tpidr_el1, x13               ; data only
0xfffffff0071384e0  blr  x0                            ; one of two fixed handlers
```

The two handlers are stubs that overwrite `x30` with a fixed continuation and
jump to the common start path **[B]**:

```
0xfffffff00713c000  adrp x30, 0xfffffff007275000 ; resume_idle_cpu continuation
0xfffffff00713c004  add  x30, x30, #0x84c      ; 0xfffffff00727584c
0xfffffff00713c008  b    0xfffffff00713c018
0xfffffff00713c00c  adrp x30, 0xfffffff007275000 ; start_cpu continuation
0xfffffff00713c010  add  x30, x30, #0x638      ; 0xfffffff007275638
0xfffffff00713c014  b    0xfffffff00713c018
```

The common start path (`0x713c018`..`0x713c3c0`) runs with the MMU **off** and
builds the V=P bootstrap. Its writes are the only protection-relevant ones:

```
0xfffffff00713c024  bl   0x713c4c4   ; VBAR thunk, x0 = 0x7139000 (physical)
0xfffffff00713c050  bl   0x713c53c   ; SPSel thunk (SPSel=1)
0xfffffff00713c058  mov  sp, x0      ; SP from cpu_data+0x28 (writable!)
0xfffffff00713c05c  ldr  x0, [x21, #0x18]
0xfffffff00713c060  msr  spsel, #0   ; in-range
0xfffffff00713c064  mov  sp, x0      ; SP_EL0 from cpu_data+0x18 (writable)
0xfffffff00713c068  add  x30, x30, x22
0xfffffff00713c06c  sub  x30, x30, x23
0xfffffff00713c070  b    0x713c2bc
...
0xfffffff00713c2d0  bl   0x713c4ec   ; TCR thunk
0xfffffff00713c2e0  bl   0x713caac   ; msr ttbr0_el1,x0; isb; ret (V=P root)
0xfffffff00713c2f4  bl   0x713c49c   ; TTBR1 thunk
0xfffffff00713c374  bl   0x713c49c   ; TTBR1 thunk (second root)
0xfffffff00713c3a4  bl   0x713c4c4   ; VBAR thunk, runtime alias 0xffffffc000000000
0xfffffff00713c3c0  bl   0x713c53c   ; SPSel thunk, SPSel=1
0xfffffff00713c3c4  bl   0x713c514   ; SCTLR thunk, x0 = 0x3454593d
0xfffffff00713c3c8  msr  spsel, #0
0xfffffff00713c3cc  mov  x30, x1
0xfffffff00713c3d0  isb
0xfffffff00713c3d4  movk x1, #0x3454593d
0xfffffff00713c3e4  cmp  x0, x1      ; read-back of the written value
0xfffffff00713c3e8  b.ne 0x713c3e8   ; mismatch => spin
```

What is **not** there, and why the reset path cannot be steered:

- The only writable pre-lock read is `lockdown_done` (`0x77d0e98`), whose only
  consumer is `cbz -> self` **[B]**. It can hang, never redirect.
- `ctrr_begin/end`, `ResetHandlerData`, the `cpu_data_entries` array and the
  V=P offset pair are all in `__DATA_CONST` (read-only, inside KTRR)
  **[B]**. The chain cannot change them.
- `cpu_data+0xc0` (handler) is writable, but the vector compares it against
  exactly two physical addresses and spins on anything else **[B]**. The
  A9-era "writable rotation" is now a validated two-target `blr`.
- `cpu_data+0x30` (TPIDR) and `cpu_data+0x18/0x28` (SPs) are writable, but
  they are data only; the continuations use `x30` for control, and `x30` is a
  fixed immediate from the handler stub.
- The SCTLR value is an immediate (`0x3454593d`), not a load; TTBR1/TCR/VBAR
  come from read-only `__DATA_CONST` or immediates. There is no writable
  input to any of them in this window.
- The boot KTRR re-lock site `0x7271ed0` reads its bounds from the same
  read-only globals; there is no second, writable KTRR source **[B]**.

This is the instruction-level confirmation of the ledger's model: the
pre-lock window exists, but it has no data-dependent control pointer. The
later `ret` at `0x713c470` returns to the fixed continuation (`0x727584c` or
`0x7275638`), both *after* the MMU-on SCTLR write, so the stack pointer set
from writable `cpu_data` is never used to return before the lock.

### 2.3 The SCTLR trap and the exception-return trampoline

XNU carries a handler for an instruction abort at the pinst `ret` with the
MMU on. It is needed because the runtime leaf is RNX (and KTRR also excludes
the page); it proves XNU expects the pinst `ret` to fault, not that the fault
is KTRR-only **[B][S]**:

```
0xfffffff007131424  sub  sp, sp, #0x350
0xfffffff007131428  stp  x0, x1, [sp, #8]
0xfffffff00713142c  mrs  x0, esr_el1
0xfffffff007131430  and  x0, x0, #~0x3f
0xfffffff007131434  mov  w1, #0x86000000          ; instruction abort, same EL
0xfffffff00713143c  cmp  x0, x1
0xfffffff007131440  mrs  x0, elr_el1
0xfffffff007131444  adrp x1, 0xfffffff007770000
0xfffffff007131448  add  x1, x1, #0x1c           ; pinst ret
0xfffffff00713144c  sub  x1, x1, x22             ; -> physical
0xfffffff007131450  add  x1, x1, x23
0xfffffff007131454  ccmp x0, x1, #0, eq
0xfffffff007131460  b.ne 0x71311d4               ; generic handler
0xfffffff007131464  msr  elr_el1, x30
0xfffffff007131468  eret
```

The other `eret` is the normal exception return; it restores a complete frame
and gives the chain an "EL1 jump anywhere" primitive **[B]**:

```
frame at SP (the code does `mov x0, sp`), entered at 0x7131910:
  +0x008 x0   +0x010 x1   +0x018..0x0f0 x2..x29
  +0x0f8 x30  +0x100 SP   +0x108 ELR      +0x110 SPSR
  +0x140..0x320 FP/SIMD   +0x340 FPSR     +0x344 FPCR
0xfffffff007131910  mov  x0, sp
0xfffffff007131914  ldr  w2, [x0, #0x110]   ; SPSR
0xfffffff007131918  ldr  x1, [x0, #0x108]   ; ELR
0xfffffff00713192c  msr  elr_el1, x1
0xfffffff007131930  msr  spsr_el1, x2
0xfffffff0071319c0  ldr  x1, [x0, #0x100]   ; SP
0xfffffff0071319f8  eret
```

This is a cleaner "jump to m1n1" primitive than the TTBR0/TLBI gateway used
in the flights: set `SP` to a writable frame, put `ELR = m1n1 VA`,
`SPSR = 0x5` (EL1h), `SP = m1n1 stack`, and `br 0xfffffff007131910`. It still
fetches `ELR` at EL1 with the MMU on; with a chain-installed executable leaf
(the gateway mechanism) the remaining wall is KTRR, exactly as in §6.1. It is
the minimal *would-be* final chain.

An `eret` to **EL0** is the only variant the KTRR rule does not block (EL0
fetches are unrestricted **[D]**). It fails immediately for a different
reason: m1n1's `_start` executes `bl debug_putc` (MMIO at an EL1-only page)
and `msr spsel, #1` (privileged), both trapping at EL0; there is no way back
to native EL1 execution. Patching m1n1 to be EL0-clean is not viable because
a bootloader must program the MMU, PMGR and system registers.

### 2.4 The `__pinst` guard is the only "bounded interpreter"

Each pinst thunk is a guarded one-instruction executor **[B]**:

```
0xfffffff00713c564  mov  x2, #-0x29a1000000000000
0xfffffff00713c568  movk x2, #0x3c0, lsl #32
0xfffffff00713c56c  movk x2, #0xd51c, lsl #16
0xfffffff00713c570  movk x2, #0xf200                 ; {msr c2_0,x0; ret}
0xfffffff00713c574  adrp x3, 0xfffffff007770000
0xfffffff00713c578  add  x3, x3, #0x28
0xfffffff00713c57c  ldr  x3, [x3]                    ; actual 8 bytes at pinst
0xfffffff00713c580  cmp  x2, x3
0xfffffff00713c584  b.ne 0xfffffff00713c584          ; mismatch => spin
0xfffffff00713c588  b    0xfffffff007770028          ; execute the fixed stub
```

The eight thunks are at `0xfffffff00713c49c`, `c4c4`, `c4ec`, `c514`, `c53c`,
`c564`, `c58c`, `c5b4` (TTBR1, VBAR, TCR, SCTLR, SPSel, `c2_0`, `c2_1`,
`c2_6`). The "program" is the pinst page (AMCC read-only, KTRR-excluded); the
"operand" is `x0`. It is bounded to eight fixed `MSR`s. Post-lock with the MMU
on, the `b` target itself is not fetchable, so the interpreter is unusable.

Everything else in the image that looks like an interpreter is a *data*
parser: BPF/segbpf filters, `kxld`/`OSKext` Mach-O relocation, the decmpfs
decompressors, the ADT parser. None executes its input. A full-image string
scan finds no `hv_emulate`, no `hv_vcpu`, no `armv8_deprecated`, and no
instruction-emulation engine **[B]**. A software AArch64 emulator built from
gadgets would have to emulate every privileged operation m1n1 needs; it cannot
turn emulation into the native EL1 execution Linux requires.

---

## 3. Gadget/function inventory by requested category

All addresses are unslid VA and `img+off`; `PA = K + off`. Every entry is
`__TEXT_EXEC` unless noted, so the chain can call it post-lock.

### 3.1 Copy / relocate / physical translation

| Purpose | Symbol / gadget | VA | img+ |
| --- | --- | --- | --- |
| memcpy | `_memcpy` = `_memmove` | `0xfffffff0071287f0` | `0x1247f0` |
| bcopy | `_bcopy` = `_ovbcopy` | `0xfffffff0071287e0` | `0x1247e0` |
| PA→PA copy | `_bcopy_phys` | `0xfffffff00727815c` | `0x27415c` |
| memset | `_memset` | `0xfffffff007128a20` | `0x124a20` |
| VA→PA (page table) | `_pmap_find_phys` | `0xfffffff00726c0cc` | `0x2680cc` |
| VA→PA (AT, PAR_EL1) | `at s1e1r, x0; ...; ret` | `0xfffffff00713cae4` | `0x138ae4` |
| VA→PA write check | `at s1e1w, x0; ...; ret` | `0xfffffff00713cb4c` | `0x138b4c` |
| phys read/write | `_ml_phys_read`, `_ml_phys_write` (`word_64` = 4 B, `double_64` = 8 B) | `0xfffffff0072787b4`, `0xfffffff007278bd4`, `0xfffffff007278bec` | `0x2747b4`, `0x274bd4`, `0x274bec` |
| MMIO write 32/64 | `_ml_io_write32` = `str w1,[x0]; ret`; `_ml_io_write64` = `str x1,[x0]; ret` | `0xfffffff00718482c`, `0xfffffff007184834` | `0x18082c`, `0x180834` |

The chain can stage m1n1 wherever it likes and compute the physical addresses
it needs. m1n1 itself is relocatable: `_base = 0`, `apply_rela` runs at
`_start`, and `_start` derives its runtime base from PC-relative `adrp`
**[m1n1 source]**. So no relocator is needed in the chain; only a copy, a BSS
clear and a cache clean.

### 3.2 Hardware quiesce

| Purpose | Symbol / gadget | VA | img+ |
| --- | --- | --- | --- |
| local IRQ/FIQ off | `_ml_set_interrupts_enabled(false)` | `0xfffffff00727dc90` | `0x279c90` |
| per-CPU halt (vtable) | `_PE_cpu_halt` | `0xfffffff0076faff0` | `0x6f6ff0` |
| per-CPU quiesce (vtable) + gate | `_PE_cpu_machine_quiesce`, gate `0xfffffff007814ae8` | `0xfffffff0076fb0bc` | `0x6f70bc` |
| platform halt/restart (vtable) | `_PEHaltRestart`, `IOPlatformExpert::haltRestart` | `0xfffffff0076f8d08`, `0xfffffff0076f5718` | `0x6f4d08`, `0x6f1718` |
| CPU idle/sleep (WFE, debug-wake) | `_ml_arm_sleep` | `0xfffffff007272c5c` | `0x26ec5c` |
| offline a secondary | `_processor_exit` → `processor_shutdown`; gate read at `0xfffffff007814ae8` | `0xfffffff007188a24` | `0x184a24` |
| processor object lookup | `_cpu_to_processor` | `0xfffffff00727379c` | `0x26f79c` |
| delay / cache flush via IOKit | `_IOSleep`, `_IOFlushProcessorCache` | `0xfffffff0076a1998`, `0xfffffff0076a1904` | `0x69d998`, `0x69d904` |
| whole-I-cache invalidate | `dsb sy; ic ialluis; dsb sy; isb; ret` | `0xfffffff00712d4f0` | `0x1294f0` |

The watchdog and PMGR/AOP/DART quiesce are MMIO writes through
`_ml_io_write32/64` (the A9 warm path's `wdt_disable`-equivalent; the A10 WDT
base must come from the ADT, as the A8 port study notes). The vtable-based
calls (`PE_cpu_halt`, `PE_cpu_machine_quiesce`, `haltRestart`) are the
"existing protected transitions" that on A9 carried the warm jump; on A10 they
branch through writable-data function pointers to a fixed target and are
subject to the same fetch rule if redirected.

### 3.3 SCTLR / TCR / TTBR / cache state

| Purpose | Symbol / gadget | VA | img+ |
| --- | --- | --- | --- |
| SCTLR write (only) | pinst `msr sctlr_el1,x0; ret` (kernel leaf RNX after lockdown) | `0xfffffff007770018` | `0x76c018` |
| SCTLR thunk (guarded) | `0xfffffff00713c514` | `0xfffffff00713c514` | `0x138514` |
| TTBR1 / VBAR / TCR / SPSel / c2_x | pinst stubs `+0x00/08/10/20/28/30/38` | `0xfffffff007770000..38` | `0x76c000..38` |
| TTBR0 write | `orr x0,x0,#0x1000000000000; dsb ish; msr ttbr0_el1,x0; isb; ret` | `0xfffffff00713cab4` | `0x138ab4` |
| TCR/TTBR0 exception-exit writers | `0xfffffff0071319e4`, `0xfffffff0071319f0` | — | `0x12d9e4`, `0x12d9f0` |
| D-cache clean+invalidate to PoC (range) | `dc civac` loop | `0xfffffff00712d564` | `0x129564` |
| I-cache invalidate by VA (range) | `ic ivau` loop | `0xfffffff00712d504` | `0x129504` |
| `_flush_dcache64` / `_invalidate_icache64` | wrappers | `0xfffffff00712d61c`, `0xfffffff00712d624` | `0x12961c`, `0x129624` |
| `_flush_dcache` | `dsb sy; ret` | `0xfffffff007271f70` | `0x26df70` |

The exact cold SCTLR value m1n1 wants is the reset/cold state the project
measured on a freshly reset core, `0x30d50800` **[M]**; the chain's hard
requirement is only `M = 0`, and it should clear `C`/`I` as well if it wants the
exact iBoot-style cold state. The running kernel's value is `0x3454593d` (the
immediate written at boot, `0x713c3b4`), and there is no in-range writer, so
the chain knows both constants exactly.

### 3.4 Reset / power transitions

| Transition | Address | Use to the chain |
| --- | --- | --- |
| CPU0 reset vector | `0xfffffff007138400` (`img+0x134400`) | only MMU-off entry; re-locks KTRR at `+0x468`; no writable PC |
| reset handlers | `0xfffffff00713c000` / `0xfffffff00713c00c` | validated `blr` targets; set `x30` to fixed continuations |
| common start (MMU off → on) | `0xfffffff00713c018` | fixed constants; no writable PC |
| post-MMU-on continuations | `0xfffffff00727584c` (`resume_idle_cpu`), `0xfffffff007275638` (`start_cpu`) | `ret` targets fixed by the stubs |
| boot KTRR lockdown | `0xfffffff007271ed0` | bounds from RO `__DATA_CONST`; inert post-lock |
| deep idle / wake | `_ml_arm_sleep` `0xfffffff007272c5c` | on wake the core re-enters the reset vector; AOP re-arms IORVBAR. Closed by lane 5/7 **[M]** |
| platform halt/restart | `_PEHaltRestart` `0xfffffff0076f8d08` | reboots the SoC into iBoot, not m1n1; not a warm entry |

### 3.5 Exception return / reset trampoline

- Normal `eret` and frame restore: `0xfffffff007131910`..`0xfffffff0071319f8`
  (layout in §2.3). Gives EL1 PC + PSTATE + SP control; fetch still checked.
- SCTLR-trap return: `0xfffffff007131424`..`0xfffffff007131468`; recognizes
  `ESR 0x86000000` at the pinst `ret` and `eret`s to `x30`. This is the
  in-binary proof that the pinst `ret` is expected to fault with the MMU on,
  and a generic "return to x30" primitive.
- The reset trampoline is the vector itself; it is not a trampoline the chain
  can parameterize (§2.2).

### 3.6 Existing protected transitions (what they can and cannot do)

| Transition | Target source | Post-lock result |
| --- | --- | --- |
| pinst `MSR` thunks | fixed `__LAST` page + `x0` | works only in the MMU-off window; with MMU on the `b` target faults |
| exception `eret` | frame in writable data | jumps to any EL1 VA; fetch check applies |
| reset vector `blr x0` | `cpu_data+0xc0`, validated | only two physical handlers; anything else spins |
| `PE_cpu_halt` / `quiesceCPU` / `haltRestart` | object vtable in writable heap | redirect to DRAM faults; fixed target works |
| `processor_exit` / `processor_shutdown` | scheduler state + gate `0x7814ae8` | can offline a secondary; no code execution |
| `ml_arm_sleep` | debug/PE MMIO | sleep/wake re-enters the vector; no redirect |
| SMC/HVC | none in image | monitor unreachable |

---

## 4. What a "substantially better" chain can buy

| Improvement | Possible? | Effect on the verdict |
| --- | --- | --- |
| More expressive bootloader (loops, page lists, conditionals) via a JOP dispatcher over writable tables | yes | helps staging/quiesce; does not change the fetch |
| Cleaner final-fetch setup (no register/PSTATE bookkeeping) | yes (the `eret` frame) | makes the negative cheaper to express; a DRAM target still needs an executable leaf |
| Idempotent / fail-safe final probe | yes (write the same SCTLR value through an identity leaf) | enables the D2 discriminator in §8 |
| Avoid the KTRR physical-fetch rule | no | the rule is on the PA, not on the chain |
| Turn the MMU off from in-range code | no | the only SCTLR writer is outside the range (and RNX at the leaf) |
| Repurpose the pinst interpreter to execute m1n1 | no | its program is 8 fixed MSRs in an AMCC-read-only page |
| Emulate m1n1 in software | theoretically, with a gadget-built AArch64 emulator | not native EL1, unusable for Linux; not a route |

The last row is the only "complete" shape that does not require a KTRR/AMCC
write, and it is not a bootloader: it is an emulator that would run m1n1 (and
then Linux) interpreted, with no access to the real MMU, timers, DMA or
interrupts at native speed. It is recorded so the idea is not re-derived as a
shortcut.

---

## 5. m1n1 entry requirements (local source)

From `build/third_party/orchard-m1n1/src/start.S` and `src/startup.c`:

```
_start:                 mov x19, x0                 ; boot_args
                        bl warm_cstar_capture        ; WARM_ENTRY build
                        msr spsel, #1 ; isb
                        adrp x1, _stack_bot ; mov sp, x1
                        bl apply_rela                ; self-relocation (_base = 0)
                        bl pan_fixup
                        mrs x8, CurrentEL ; cmp #0xc ; beq start_el3
                        mov x0, x19 ; mov x1, x20 ; bl _start_c
```

`_start_c(boot_args, base)` copies `boot_args` from `x0` and, on the cold path,
calls `mmu_init()` (own TCR/MAIR/TTBR1, enables the MMU); the warm path calls
`mmu_init_warm()` and inherits XNU's TCR/MAIR/TTBR1. So:

- **Cold-style entry (what a bootloader must produce):** EL1, MMU and caches
  off, `x0` = physical address of a valid `boot_args` block, the body at its
  physical place, nothing else. `_start` selects SP_EL1 and its own stack,
  relocates itself and is position-independent. This is exactly the state the
  reset path reaches — and exactly the fetch the KTRR rule denies.
- **Warm entry (what A9 used):** MMU on, XNU's TCR/MAIR/TTBR1 inherited,
  `mmu_init_warm()` extends the mappings. On A10 this requires fetching m1n1
  from DRAM with the MMU on, which is the measured KTRR fault. On A9 it worked
  because there is no KTRR **[M]**.

The current Orchard warm body places `_start` at offset `+0x800` of a
1,261,568-byte body (`docs/kpp/M1N1-ORCHARD-WARM-ENTRY.md`); the offset is a
build/linker property, so re-read the built body's header for any other build.
Nothing SoC-specific in `_start` changes the entry contract; the A10-specific
work is the boot-args/ADT content and the `mmu_init` choice.

---

## 6. Minimal chains

### 6.1 Minimal "would-be entry" chain (the wall in one gadget)

This is the smallest protected-code chain that reaches the final fetch. It
needs no copy and no quiesce. A DRAM target is not mapped executable by the
kernel (the physmap is NX, and `__LAST` is RNX after lockdown), so use the
proven gateway TTBR0 leaf and its VA; the `eret` frame replaces the final
`br`/PSTATE bookkeeping, not the leaf.

```
1. SP = frame (writable DRAM, 0x350 bytes)
   frame+0x100 = m1n1 stack VA
   frame+0x108 = m1n1 entry VA   (mapped to the staged PA by the gateway leaf)
   frame+0x110 = 0x5             (EL1h)
2. br 0xfffffff007131910        (exception-return frame restore)
3. eret at 0xfffffff0071319f8
4. first fetch of m1n1 -> instruction abort, ESR 0x8600000f,
   IFSC 0b001111, ELR = FAR = m1n1 entry
```

Two values and one branch. The last three gateway flights already measured the
same fault class at the same kind of target **[M]**; the `eret` shape only
changes the register/PSTATE setup, not the fetch. **No new flight is needed to
know the outcome.**

### 6.2 Minimal preparatory bootloader chain (everything except the entry)

A realistic "best chain", in call order, with the exact targets:

```
1. ml_set_interrupts_enabled(false)                 0xfffffff00727dc90
2. stage: bcopy_phys / memcpy + memset              0xfffffff00727815c
                                                    0xfffffff0071287f0
                                                    0xfffffff007128a20
3. cache: dc civac loop (VA,len)                    0xfffffff00712d564
          ic ialluis                                0xfffffff00712d4f0
4. quiesce: watchdog/AOP/PMGR MMIO via ml_io_write32 0xfffffff00718482c
            (A10 WDT base from the ADT; A9 equivalent 0x2102b0000)
5. park CPU1: gate 0xfffffff007814ae8, processor_exit(CPU1)
              0xfffffff007188a24 (or PE_cpu_halt 0xfffffff0076faff0)
6. build boot_args in retained DRAM (phys_base/virt_base/mem_size/devtree)
7. final: frame + br 0xfffffff007131910 -> eret -> KTRR fault
   (the frame's target VA uses the gateway leaf)
```

Steps 1–6 are the bootloader; step 7 is the irreducible fetch. The chain is
"substantially better" than the A9-era pivot in that it uses only protected
text, has no text patches, and is idempotent; the only page-table work is the
one executable leaf every DRAM target needs. It still cannot do step 7.

---

## 7. The one conditional complete route (and why it is closed)

Suppose for a moment that the live `ctrr_end` covered the pinst `msr`
(`ctrr_end ≥ phys(__LAST)+0x18`, i.e., the pinst page inside the KTRR range).
Then this chain would enter m1n1 with **no KTRR and no AMCC write**:

```
1. ROP installs a TTBR0 leaf for page K+0x76c000
      VA = PA = K+0x76c000 (a low VA, e.g. 0x803de4000 if K=0x803678000)
      PA field = pinst page PA
      executable tuple = the measured live-XNU shape (last flight
      0x044000081c1d4e83, with the PA/index fields replaced by the pinst page)
   + TLBI VMALLE1IS + dsb/isb        (same mechanism as the proven gateway)
2. x0 = 0x30d50800 (cold SCTLR, or any value with M=0)
   x30 = m1n1 physical entry
   br VA (the pinst `msr sctlr_el1,x0` at pinst PA)
3. the MSR executes (the PA is inside KTRR in this hypothesis), the MMU goes
   off; the pinst `ret` is fetched at VA=PA+0x1c, i.e. the pinst page itself,
   and returns to x30 = m1n1 PA
4. m1n1 `_start` runs at EL1, MMU off, x0 = boot_args PA
```

The identity mapping is what makes the MMU-off transition survivable: the PC
after the `msr` is the identity VA of the pinst page, so with the MMU off it is
still the pinst page, and the `ret` executes. This is the *only* complete
route in the protected-code family, and it hinges on the pinst page being
inside KTRR.

The binary says it is not: `ctrr_end = K + 0x76bfff`, pinst at `K + 0x76c000`.
That is a one-page gap. It is what closes the identity-leaf route; the kernel's
own leaf is separately RNX after lockdown (§2). Both protections are
deliberate, and the `check_ktrr_sctlr_trap` handler is built around the
resulting fault. **The complete route is closed by one 16 KiB page.**

Two secondary reasons it would still be hard even if the gap were absent:

- The identity leaf has to be installed at a VA numerically equal to the
  pinst PA (~34 GB), which is in a different 64 GB L2 region from the
  gateway's 4 GB VA; the chain adds the tables it needs (Gate B-style wired
  pages). The mechanism is proven, the table depth is not.
- The chain must survive the MMU-off transition with no exception in between;
  any fault at that moment vectors through a high VBAR that is not valid as a
  PA. The route is exact, not robust.

---

## 8. Smallest discriminators

### D0 — static (done here, no device)

The decisive structural facts are all readable offline and already measured
in this document: one SCTLR writer at `__LAST+0x18`; zero SMC/HVC; the reset
path's only writable control input is a hang flag; the KTRR bounds come from
read-only `__DATA_CONST`. **Verdict from D0: preparatory only.**

### D1 — one read, no write (recommended, cheapest)

Read the live `ctrr_end` word at `0xfffffff0070e3b28 + slide` (in
`__DATA_CONST`, readable by the existing libkrw) and the live `ctrr_begin` at
`0xfffffff0070e3b20 + slide`.

- Expected: `ctrr_end = K + 0x76bfff` (one page below `__LAST`), where `K` is
  the boot's kernel physical base. `ctrr_begin` should be at or below
  `__PRELINK_TEXT` (`K + 0x...`), possibly lowered for the static trust cache.
- If `ctrr_end >= K + 0x76c018` (the pinst `msr` included), the pinst page is
  inside KTRR: the complete route in §7 is open. Anything else: closed.
- No device state changes; one or two 8-byte reads. This is the single number
  that decides a whole mechanism, analogous to lane 7's R0 for the AMCC range.

### D2 — one branch, fail-safe (the behavioral version)

If a receipt stronger than a read is wanted, reuse the proven gateway
mechanism with the pinst page as the target: install an executable TTBR0
identity leaf for page `K+0x76c000` (`VA = PA`), TLBI, then branch to
`K+0x76c018` with a **same-value** SCTLR write:

```
VA/PA page = K + 0x76c000   ; identity leaf
branch to   = K + 0x76c018  ; pinst `msr sctlr_el1,x0`
x0          = 0x3454593d     ; the value the boot wrote; XNU never changes it
x30         = the ROP0 cookie path ; safe continuation
```

The leaf is executable by construction, so the MMU check passes and the only
remaining gate is KTRR:

- If the pinst PA is outside KTRR (expected): the fetch faults before the MSR
  executes; panic receipt `ELR = FAR = VA`, `ESR = 0x8600000f`, IFSC
  `0b001111`. That is the KTRR permission fault, not a page-table fault and
  not the kernel's RNX leaf (the identity leaf is the chain's own).
- If it is inside KTRR (surprise): the MSR writes the same value (no state
  change), the `ret` at `VA=PA+0x1c` is fetched through the same executable
  leaf, returns to `x30`, and the chain can report success. The probe is
  fail-safe in both directions (the same-value write cannot change state, and
  the MMU stays on throughout).
- It needs the gateway's TTBR0 leaf/TLBI (already proven), no KTRR/AMCC write,
  and no new artifact beyond the existing saved-context ROP. The VA is in the
  32–64 GB TTBR0 region, a different L2 region from the gateway's 4 GB VA; the
  chain adds the tables it needs (Gate B-style wired pages). It is the
  smallest decisive flight and the only one this lane would fund.

### D3 — not recommended

A write to `s3_4_c15_c2_3/4` with the lock set (via the boot site
`0x7271ee0` with controlled `x9/x10`) would test the one-way lock, but it is a
true KTRR write and is outside this task's premise. Do not fly it as part of
this route.

---

## 9. Probabilities (estimates, not measurements)

| Claim | P |
| --- | --- |
| `ctrr_end = K + 0x76bfff`, pinst outside KTRR (D1) | 98–99 % |
| D2 faults at the pinst MSR as predicted | 98–99 % |
| Complete protected-code route, given D1/D2 as predicted | ≈ 0.5 % (residual: an in-range SCTLR path not found; a fetch-rule quirk; the lock semantics) |
| Preparatory chain (steps 1–6 of §6.2) works to the final fault | ≈ 95 % |
| A general AArch64 interpreter exists in this image, or can be built from its gadgets for practical use | < 1 % |
| Overall: protected-code-only entry into m1n1 inside this project's constraints | ≈ 1 % |

The residual 1 % is not a plan; it is the set of facts that would have to be
different from the binary and the measurements. D1/D2 are cheap enough to
retire it.

---

## 10. What would change the verdict

1. **D1/D2 shows the pinst page inside KTRR.** Then §7 is the complete route;
   the next work is the identity TTBR0 leaf + the cold SCTLR value, and m1n1
   enters with the MMU off. This is the only surprise that matters.
2. **A second in-range `msr sctlr_el1` appears** (different build or a
   kext). The scan is exhaustive for this file; a different kernelcache must
   be re-scanned before porting the verdict.
3. **An SMC/HVC path appears** (a kext, a different build, or a monitor ABI).
   Currently zero; a working SMC that returns to EL1 at a chosen PC would be a
   new lever.
4. **The KTRR lock is not one-way.** If a post-lock write to `c2_3/4` took
   effect, the boot site `0x7271ee0` would give a controlled range. This is a
   true KTRR write (excluded) and contradicts [P][D]; D3 is the test and is
   not recommended.
5. **An AMCC write primitive appears.** It would let the chain patch a page
   inside the KTRR range (e.g. `__pinst`, a reset handler, or a text gadget)
   and execute it. That is the closed dmaFail/Yalu family; the mode-54
   rejection and the `check_instruction` guard are the evidence, and it is
   outside this task's premise.
6. **A writable page inside the KTRR range exists.** The 18A8395 layout has
   none: the range ends at `__TEXT_EXEC` and every segment inside is read-only
   at runtime (ROX or RNX), not writable. `__KLD` is writable but outside the
   range (and its post-lock use is boot-only).
7. **A general software AArch64 emulator is added to protected text.** It
   would emulate m1n1/Linux but not run them natively; it is not a route to
   the project goal.

---

## 11. Cross-lane hand-offs (one line each)

- **Lane 1 (reset/IORVBAR ordering):** the KTRR bounds are
  `0xfffffff0070e3b20/28`; the pinst page is `K+0x76c000`; the range ends
  `K+0x76bfff`. Please read both words in the same session as T2 and compare
  with `K+0x76bfff` (D1).
- **Lane 3 (debug/CTI/DAP):** the only SCTLR writer is `__LAST+0x18`; EDITR
  would have to fetch it with the MMU on, which is the same KTRR wall. Do not
  re-open instruction injection as a way to clear the MMU.
- **Lane 4/6 (requesters/cache):** any locked-range write must also beat the
  KTRR fetch rule to be useful; the pinst page is AMCC-read-only, and the
  guard reads the same page, so a single write is not enough.
- **Lane 5 (PMGR/sleep):** deep idle/wake re-enters the reset vector and the
  AOP re-arms IORVBAR; the vector's only writable input is a hang flag. The
  "wake with KTRR clear" premise is false at the first instruction.
- **Lane 7/8 (historical/pre-lock pointers):** confirmed instruction by
  instruction on 18A8395; the only new number is `ctrr_end`, and it is one
  page short of the pinst page.

---

## 12. Verdict

**Preparatory only.** The protected-code ROP/JOP chain can be a complete
bootloader — stage and relocate m1n1, clean caches, build `boot_args`,
disable the watchdog, quiesce and park the other CPU, and reach a
deterministic final branch — but it cannot perform the final instruction
fetch. The only protected SCTLR writer is one page above the KTRR range; the
only MMU-off entry is the reset vector, which re-locks KTRR before any
writable input; and there is no SMC, no in-range KTRR writer with writable
bounds, and no interpreter. The complete route in §7 is real but requires the
pinst page to be inside KTRR; the binary (`ctrr_end = K+0x76bfff`,
`__LAST = K+0x76c000`) says it is not. **Complete route: closed by one 16 KiB
page; chain: preparatory only.** D1 (one read) or D2 (one fail-safe branch)
is the smallest test that would reopen it.

**Final label: preparatory only (the complete route is closed).**

---

### Sources

- Offline RE of `build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`
  (this lane; all `[B]` addresses), Mach-O segment table, symbol table.
- `docs/kpp/A10-WARM-JUMP-LEDGER.md` (modes 51/53/54/55, ROP0, gateway, AMCC
  range, EDITR closure, reset-vector lane results).
- `docs/kpp/experiments/a10-ktrr-locked-20261126.md` (KTRR mechanism, the
  pinst page, the `check_ktrr_sctlr_trap` shape, the one-way lock).
- `docs/kpp/research/lane7-historical-a10-primitives-20261213.md` (§1 reset
  vector, §2 history, §3 AOP/IORVBAR).
- `docs/kpp/M1N1-ORCHARD-WARM-ENTRY.md` and `docs/kpp/WARM-M1N1-AUDIT.md`
  (A9 warm entry, `_start` offset, quiesce/watchdog requirements).
- `build/third_party/orchard-m1n1/src/start.S`, `src/startup.c`, `m1n1.ld`
  (m1n1 entry state and `boot_args`).
- `third_party/xnu-8796.141.3/osfmk/arm64/arm_vm_init.c` (newer XNU used only
  for symbol semantics: `segLASTB`/`segSizeLASTDATACONST` at lines 2017-2018;
  the `__LAST`/`__LASTDATA_CONST`/`__KLD` RNX lockdown remap at 1697-1703.
  Addresses are *not* taken from this tree).
- Public: Siguza, "KTRR" (2018); Azad/Project Zero, "KTRW" (2019); pongoOS
  `patches.S` (IORVBAR geometry and the one-way lock bit); XNU
  `osfmk/arm64/start.s`, `pinst.s`, `locore.s` (7195-era).
