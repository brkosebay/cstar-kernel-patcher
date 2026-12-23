# Lane 08 — protected ROP and pre-MMU control flow (A10 / 18A8395)

Date: 2026-12-23. Research only: no phone, source change, build, service,
or nested agent was used.

Target: iPhone9,3 / D101AP / T8010 A10, iOS 14.1 18A8395.
Exact binary: `build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`,
SHA-256 `ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419`.
Program identity verified on shared Ghidra `:8784` (`get_program_info`,
image base `0xfffffff00564c000`, `AARCH64:LE:64:AppleSilicon`).

Labels: **[B]** read in this exact kernelcache through shared Ghidra;
**[S]** local newer XNU 8796 source, semantics only, not identical binary;
**[M]** existing device measurement already in the ledger; **[I]** inference;
**[U]** unknown/not measured. All addresses are unslid VAs unless marked
physical. Memory scans were read-only Ghidra `read_memory` calls.

## Result

**Grounded negative: 0 complete chains.**

The reset and exception code contains **two real writable-data control-flow
surfaces that earlier notes did not fully spell out**:

1. `CpuDataEntries` is writable `__common`, so the reset vector's post-lock
   `x21` CPU-data pointer can be replaced by a fake physical `cpu_data`
   object in ordinary DRAM. The handler pointer is still validated against
   only the two fixed physical handler stubs.
2. Exception entry dispatches through an **unvalidated** writable chain
   (`TPIDR_EL1 -> thread+0x530 -> cpu_data+0xb8 -> handler table -> br x18`),
   and the `check_ktrr_sctlr_trap` handler uses writable `SP_EL0` as a stack.

Neither surface changes the fetch-permission endpoint. Every indirect target
reached by these paths executes at EL1 with `SCTLR_EL1.M=1`, so the KTRR
physical execute check applies; the only protected-text destinations are
already reachable by the proven saved-context ROP. There is no in-range
writer of `SCTLR_EL1`, `TTBR1_EL1`, or `VBAR_EL1`, and no writable executable
page inside the live KTRR range. MMU-off `m1n1` entry, even if a separate
lane supplied a pre-lock redirect, is not sustained Linux with the MMU on.

No new device flight is justified by this lane. The static/measured negative
stands unless a new exact-build in-range writer, or a distinct hardware
bypass of the KTRR/KTRR-range rule (lane 01/05/07), appears.

---

## 1. Exact reset → MMU-off setup → continuation flow

### 1.1 Reset vector, pre-lock and lock **[B]**

`LowResetVectorBase`/reset code begins at `0xfffffff007138400`
(`reset_vector` at `+0x400` from the vector page).

Pre-lock flow (`0xfffffff007138400..0xfffffff007138468`):

- `0x7138400 msr oslar_el1,xzr`; `0x7138404 msr DAIFSet,#0xf`.
- `0x7138408..0x713842c` build two immediate APRR/permission values and call
  guarded pinst thunks `0x713c58c` (`c2_1`) and `0x713c564` (`c2_0`). Both
  operands are immediates; no writable input.
- `0x7138430..0x7138438`: load 32-bit `lockdown_done` from
  `0xfffffff0077d0e98` (`__common`, writable) and `cbz w17,0x7138438`.
  A zero value only self-loops, before the lock; a nonzero value proceeds.
  There is no stack, LR, or indirect branch at this park.
- `0x713843c..0x7138444`: load `ctrr_begin` from RO `__const`
  `0xfffffff0070e3b20`; `0x7138448 cbz x17,0x7138448` (zero self-loop).
- `0x713844c..0x7138454`: load `ctrr_end` from RO `__const`
  `0xfffffff0070e3b28`; `0x7138458 cbz x19,0x7138458` (zero self-loop).
- `0x713845c msr S3_4_C15_C2_3,x17`; `0x7138460 ...C2_4,x19`;
  `0x7138464 mov x17,#1`; `0x7138468 ...C2_2,x17` (KTRR lock).

Thus the zero-bound checks **spin**, they do not skip the lock. The lock is
written before any per-CPU handler data is read. Both bound cells are
`__const` inside the KTRR/AMCC protected image and cannot be changed by the
current post-lock ROP; boot lockdown writes the same globals at
`0x7271ee0/e4/ec` with the bounds loaded from those same read-only cells.

### 1.2 Per-CPU selection and handler validation **[B]**

After the lock:

- `0x713846c..0x7138480`: `x19 = 0xfffffff0070d8060`
  (`ResetHandlerData` in `__const`, r--); `x1 = [x19,#8]` is the physical
  address of `CpuDataEntries`; `x3 = x1 + 0x30` scans three 16-byte entries.
- `0x7138484 ldr x21,[x1]` loads each entry's first word as the candidate
  physical `cpu_data` pointer.
- `0x7138488 cbz x21, next`; `0x713848c ldr w2,[x21,#0x1d0]` reads
  `cpu_phys_id`; `0x7138490 cmp x0,x2` compares against
  `MPIDR_EL1 & 0xff` (built at `0x7138474..0x7138478`); equality branches to
  `0x71384a8`.
- `0x71384a8..0x71384ac`: `x20 = 0xfffffff0070e3b80` (`__const`,
  r--).
- `0x71384b0 ldr x0,[x21,#0xc0]` reads `cpu_reset_handler`.
- `0x71384b4 cbz x0,spin`; `0x71384b8..0x71384c4` compares against the
  physical address corresponding to the first fixed handler
  (`0xfffffff00713c000` link VA + physical slide); `0x71384c8..0x71384d4`
  compares against the second (`0xfffffff00713c00c` link VA + slide);
  mismatch branches to `0x71384e4 b .`.
- `0x71384d8 ldr x13,[x21,#0x30]`; `0x71384dc msr tpidr_el1,x13`;
  `0x71384e0 blr x0`; `0x71384e4 b .` (null/bad-handler spin).

**Correction to earlier reports:** the 16-byte-per-CPU `CpuDataEntries`
array is at VA `0xfffffff0077d0e18` in section `__common`
(`0xfffffff0077b4000..0xfffffff0077f20db`, Ghidra permissions `rw-`), **not**
read-only `__DATA_CONST`. **[B]** XNU source likewise declares
`CpuDataEntries[MAX_CPUS]` as writable global data and assigns it at CPU
registration **[S]**. Only the pointer to the array (`ResetHandlerData+8`)
and the `ResetHandlerData` struct itself are protected `__const`.
Consequences:

- Attacker ROP can rewrite a `CpuDataEntries[cpu].cpu_data_paddr` entry to
  point at a fake physical `cpu_data` buffer in wired DRAM.
- Required checks on the fake buffer are only: `[fake+0x1d0]` (low byte)
  equals `MPIDR_EL1 & 0xff`, and `[fake+0xc0]` equals one of the two fixed
  physical handler addresses. The values are data; the branch target
  `x0` is still one of exactly two protected stubs.
- Everything else read from fake `cpu_data` is data: `[+0x30]` TPIDR value and
  later the stack pointers/`TPIDRRO` fields in common start. It cannot choose
  a pre-lock PC.

This writable pointer is a genuine overlooked data source, but it does not
create a pre-enforcement control transfer.

### 1.3 Fixed handler stubs and common start inputs **[B]**

Validated handler stubs:

- `0x713c000..0x713c008`: `adrp x30,...; add x30,#0x84c` fixes the
  continuation to `0xfffffff00727584c` (`arm_init_idle_cpu`), then
  `b 0x713c018`.
- `0x713c00c..0x713c014`: same for `0xfffffff007275638`
  (`arm_init_cpu`), then `b 0x713c018`.

Neither stub reads stack or writable data.

Common start (`0x713c018..0x713c073`, plus `0x713c2bc..0x713c487`):

- `0x713c024 bl 0x713c4c4` (VBAR thunk) with `x0` = ADRP target
  `0xfffffff007139000` (`LowExceptionVectorBase`). The thunk validates the
  exact pinst `msr vbar_el1,x0; ret` bytes from `0xfffffff007770008` and
  branches there.
- `0x713c02c..0x713c03c` loads from protected RO `x20=0xfffffff0070e3b80`:
  `x22=[+8]` (virtBase), `x23=[+0x10]` (physBase), `x24=[+0x18]`,
  `x26=[+0x2d0]`; `x25=ADRP 0xfffffff0070e4000` (bootstrap page tables).
  These cells are in `__const` r-- and inside the locked KTRR/AMCC image
  (populated once before lockdown by boot initialization
  `FUN_fffffff00727467c`, which executes
  `_memcpy(&DAT_fffffff0070e3b80,param_1,0x2e0)`); the reset path does not
  re-run that initialization.
- Writable reads from `x21` (real or fake):
  - `0x713c040 ldr x0,[x21,#0]` -> `0x713c044 msr tpidrro_el0,x0`;
  - `0x713c048 ldr x0,[x21,#0x28]` -> `0x713c050` SPSel thunk, `0x713c058 mov sp,x0`
    (SP_EL1);
  - `0x713c05c ldr x0,[x21,#0x18]` -> `0x713c060 msr spsel,#0`,
    `0x713c064 mov sp,x0` (SP_EL0).
  No memory access uses either SP before `SCTLR_EL1.M` is written.
- `0x713c068 add x30,x30,x22`; `0x713c06c sub x30,x30,x23`; `x30` becomes
  the high-VA continuation. `x22/x23` are RO; thus `x30` is fixed.
- `0x713c2bc..0x713c340`: TCR from RO `[0x70e3b30]` = `0x226519a519`; TTBR0
  via direct in-range writer `0x713caac..0x713cabc` (`orr x0,x0,#1<<48;
  dsb ish; msr ttbr0_el1,x0; isb; ret` at `0x713cab4`) with `x25` low bits;
  TTBR1 via pinst thunk with `x25+0x4000`, and again from RO
  `[0x70e39c8]` at `0x713c364..0x713c374` when `x21!=0`; MAIR immediate at
  `0x713c340`.
- `0x713c37c..0x713c3a4`: build `x0=0xffffffc000000000` and set VBAR via
  the pinst guard thunk.
- `0x713c3ac..0x713c3c4`: build `x0=0x000000003454593d` and call the pinst
  SCTLR guard thunk `0x713c514` (validates 8 bytes at
  `0xfffffff007770018` = `msr sctlr_el1,x0; ret`, then `b 0x7770018`).
- `0x713c3c8 msr spsel,#0`; `0x713c3cc mov x30,x1`; `isb`; compare
  readback `x0` with `0x3454593d`; mismatch spins at `0x713c3e8`.
- All setup system-register values are immediates or protected RO cells;
  the only writable inputs reaching this code are the `cpu_data` stack/
  TPIDR values and the fake data-pointer selection.

### 1.4 The MMU-enable fault and the fixed continuation **[B][M]**

The pinst SCTLR stub executes with the MMU off, writes `M=1`, then the next
fetch (`__pinst+0x1c`, the `ret`) is an EL1 fetch outside KTRR with the MMU
on. The expected instruction abort is recognized by
`check_ktrr_sctlr_trap` (`0x7131424..0x7131468`):
`(ESR & ~0x3f) == 0x86000000`, `ELR == physical(__LAST+0x1c)` computed using
RO `x22/x23`; it sets `ELR_EL1=x30` and `eret`s. This is the same KTRR fetch
rule as the measured gateway `ESR=0x8600000f` **[M]**.

After the handler returns to the physical V=P address of `0x713c3c8`, the
path is fixed:

```
0x713c3c8 msr spsel,#0
0x713c3cc mov x30,x1                 ; high-VA continuation, saved by 0x713c3bc
0x713c3d0 isb
0x713c3d4..3e0 build 0x3454593d in x1
0x713c3e4 cmp x0,x1 ; b.ne 0x713c3e8
... fixed system-register setup (CPACR=0x300000, TPIDR_EL1=0, MIDR/errata)
0x713c464 cbnz x21,0x713c474
0x713c474..484 x0 = 0x713c488 + x22 - x23 ; br x0
0x713c488 mov x19,x30
0x713c48c mov x0,x21
0x713c490 bl  0xfffffff007275890     ; phystokv_8entry: range-table translation
0x713c494 mov x30,x19
0x713c498 ret                        ; -> 0x727584c or 0x7275638 with x0=VA(x21)
```

`phystokv_8entry` (`0x7275890..0x7275a38`) is a pure arithmetic range-table
lookup over RO globals (`0x7104120..` and `0x70e3e98/ea0`), no indirect
branch. Its output is the `cpu_data_t *` passed to `arm_init_idle_cpu` /
`arm_init_cpu`.

### 1.5 What fake `cpu_data` can actually control **[B]**

With a fake `x21` pointer (hence a fake `[x21+0x30]` thread pointer), the
fixed C continuations expose writable-data-driven calls and returns, all
**after** MMU-on/KTRR:

- `arm_init_idle_cpu` (`0x727584c`):
  - `0x727584c stp x29,x30,[sp,#-0x10]!` uses `SP_EL0` loaded from fake
    `[x21+0x18]` (post-enforcement writable stack);
  - `0x7275858 ldr x0,[x0,#0x30]`; `0x727585c bl 0x713c9b8`.
- `FUN_fffffff00713c9b8` (`0x713c9b8..0x713c9dc`): writes `TPIDR_EL1=x0`,
  then `ldr x1,[x0,#0x530]; str x0,[x1,#0x30]` (a writable-data-directed
  write), reads `[x0+0x4c8]` into `TPIDRRO_EL0`, zeros `TPIDR_EL0`, `ret`.
  No indirect branch.
- `FUN_fffffff0072725e8` (`0x72725e8..0x7272690`, reached from idle init):
  contains `ldr x8,[x19,#0xa0]` and `blr x8` at `0x727264c` (with
  `x0=[x19+0x40]`, `w1=0`, `x2=sp+8`), where `x19` is the cpu_data pointer
  obtained through `TPIDR_EL1+0x530`. The target fetch is still an EL1
  fetch subject to KTRR; a DRAM or pinst target faults like the gateway.
  It later `bl 0x713c920` (`Idle_load_context`), whose saved X30/SP load
  likewise gives protected-text PCs only.
- `arm_init_cpu` (`0x7275638`): uses fake data fields, calls fixed functions,
  including direct in-range `0x713caac` TTBR0 writer at `0x72756a8`; loads
  `[TPIDR_EL1+0x530]+...` and writes config fields. No `msr sctlr_el1`,
  `ttbr1_el1`, or `vbar_el1` is reachable from it.

This is useful confirmation that ROP/control-flow expressiveness does not
change the fetch verdict: attacker-selected PC lands only in protected text;
attacker-selected data calls go to protected text or fault at the KTRR check.

---

## 2. Exception entry and exception return

### 2.1 Per-CPU vector dispatch has an unvalidated writable pointer chain **[B]**

`ExceptionVectorsBase` is at `0xfffffff007130000` (16 KiB aligned). The
alternate EL1 mapping installed at `0xffffffc000000000` maps this page
(inside the KTRR range) and is installed into VBAR at `0x713c3a4`.

Slots 0–7 (EL1 vectors; `0x7130000 + slot*0x80`) execute only:

```
mrs  x18, tpidr_el1                  ; 0x7130000 (slot 0)
ldr  x18, [x18, #0x530]              ; ACT_CPUDATAP
ldr  x18, [x18, #0xb8]               ; cpu_exc_vectors
ldr  x18, [x18, #slot*8]             ; handler table entry
br   x18                             ; 0x7130010 for slot 0
```

Slots 8–11 (EL0 vectors; `0x7130400/480/500/580`) first execute the
kernel-mapping switch:
`mrs x18,ttbr0_el1; orr x18,x18,#0x1000000000000; msr ttbr0_el1,x18`
(`0x7130400..0x7130408`, repeated at `0x7130480/500/580`) and
`msr tcr_el1, x18` after building constant `0x22651aa519` (e.g.
`0x713041c`), then the same `TPIDR_EL1 -> cpu_data+0xb8 -> table -> br x18`
chain. No validation of any pointer or handler entry occurs.

Sources of the chain:

- `TPIDR_EL1` after reset is loaded by `0x71384d8/0x71384dc` from
  **writable** `[x21+0x30]`.
- `[TPIDR_EL1+0x530]` is `thread.machine.CpuDatap` (writable heap/thread).
- `[cpu_data+0xb8]` is `cpu_exc_vectors` (writable `__percpu`/CPU data);
  `cpu.c` sets it to `&exc_vectors_table` at boot **[S]**, but it is not
  immutable.
- The handler table entries are ordinary writable memory.

So an attacker who can write CPU data (already true for the proven ROP) can
redirect the **first exception taken after enabling the MMU** (the expected
pinst-`ret` fault) to any in-range protected-text PC, or to a DRAM/pinst
address. For an in-range PC this is equivalent to the existing ROP; for
DRAM/pinst the fetch is denied by KTRR exactly as measured. It does not
change any system register before the branch.

Timing constraint: before the `SCTLR` write, the only VBAR values are the
low spin vector (`LowExceptionVectorBase = 0x7139000`, every vector is
`b .`) and, during the tiny `0x713c3a4..0x713c3c4` interval, the high
`0xffffffc000000000` alias while translation is still off. The path between
those writes has no attacker-controlled memory access or synchronous fault
source (`bl` to fixed pinst thunks, immediate-build, `msr`, `SCTLR` thunk);
DAIF is masked since `0x7138404`. Thus there is no software data path to
enter the writable handler-table dispatch while MMU-off/KTRR-enforcement is
suspended. Once the fault at the pinst `ret` occurs, `M=1` and KTRR is
enforcing.

### 2.2 `check_ktrr_sctlr_trap` consumes writable SP_EL0 as a stack **[B]**

The normal sync-EL1 SP0 vector (slot 0) dispatches to
`0xfffffff007131424`. Its first instructions are:

```
0x7131424 sub sp,sp,#0x350
0x7131428 stp x0,x1,[sp,#0x8]     ; x0=SCTLR value, x1=high continuation
0x713142c..0x7131454 ESR/ELR check
0x7131458 ldp x0,x1,[sp,#0x8]
0x713145c add sp,sp,#0x350
0x7131460 b.ne generic
0x7131464 msr elr_el1,x30
0x7131468 eret
```

At the pinst-fault entry, `SP_EL0` is the value loaded in common start from
writable `[x21+0x18]` (`0x713c05c..0x713c064`). Thus:

- The handler writes two attacker-visible values to an attacker-chosen
  virtual stack address before the `ldp` restores them.
- A concurrent CPU (or a weird alias/device mapping) could alter the saved
  `x1` between `stp` and `ldp`, changing restored `x1`; after return to
  `0x713c3c8`, `0x713c3cc mov x30,x1` loads that value into `x30`, and
  `arm_init_*` eventually executes `ret` through it (or `0x713c488` uses it
  as saved `x19`).
- This is still **after** KTRR has already caused the fault and with the MMU
  on. The resulting PC is subject to the same EL1 fetch check; an in-range
  gadget is already available to the saved-context ROP, and out-of-range
  targets are denied.

This is a legitimate writable-stack/continuation observation, but not a
pre-enforcement control point. A real race or mapping quirk would require a
separate hardware/translation result to become useful; the normal
write-then-read coherent DRAM case leaves `x1` unchanged.

### 2.3 Exception return writes no SCTLR/TTBR1/VBAR **[B]**

Exception-return helper `0x71318e0..0x71319f8`:

- Reads `SPSR` low word from `[sp+0x110]`, chooses alternate exception-vector
  alias branch for EL0 return, restores frame GP/FP registers, `ELR`, `SPSR`,
  `SP`.
- For an EL0-return path only (`tbnz w18,#2` false at `0x71319d0`), writes
  `TCR_EL1 = 0x22651aa519` at `0x71319e4`, clears TTBR0 ASID bit at
  `0x71319ec`, and `msr ttbr0_el1` at `0x71319f0`; then `eret`
  (`0x71319f8`).
- For an EL1-return path it skips those writes and directly `eret`s.

These are immediate/translation-state writes (lane 07 scope), not
`SCTLR_EL1.M` or KTRR changes. An EL0 return cannot execute m1n1's
privileged setup; returning to EL1 re-enters the same fetch check.

---

## 3. Whole-image scan reconciliation and exact callers

I performed a read-only Ghidra scan of the entire mapped image
`0xfffffff00564c000..0xfffffff007d0c000` at 4-byte aligned words (all
valid instruction alignments): 9,804 initialized 4 KiB chunks; the 116 gaps
are all uninitialized BSS (`__common`/`__DATA`/`__bss` addresses
`>=0xfffffff0077b4000`), outside the KTRR executable range and unable to
contain pre-existing protected instructions. The scan found:

| Register/op | Count | Addresses (all `0xfffffff007...`) |
|---|---:|---|
| `MSR SCTLR_EL1, Xt` | 1 | `0x7770018` (`__pinst`; masked Rt) |
| `MRS SCTLR_EL1` | 0 | — |
| `MSR TTBR1_EL1, Xt` | 1 | `0x7770000` (`__pinst`) |
| `MSR VBAR_EL1, Xt` | 1 | `0x7770008` (`__pinst`) |
| `MSR TTBR0_EL1, Xt` | 6 | EL0 vectors `0x7130408/488/508/588`; exception return `0x71319f0`; direct gadget `0x713cab4` |
| `MSR TCR_EL1, Xt` | 6 | EL0 vectors `0x713041c/49c/51c/59c`; exception return `0x71319e4`; `__pinst` `0x7770010` |
| `ERET` | 2 | `0x7131468`, `0x71319f8` |
| SMC/HVC `#0` | 0 | — |
| KTRR `C2_2/C2_3/C2_4` writes | 2 each | reset vector `0x713845c/460/468`; boot lockdown `0x7271ee0/e4/ec` |

This agrees with the prior protected-ROP census on the decisive writers:
the only SCTLR/TTBR1/VBAR writers in the exact image are the three
`__pinst` instructions. Pinst is outside KTRR (`ctrr_end` is one 16 KiB page
below `__LAST`, confirmed live by mode 63 **[M]**) and is remapped RNX /
AMCC-protected at runtime.

Exact callers of the pinst writer thunks **[B]**:

- `0x713c49c` (TTBR1, pinst `+0`): called from common start `0x713c2f4` and
  `0x713c374`; also wrapper `0x713ca94` (called from boot
  `FUN_7276d0c`/`0x7277a14`).
- `0x713c4c4` (VBAR, pinst `+8`): common start `0x713c024`, `0x713c3a4`;
  cold boot `0x713c090`; wrapper `0x713cacc` (boot `0x7276b04`).
- `0x713c4ec` (TCR, pinst `+0x10`): common start `0x713c2d0`; wrapper
  `0x713cad0`.
- `0x713c514` (SCTLR, pinst `+0x18`): common start `0x713c3c4` only.
- `0x713c53c` (SPSel, pinst `+0x20`): common start `0x713c050`, `0x713c3c0`;
  cold boot `0x713c0f0`; wrapper `0x713ced0`.
- `0x713c564`/`0x713c58c` (`c2_0`/`c2_1`, pinst `+0x28/+0x30`): reset
  vector `0x713842c/0x7138418`; cold boot `0x713c0c0/0x713c0ac`.
- `0x713c5b4` (`c2_6`, pinst `+0x38`): no call site (only data table).

Each thunk loads the live 8 bytes from the pinst target address, compares
against an exact expected instruction pair (`0xd5181000d65f03c0` for SCTLR,
etc.), spins on mismatch, and tail-branches into `__LAST.__pinst`. The guard
prevents changing the target bytes before invocation but does nothing about
the KTRR physical-fetch prohibition once `M=1`: every post-lock invocation
of these thunks (including SCTLR and TTBR1/VBAR) faults at the first pinst
fetch, as the boot SCTLR fault itself demonstrates.

`MSR S3_0_C15_C4_0`/custom boot registers in common start are fixed
read-modify-write sequences on system registers, not memory or branch
inputs. No instruction in protected text writes SCTLR/TTBR1/VBAR.

---

## 4. Why existing protected instructions cannot realize the transition

1. **No `SCTLR_EL1` writer inside KTRR.** Only `0x7770018` exists; with
   `M=1` its page is outside the KTRR execute range (and RNX at the leaf),
   so a protected-code branch to it faults before `msr sctlr_el1`. No
   `MRS SCTLR` exists for an oracle. There is no way to clear `SCTLR.M`
   from protected text.
2. **No `TTBR1_EL1` or `VBAR_EL1` writer inside KTRR.** Only `0x7770000`
   and `0x7770008`; same fetch denial. TTBR0/TCR writes available in
   protected text change translation tables/regime only; they cannot
   bypass the physical KTRR comparator (lane 07's scope; measured gateway
   already used a fresh custom TTBR0 root and executable leaf).
3. **KTRR bound/lock writes inside protected text do not supply a writable
   input after boot.** Reset vector `0x713845c/460/468` and boot lockdown
   `0x7271ee0/e4/ec` read `ctrr_begin/end` from RO `__const` `0x70e3b20/28`.
   A ROP jump into those instruction sequences with arbitrary registers is
   a protection-register write (not memory protection bypass), and the
   lock is one-way until core reset per existing public/device evidence;
   the reset path re-locks before reading any writable per-CPU pointer.
   Lane 05 owns lock semantics; this lane found no writable continuation
   around it.
4. **No monitor/EL3 or EL2 escape.** Scan shows zero SMC/HVC; A7–A11 have
   no EL2 per project facts. Only `ERET` sites are `0x7131468` and
   `0x71319f8`, both returning to EL0/EL1 without changing SCTLR.
5. **Initial m1n1 entry vs sustained Linux.** Even a hypothetical separate
   pre-lock redirect to m1n1 with `M=0` would run only until m1n1's
   `mmu_init`/`mmu_init_warm` enables `SCTLR.M=1`. m1n1/Linux code in
   ordinary DRAM has an out-of-range PA, so the next EL1 fetch faults with
   `ESR 0x8600000f` exactly like the measured private-leaf gateway. Linux
   requires the MMU on; keeping `M=0` or executing at EL0 is not sustained
   native Linux. Mode 63 measured the entire CPU-executable range inside
   the AMCC read-only range with zero writable boundary page **[M]**, so
   there is no writable in-range code page to receive m1n1/Linux.

---

## 5. Incomplete mechanisms considered (not promoted)

These are the only distinct control/data-flow observations I found that
were not fully explicit in earlier notes. None is a complete chain.

1. **Writable `CpuDataEntries` → fake `cpu_data` → exception-handler-table
   redirection.** Strongest property: bypasses the reset handler validation
   for the **next** exception via the unvalidated TPIDR chain, and lets
   attacker choose the CPU-data pointer passed to `arm_init_*` and the
   post-lock stack/thread/context fields. Falsifier to completeness: the
   redirected branch is an EL1 fetch; every out-of-range target (m1n1,
   `__pinst`, any staged DRAM) fails KTRR; in-range targets are already
   available to ROP and none write SCTLR/TTBR1/VBAR. Requires an independent
   in-range SCTLR writer or KTRR bypass to become complete.
2. **Writable `SP_EL0` stack in `check_ktrr_sctlr_trap` / C continuations.**
   The handler's `stp x0,x1; ...; ldp x0,x1` and `mov x30,x1` allow a
   race/alias to control a continuation PC after the MMU-enable fault.
   Strongest objection: it occurs after KTRR enforcement has already fired
   and the restored PC is still checked; no hardware alias or concurrent
   writer is demonstrated in the retained evidence. It cannot affect the
   SCTLR value, lock state, or fetch permission.
3. **EL0 exception-return / alternate vector handling.** `ERET` to EL0 is
   allowed to fetch DRAM, and EL0 vectors write TCR/TTBR0 to switch regimes.
   Strongest objection: m1n1's first privileged operation (`msr spsel`, MMU
   setup) traps; returning to EL1 re-enters KTRR; EL0 cannot write SCTLR/
   TTBR1/VBAR or memory-mapped system registers it does not have. No native
   EL1 Linux path.

No public or exact-binary instruction sequence was found that combines
these with a translation/execute bypass.

---

## 6. Strongest objections, uncertainty, and limits

- **Static versus measured:** The control-flow paths above are **[B]**;
  the KTRR execute denial and no-writable-in-range geometry are **[M]** from
  prior flights/mode 63, not re-measured here. The conclusion depends on
  the established fact that KTRR applies to every EL1 fetch outside the
  locked range once `SCTLR.M=1`, including exception-vector targets. Lane 07
  records the one unmeasured translation-regime corner (TTBR1/global/TLB
  fill), which is outside this lane and remains low-probability, not a
  complete-chain result.
- **Writable stack race/alias:** The handler's writable `SP_EL0` is real,
  but no retained evidence shows a non-coherent alias, MMIO write-discard
  window, or concurrent-writer primitive with the required timing. Even if
  one existed, it only redirects a post-enforcement protected-text PC unless
  it also beats KTRR.
- **Hardware/debug asynchronous event before SCTLR:** The reset path masks
  DAIF and has no software-triggerable fault before SCTLR. A hardware debug
  event in the MMU-off window is lane 03/04 scope and was not tested here;
  if it existed it would still need the separate final-fetch resolution for
  sustained Linux.
- **Scan completeness:** The 116 uninitialized BSS chunk gaps are all at or
  above `0x77b4000` (outside the ctrr range and not pre-existing code). The
  scan covers all 4-byte-aligned encodings in initialized image sections;
  it does not speculate about unaligned/generated/AArch32-EL1 decode, which
  have no evidence of a useful writer and would not change the physical
  fetch check without a new mechanism.
- **Source provenance:** XNU 8796 files are supporting semantics for
  structure/ASID comments; only the exact Ghidra reads are binary evidence.

## 7. Smallest decisive test specification (no device action)

No device flight is justified from this lane. The static/measured negative
is complete within the exact build; the smallest reopening condition is a
**read-only or static artifact check**, not a payload:

- On any candidate build or new kext set, repeat the exhaustive aligned scan
  for `MSR SCTLR_EL1/TTBR1_EL1/VBAR_EL1` plus all KTRR `C2_2/3/4` writers
  and verify all hits remain outside the locked `[ctrr_begin,ctrr_end]` and
  that no writable page lies inside that range.
- If a control-flow-only probe is still desired, the minimal fail-safe
  discriminator is: using the already-proven saved-context ROP, point one
  writable `cpu_data` field at a wired DRAM fake-thread/handler-table
  object, observe the deterministic SCTLR pinst-`ret` fault, and either
  (a) set handler entry 0 to the already-in-range `check_ktrr_sctlr_trap`
  continuation (no change), or (b) set it to a staged DRAM/`__pinst` target
  and verify the expected EL1 permission fault (`ESR & ~0x3f = 0x86000000`,
  permission level 3). Any unexpected execution of (b) would be a new
  hardware result requiring lane 01/05/07 review; an expected fault confirms
  only what the existing model predicts. This is not a complete-chain test.

## Result for orchestrator

Grounded negative, 0 complete chains. Exact 18A8395 code has no in-range
SCTLR/TTBR1/VBAR writer (whole-image scan reconciled; only `__pinst`
`0x7770000/8/18`); reset relocks KTRR before any writable handler/pointer
and validates the handler to two fixed stubs. Two new writable control-data
surfaces do exist — `CpuDataEntries` is writable `__common` so fake
`cpu_data` can reach post-lock callbacks/stack/context, and exception entry
dispatches through an unvalidated `TPIDR_EL1 -> +0x530 -> cpu_data+0xb8`
table; the SCTLR-trap handler also uses writable SP_EL0 as stack. All such
PC targets execute with MMU on and are filtered by KTRR; in-range targets
only duplicate existing ROP ability, and no protected instruction modifies
SCTLR/TTBR1/VBAR or provides a writable-in-range code page. Initial m1n1
entry is not established and, even if handed over by another lane, cannot
sustain Linux MMU-on execution without a KTRR/AMCC or translation-regime
mechanism outside this lane.
