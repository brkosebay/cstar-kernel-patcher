# A10 CPU1 saved-context ROP after KTRR relock (iOS 14.1 D101)

Date: 2026-12-11

Scope: exact iOS 14.1 (`18A8395`) D101 kernelcache. This note asks whether
data prepared before a core reset can take control after the immutable reset
code has relocked KTRR. It separates observations from inferences and leaves
device testing to a later, explicitly authorized flight.

Kernel addresses below are unslid Ghidra virtual addresses. Runtime kernel
virtual addresses need the kernel slide. Physical addresses must be resolved
from the live `CpuDataEntries`/page tables; this note does not guess them.

## Result

There is no pre-KTRR stack pivot in the reset vector. The two calls before the
lock are leaf thunks and never touch SP or memory.

There is, however, a concrete post-lock PC-and-SP load on the idle-resume path:
`Idle_load_context` loads X30 and SP from the current thread's saved kernel
context and returns. CPU1 is the practical target because CPU0 can modify
CPU1's saved context after CPU1 has finished saving it and entered a
power-gated idle state. This is a credible protected-text ROP entry, but it is
not by itself a complete jump to m1n1: the executable KTRR range contains no
`MSR SCTLR_EL1` or `MSR TTBR1_EL1`, and aliasing `__LAST.__pinst` does not evade
a physical-address execute check.

## Evidence labels

- **Observed**: instruction or data-flow fact from the exact D101 binary, or a
  behavior already measured in the existing A10 work.
- **Inferred**: conclusion that follows from the observed instructions but has
  not yet been exercised in this exact corruption experiment.
- **Unknown**: requires a live discriminator or additional hardware evidence.

## 1. Exact reset ordering

### Observed

The immutable reset path begins at `0xfffffff007138400`:

| Address | Operation |
|---|---|
| `0xfffffff007138400` | unlock OS debug (`MSR OSLAR_EL1, XZR`) |
| `0xfffffff007138404` | mask all exceptions (`MSR DAIFSet, #0xf`) |
| `0xfffffff007138418` | call `0xfffffff00713c58c` for the first permission register |
| `0xfffffff00713842c` | call `0xfffffff00713c564` for the second permission register |
| `0xfffffff007138434` | read `lockdown_done` at `0xfffffff0077d0e98` |
| `0xfffffff007138438` | spin while `lockdown_done == 0` |
| `0xfffffff00713845c` | write KTRR lower bound |
| `0xfffffff007138460` | write KTRR upper bound |
| `0xfffffff007138468` | write KTRR lock = 1 |
| `0xfffffff00713847c` | load physical `CpuDataEntries` pointer |
| `0xfffffff007138484` | load a physical `cpu_data` pointer |
| `0xfffffff00713848c` | read `cpu_data+0x1d0` physical CPU ID |
| `0xfffffff0071384b0` | read `cpu_data+0xc0` reset handler |
| `0xfffffff0071384b8..d4` | accept only `resume_idle_cpu` or `start_cpu` |
| `0xfffffff0071384d8` | read `cpu_data+0x30` active thread |
| `0xfffffff0071384dc` | write that thread to `TPIDR_EL1` |
| `0xfffffff0071384e0` | branch to the accepted handler |

The two pre-lock calls do not use a stack:

- `0xfffffff00713c58c` verifies an eight-byte instruction pair and tail-branches
  to `0xfffffff007770030` (`MSR permission-register, X0; RET`).
- `0xfffffff00713c564` verifies an eight-byte instruction pair and tail-branches
  to `0xfffffff007770028` (`MSR permission-register, X0; RET`).

Neither thunk has an SP read/write or an LR spill. The BL return address exists
only in X30 until the `RET` in `__LAST.__pinst` consumes it.

### Inferred

A retained or preseeded reset-time stack cannot affect either pre-lock call.
There is no pre-lock ROP pivot from memory alone, and whether hardware resets SP
or leaves an old value is immaterial to this path.

`lockdown_done == 0` is still a valuable timing point: a halted core at
`0xfffffff007138438` is known to be after the permission-register writes and
before all three KTRR writes. It is not a data-only steering point because the
loop consumes no attacker-controlled PC, LR, SP, context, or function pointer.

### Unknown

Whether a separate debug mechanism can write DLR/PC, or execute one instruction,
while the core is parked at `0xfffffff007138438`. One such operation would be
enough to turn the park into a pre-lock takeover. A memory write or a general
register write alone is not enough on the observed path.

## 2. First writable state consumed after the lock

### Observed

Both accepted handlers enter the common start code at
`0xfffffff00713c018`. It consumes these retained `cpu_data` fields:

- `cpu_data+0x28` becomes SP_EL1 at `0xfffffff00713c048..58`.
- `cpu_data+0x18` becomes SP_EL0 at `0xfffffff00713c05c..64`.
- `cpu_data+0x30` was already loaded into TPIDR_EL1 by the reset vector.

The table used by the reset code is the 16-byte-per-CPU `CpuDataEntries` array
at unslid VA `0xfffffff0077d0e18`. Its entries contain physical and virtual
`cpu_data` pointers; the reset code uses the physical one because the MMU is
off. `ResetHandlerData` at `0xfffffff0070e3b80` contains the physical pointer
to that array.

The common start code then installs TCR, TTBR0, TTBR1, MAIR, VBAR, and SCTLR and
turns the MMU on. The accepted handler fixes LR before entering C:

- idle resume: `0xfffffff00713c000` fixes LR to
  `0xfffffff00727584c` (`arm_init_idle_cpu` entry);
- cold secondary start: `0xfffffff00713c00c` fixes LR to
  `0xfffffff007275638` (`arm_init_cpu` entry).

The first instruction at `0xfffffff00727584c` is
`STP X29, X30, [SP, #-0x10]!`. The cold entry at
`0xfffffff007275638` subtracts 0x30 from SP and then stores X29/X30 at
`[SP+0x20]`.

### Inferred

The two stack pointers are controllable inputs, but they are not an immediate
classic ROP pivot. Both C entries overwrite their saved-LR slot before a
corresponding epilogue could read it. The idle function is also a noreturn path.
Pre-populating the stack with a desired first return address therefore does not
make the first function return to it.

### Unknown

Whether an exotic write-suppressed stack mapping could preserve preseeded
contents while allowing later reads. No suitable mapping is currently known,
and inducing an ordinary write fault merely enters the exception path.

## 3. Concrete idle saved-context PC/SP load

### Observed

The idle resume C entry calls the idle-exit path and reaches
`Idle_load_context`:

1. `0xfffffff00727584c` starts `arm_init_idle_cpu`.
2. `0xfffffff007275858` loads the active-thread pointer from the retained boot
   argument and `0xfffffff00713c9b8` restores TPIDR_EL1/current-thread state.
3. `0xfffffff00727588c` calls `0xfffffff0072725e8` (`cpu_idle_exit(true)`).
4. `0xfffffff007272690` branches to `0xfffffff00713c920`
   (`Idle_load_context`).

`Idle_load_context`, `0xfffffff00713c920..9b4`, performs this data flow:

```text
thread = TPIDR_EL1
ctx    = *(thread + 0x4d8)
x19..x29 = ctx fields
x30      = *(ctx + 0x68)
sp       = *(ctx + 0x70)
ret                         // 0xfffffff00713c9b4
```

This is a direct writable PC and SP consumption after KTRR has been locked and
after the MMU has been enabled. It does not depend on corrupting a C prologue's
saved LR.

The idle-entry source path saves the current thread kernel context before idle,
sets `cpu_data->cpu_active_thread = current_thread()`, installs
`resume_idle_cpu` as the reset handler, cleans `cpu_data`, and enters platform
idle/power gating. Thus the relevant retained objects are:

```text
cpu_data_va = CpuDataEntries[cpu].cpu_data_vaddr
thread_va   = *(cpu_data_va + 0x30)
ctx_va      = *(thread_va + 0x4d8)
controlled PC field = ctx_va + 0x68
controlled SP field = ctx_va + 0x70
```

The corresponding physical locations for a test are exactly:

```text
PC field PA = kvtophys(ctx_va) + 0x68
SP field PA = kvtophys(ctx_va) + 0x70
```

The values must be cleaned to the point of coherency before CPU1 is restarted.

### Inferred

CPU1 is materially easier than CPU0. CPU0 can wait until CPU1 has completed its
idle-context save and is power-gated, then change CPU1's saved X30/SP without a
race from the target CPU. On CPU0, the same core would overwrite its context
immediately before sleeping, so a pre-sleep write is not stable.

This applies to a CPU1 idle power-gate/resume using `resume_idle_cpu`. A normal
hotplug/offline restart uses the cold `start_cpu` handler and does not traverse
this saved-context return.

### Unknown

- The most reliable software-visible indication that D101 CPU1 has completed
  its context save and crossed into the power-gated idle state.
- Whether the currently tested sleep mechanism actually power-gates CPU1 on
  every attempt or sometimes returns from a shallow WFI without reset.
- Whether any integrity mechanism outside KTRR authenticates or rewrites this
  context on this exact build. A10 has no pointer authentication, and none is
  visible in the observed restore sequence.

## 4. Finite, self-restoring discriminator

No device action was performed while writing this note. The earlier proposed
`RET` self-loop is unnecessary and inferior: it leaves CPU1 parked and needs an
external halt to recover. The exact binary contains a finite chain that writes
one cookie, restores both modified context words, and resumes the original
saved LR/SP through the normal context loader.

### Observed: exact protected-text gadgets

All addresses below are unslid. Add the live kernel slide to each code address.
The instruction order and bytes were read back from the D101 `18A8395` Ghidra
program, not inferred from a cross-build gadget list.

`G_POP = 0xfffffff0075b14e8`:

```text
fffffff0075b14e8  fd 7b 42 a9  ldp x29,x30,[sp,#0x20]
fffffff0075b14ec  f4 4f 41 a9  ldp x20,x19,[sp,#0x10]
fffffff0075b14f0  f6 57 c3 a8  ldp x22,x21,[sp],#0x30
fffffff0075b14f4  c0 03 5f d6  ret
```

`G_STORE_POP = 0xfffffff0075b14e4`:

```text
fffffff0075b14e4  93 02 00 f9  str x19,[x20]
fffffff0075b14e8  fd 7b 42 a9  ldp x29,x30,[sp,#0x20]
fffffff0075b14ec  f4 4f 41 a9  ldp x20,x19,[sp,#0x10]
fffffff0075b14f0  f6 57 c3 a8  ldp x22,x21,[sp],#0x30
fffffff0075b14f4  c0 03 5f d6  ret
```

`G_DMB_POP = 0xfffffff007183c60`:

```text
fffffff007183c60  bf 3b 03 d5  dmb ish
fffffff007183c64  fd 7b 44 a9  ldp x29,x30,[sp,#0x40]
fffffff007183c68  f4 4f 43 a9  ldp x20,x19,[sp,#0x30]
fffffff007183c6c  f6 57 42 a9  ldp x22,x21,[sp,#0x20]
fffffff007183c70  ff 43 01 91  add sp,sp,#0x50
fffffff007183c74  c0 03 5f d6  ret
```

The normal re-entry is `Idle_load_context = 0xfffffff00713c920`. Ghidra
confirms that it obtains `ctx` again from `TPIDR_EL1`, reloads X19-X29,
X30=`[ctx+0x68]`, SP=`[ctx+0x70]`, D8-D15, and returns at
`0xfffffff00713c9b4`.

None of these gadgets changes DAIF or NZCV. They touch no system register other
than the non-mutating `DMB`. They use only X19-X22, X29, X30, and SP; the second
pass through `Idle_load_context` restores all of those registers from the
original context. X0-X18 are not modified by the gadgets.

### Exact fake-stack image

Define these live values before changing the context:

```text
KSLIDE     = live kernel slide
CTX        = *(TPIDR_EL1_thread + 0x4d8) for the quiesced CPU1 thread
ORIG_LR    = *(u64 *)(CTX + 0x68)
ORIG_SP    = *(u64 *)(CTX + 0x70)
F          = 16-byte-aligned kernel VA of a wired 0x160-byte fake stack
C          = kernel VA of an ordinary wired 8-byte cookie word
COOKIE     = 0x43505531524f5031                 // "CPU1ROP1"
POP        = KSLIDE + 0xfffffff0075b14e8
STORE_POP  = KSLIDE + 0xfffffff0075b14e4
DMB_POP    = KSLIDE + 0xfffffff007183c60
RELOAD     = KSLIDE + 0xfffffff00713c920
```

Initialize the fake stack as follows. Every `zero` entry is a consumed but
unused register value; the padding must merely remain mapped.

| Offset from F | Value | Consumer/effect |
|---:|---:|---|
| `0x000` | zero | `G_POP`: X22 |
| `0x008` | zero | `G_POP`: X21 |
| `0x010` | `CTX+0x68` | `G_POP`: X20, first destination |
| `0x018` | `ORIG_LR` | `G_POP`: X19, first value |
| `0x020` | zero | `G_POP`: X29 |
| `0x028` | `STORE_POP` | `G_POP`: X30 |
| `0x030` | zero | first `G_STORE_POP`: next X22 |
| `0x038` | zero | first `G_STORE_POP`: next X21 |
| `0x040` | `CTX+0x70` | first `G_STORE_POP`: next X20 |
| `0x048` | `ORIG_SP` | first `G_STORE_POP`: next X19 |
| `0x050` | zero | first `G_STORE_POP`: next X29 |
| `0x058` | `STORE_POP` | first `G_STORE_POP`: next X30 |
| `0x060` | zero | second `G_STORE_POP`: next X22 |
| `0x068` | zero | second `G_STORE_POP`: next X21 |
| `0x070` | zero | second `G_STORE_POP`: unused next X20 |
| `0x078` | zero | second `G_STORE_POP`: unused next X19 |
| `0x080` | zero | second `G_STORE_POP`: next X29 |
| `0x088` | `DMB_POP` | second `G_STORE_POP`: next X30 |
| `0x090..0x0af` | padding | first `G_DMB_POP`: unused |
| `0x0b0` | zero | first `G_DMB_POP`: X22 |
| `0x0b8` | zero | first `G_DMB_POP`: X21 |
| `0x0c0` | `C` | first `G_DMB_POP`: X20, cookie destination |
| `0x0c8` | `COOKIE` | first `G_DMB_POP`: X19, cookie value |
| `0x0d0` | zero | first `G_DMB_POP`: X29 |
| `0x0d8` | `STORE_POP` | first `G_DMB_POP`: X30 |
| `0x0e0` | zero | cookie `G_STORE_POP`: next X22 |
| `0x0e8` | zero | cookie `G_STORE_POP`: next X21 |
| `0x0f0` | zero | cookie `G_STORE_POP`: unused next X20 |
| `0x0f8` | zero | cookie `G_STORE_POP`: unused next X19 |
| `0x100` | zero | cookie `G_STORE_POP`: next X29 |
| `0x108` | `DMB_POP` | cookie `G_STORE_POP`: next X30 |
| `0x110..0x12f` | padding | second `G_DMB_POP`: unused |
| `0x130` | zero | second `G_DMB_POP`: X22 |
| `0x138` | zero | second `G_DMB_POP`: X21 |
| `0x140` | zero | second `G_DMB_POP`: X20 |
| `0x148` | zero | second `G_DMB_POP`: X19 |
| `0x150` | zero | second `G_DMB_POP`: X29 |
| `0x158` | `RELOAD` | second `G_DMB_POP`: X30 |

Patch only:

```text
*(u64 *)(CTX + 0x68) = POP
*(u64 *)(CTX + 0x70) = F
```

The resulting finite control flow is:

```text
Idle_load_context
  -> G_POP
  -> G_STORE_POP     // restore CTX+0x68 = ORIG_LR
  -> G_STORE_POP     // restore CTX+0x70 = ORIG_SP
  -> G_DMB_POP       // publish both restorations before the cookie
  -> G_STORE_POP     // *C = COOKIE, the only non-context write
  -> G_DMB_POP       // complete the cookie store before normal resume
  -> Idle_load_context
  -> ORIG_LR with SP = ORIG_SP
```

Thus `CTX+0x68` and `CTX+0x70` are bit-for-bit original before the cookie is
published. The final context-loader pass restores the original callee-saved
integer and FP/SIMD state and resumes the exact original saved LR/SP. There is
no deliberate loop and no external debug dependency.

The exact physical words, once the live virtual objects have been resolved,
are:

```text
context LR field PA = kvtophys(CTX) + 0x68, temporary value = POP
context SP field PA = kvtophys(CTX) + 0x70, temporary value = F
cookie PA           = kvtophys(C),          final value     = COOKIE
```

A static physical address cannot be stated honestly: `CTX`, `F`, and `C` are
live allocations and vary by boot. The chain itself uses their kernel virtual
addresses because it runs after the MMU is on.

### Inferred: why this is self-restoring

The three store invocations have no hidden writes: each starts exactly at the
`STR X19,[X20]` instruction and then executes only loads, an SP increment, and
`RET`. The two barriers provide release/publication ordering: CPU0 should poll
the cookie with an acquire load (or an equivalent `DMB ISHLD`) and treat a
matching cookie as proof that both context fields were restored first.

The chain re-enters the top of `Idle_load_context`, rather than jumping directly
to `ORIG_LR`, because only the former reloads X19-X29, X30, SP, and D8-D15 from
the now-restored context. Re-entry also recomputes its scratch X0-X2 and reloads
X16-X17 in exactly the normal sequence.

### Unknown and hard safety gate

This is safe to implement only after CPU0 has a positive indication that CPU1
has finished saving this exact context and is fully power-gated. There is no
safe two-word patch order while CPU1 might wake: waking after either only LR or
only SP has changed would pair a gadget PC with the wrong stack. Both context
cache lines, the complete fake stack, and the cookie initialization must be
cleaned to PoC before requesting CPU1 wake.

The remaining live unknown is therefore not a gadget or a recovery primitive;
it is the reliable CPU1-quiesced predicate and the live resolution of `CTX`,
`F`, and `C`. If that predicate cannot be established, do not run this
discriminator. If it can, the test is finite and self-restoring without an
external halt.

## 5. Protected-register endpoint audit

### Observed

A full scan of executable `__TEXT_EXEC` in this exact kernel found:

- no `MSR SCTLR_EL1`;
- no `MSR TTBR1_EL1`;
- executable TTBR0 writer at `0xfffffff00713caac`, with the raw
  `MSR TTBR0_EL1, X0; ISB; RET` beginning at `0xfffffff00713cab4`;
- executable TCR writers, including `0xfffffff0071319e4` in the exception
  restore path;
- a complete exception-context `ERET` restore at
  `0xfffffff007131910..19f8`.

The only TTBR1/SCTLR writers are in `__LAST.__pinst`:

| Address | Instruction pair |
|---|---|
| `0xfffffff007770000` | `MSR TTBR1_EL1, X0; RET` |
| `0xfffffff007770018` | `MSR SCTLR_EL1, X0; RET` |

These are executable while the MMU is off during reset but are intentionally
outside the KTRR executable physical range once the MMU is on.

The previously cited `0xfffffff007194a24` is not a TTBR0 gadget in this build;
it is an `ADD` inside the idle code. The exact clean TTBR0 helper is
`0xfffffff00713caac`/`0xfffffff00713cab4`.

### Inferred

Protected-text ROP can mask interrupts, pivot stacks, load registers, invoke
many JOP/COP dispatchers, modify TTBR0/TCR, and use exception return. It still
lacks the decisive SCTLR or TTBR1 write needed to disable the MMU or install a
new kernel translation regime before jumping to staged m1n1.

## 6. Why a `__pinst` virtual alias is not a bypass

### Observed

- XNU programs KTRR lower/upper with physical addresses derived by
  `kvtophys`.
- The reset bootstrap maps `__TEXT_EXEC` and `__LAST` with executable V=P page
  table entries while turning on the MMU.
- Immediately after `MSR SCTLR_EL1` in `__LAST`, the following `RET` faults as
  an instruction abort, and the protected-text handler explicitly recognizes
  that expected physical address and resumes at the caller.
- Kernel TCR is `0x226519a519`: T0SZ=T1SZ=25 and both halves use 39-bit,
  non-overlapping lower/upper translation regions. TTBR0 does not own the
  `0xfffffff007...` kernel-image region. TBI only ignores the top byte.
- The TTBR1 root and the slot-7 tables covering the kernel image are allocated
  from static locked data. Mutable dynamic tables live elsewhere (notably the
  slot-6 region).

### Inferred

The execute decision is made from the final physical fetch address, not the
numeric virtual address. Mapping `__LAST.__pinst`'s physical page at a virtual
address that looks inside the protected kernel range still fetches a physical
address outside KTRR and faults. TTBR0 overlap/TBI and an instruction-cache
alias do not change that final physical address. The alias proposal is also
blocked operationally by the locked slot-7 page tables.

### Unknown

No arbitrary-page alias discriminator has been run on this device. The binary
behavior above makes a virtual-address interpretation very unlikely, but a
single live fetch test remains the hardware-level confirmation.

## 7. Other writable callbacks

### Observed

- Before CPU1 reset, `cpu_start` reaches a driver vcall at
  `0xfffffff007272c20..38`: object `cpu_data+0x40`, vtable slot `+0x560`.
- Idle exit reaches a direct writable callback at
  `0xfffffff007272638..64c`: function `cpu_data+0xa0`.

### Inferred

These are useful alternate entries into protected-text JOP/COP but do not
remove the absent executable SCTLR/TTBR1 endpoint. The saved-context return is
cleaner because it supplies PC and SP together after reset.

## 8. Probability assessment

- CPU1 saved-context PC/SP control exists structurally: **80%**.
- First reversible device discriminator succeeds without a timing/cache-path
  mistake: **60-70%**.
- The same pure post-lock ROP chain reaches staged m1n1 with no additional
  primitive: **5-10%**, dominated by the missing SCTLR/TTBR1 writer.
- Saved-context ROP combined with one pre-lock PC/DLR write or one-instruction
  execution at the `lockdown_done` park: **about 60%** as a boot route.

The next work should prove CPU1's saved-context return with the finite cookie
chain in section 4, but only after establishing the CPU1-quiesced predicate. If
it passes, the remaining problem is deliberately narrow: obtain one pre-lock
instruction/PC write, or find a genuine hardware way to execute the `__pinst`
SCTLR/TTBR1 writers. More generic post-lock gadget hunting is unlikely to
change that endpoint constraint.
