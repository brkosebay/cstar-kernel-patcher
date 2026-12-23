# A10 AOP gate for the CPU1 saved-context ROP flight

Date: 2026-12-11

Target: iPhone 7 D101, T8010, iOS 14.1 `18A8395`. All kernel virtual
addresses below are unslid addresses from the exact Ghidra program. This was a
read-only audit; no device action was performed.

## Result

The current AOP system-sleep callback is not a safe place to patch CPU1's idle
saved context. The two paths have incompatible contracts:

- the idle-reset ROP requires `cpu_data->cpu_reset_handler ==
  phys(resume_idle_cpu)` and a context most recently written by
  `Idle_save_context`;
- the system-quiesce path writes `phys(start_cpu)` to the reset-handler field
  before calling the platform quiesce routine. `_ml_arm_sleep` later publishes
  the `SUSP` token, but does not restore `resume_idle_cpu`.

Consequently, `SUSP` proves that CPU1 crossed the system-sleep path; it does
**not** prove that CPU1 will return through `Idle_load_context`. The first AOP
discriminator should read only the token and reset handler and record them in
the retained status page. A deep-entry sample of `SUSP + start_cpu` is the
statically predicted result and must refuse the two-word patch.

This does not invalidate the post-KTRR saved-context primitive itself. It says
that the measured AOP deep-entry callback and ordinary CPU1 idle resume are not
currently joined by a safe quiescence gate.

## Explicit flight decision: NO-GO

**NO-GO for patching CPU1 saved LR/SP from the current AOP deep-entry callback.**

There is a useful but insufficient temporal bracket:

- D101 CPU0 cannot pass `_ml_arm_sleep`'s poll at
  `0xfffffff007272cb8..0xfffffff007272cc0` until CPU1 has stored `SUSP`.
- In the exact AOP firmware, the classified deep-entry veneer call is
  `0x01064a86` (observed LR `0x01064a8b`). It occurs on the transition into the
  deepest AOP state, before the remainder of that transition at
  `0x01064a8c..0x01064aae`. The distinct transition-away call is
  `0x01064ac2` (observed LR `0x01064ac7`). A live sleep already produced an
  ordered deep-entry/return pair.

That supports the inference that a bounded deep-entry hook can execute after
CPU1's `SUSP` publication and before the later AOP transition-away callback.
It does **not** establish either condition needed to authorize the patch:

1. CPU1's handler is `start_cpu`, not `resume_idle_cpu`, on the exact
   system-quiesce path. Therefore wake does not consume saved LR/SP through
   `Idle_load_context` even if AOP writes them perfectly.
2. Neither the XNU token nor the AOP caller LR proves that PMGR has completed
   CPU1 collapse, drained CPU1's dirty cache to PoC, and kept CPU1 reset-held
   until both non-atomic 64-bit AOP writes finish. The exact ordering of the
   AOP deep-entry call relative to AP reset assertion and later wake-release
   controls remains unknown.

The required extra discriminator is not another timing delay. It is an
in-callback read-only witness containing, in one retained record:

```text
deep-entry LR == 0x01064a8b
current generation and CPU1 token == SUSP
CPU1 reset_handler == resume_idle_cpu_pa
CPU1 active_thread/context/LR/SP == the staged idle tuple
CPU1 PMGR/reset status == held/off with collapse complete
```

The CPU1 PMGR/reset field must first be identified in the exact firmware/PMGR
path and read through a separately validated AOP Device mapping. Its semantics
must guarantee cache completion, or it must be paired with another explicit
PoC acknowledgement. The same record should sample that field immediately
before and after two read-only context samples. Only a stable all-pass record
would permit a later write-enabled flight. A record showing the statically
predicted `SUSP + start_cpu` is a clean kill result, not a reason to try a
different delay.

## Exact D101 constants and layouts

| Item | Exact value |
| --- | --- |
| `CpuDataEntries` | `0xfffffff0077d0e18` |
| CPU1 entry | `CpuDataEntries + 0x10` |
| `ResetHandlerData` | `0xfffffff0070e3060` |
| `resume_idle_cpu` | `0xfffffff00713c000` |
| `start_cpu` | `0xfffffff00713c00c` |
| `Idle_save_context` | `0xfffffff00713c8a0` |
| `Idle_load_context` | `0xfffffff00713c920` |
| `cpu_sleep` | `0xfffffff0072723d4` |
| `cpu_idle` | `0xfffffff00727248c` |
| `_ml_arm_sleep` | `0xfffffff007272c5c` |
| `cpu_machine_idle_init` | `0xfffffff007272d78` |
| `arm_init_idle_cpu` | `0xfffffff00727584c` |

`cpu_data_entry_t` is 16 bytes:

```text
+0x00  u64 cpu_data_paddr
+0x08  u64 cpu_data_vaddr
```

The relevant D101 `cpu_data` fields are:

```text
+0x000  u16 cpu_number
+0x030  u64 cpu_active_thread
+0x0c0  u64 cpu_reset_handler       // physical handler address
+0x1d0  u32 cpu_phys_id
+0x1e4  u32 cpu_sleep_token
```

The exact `_cpu_number` implementation at `0xfffffff0072737d0` loads the
current `cpu_data` pointer from `[TPIDR_EL1 + 0x530]` and performs an `LDRH`
from offset zero. The reset vector at `0xfffffff00713846c..0xfffffff0071384e0`
loads the physical `CpuDataEntries` pointer from `ResetHandlerData+8`, scans
16-byte entries, matches `[cpu_data_pa+0x1d0]` against `MPIDR_EL1.Aff0`, loads
the handler from `+0xc0`, accepts only the physical addresses of
`resume_idle_cpu` and `start_cpu`, loads `active_thread` from `+0x30`, and
branches to the handler.

`ResetHandlerData=0xfffffff0070e3060` follows directly from the reset-vector
`ADRP` at `0xfffffff00713846c` and `ADD #0x60` at `+0x470`. The nearby
`0xfffffff0070e3b80` is `const_boot_args`, not `ResetHandlerData`.

## Token and reset-handler ordering

The token is `ARM_CPU_ON_SLEEP_PATH = 0x50535553`; its little-endian bytes are
`53 55 53 50`, or `"SUSP"`.

On non-boot CPU1, exact `_ml_arm_sleep` ordering is:

```text
0xfffffff007272d28  BL  0xfffffff00712d554
0xfffffff00712d554  DSB SY
0xfffffff00712d558  RET
0xfffffff007272d2c  STR W20,[X19,#0x1e4]   // SUSP
0xfffffff007272d38  wait for arm64_stall_sleep to clear
0xfffffff007272d48  prepare cpu_data/cache path
0xfffffff007272d74  enter the no-return deep-WFI helper
```

CPU0 polls every other valid entry at
`0xfffffff007272ca4..0xfffffff007272cc0` until `cpu_sleep_token == SUSP`.
Thus the store is ordered after all earlier CPU1 stores from the perspective of
the coherent AP CPUs. There is no explicit token-line clean at the store site
in this binary: the helper is only `DSB SY; RET`. A noncoherent AOP reader must
still invalidate its own mapping before each sample, and `SUSP` alone is not
proof that all CPU1 dirty context data has reached DRAM.

The decisive earlier ordering is in `cpu_sleep`:

```text
0xfffffff0072723f4  STR X19,[X20,#0x30]  // current sleep/offline thread
0xfffffff0072723f8  load start_cpu_paddr
0xfffffff007272400  STR X8,[X20,#0xc0]   // reset handler = start_cpu PA
...
0xfffffff007272488  BR platform quiesce callback
```

`_ml_arm_sleep` does not write `cpu_data+0xc0`. Therefore the normal
system-quiesce path reaches its `SUSP` publication with `start_cpu` selected.
By contrast, `cpu_machine_idle_init` converts `resume_idle_cpu` to a physical
address, stores it at `cpu_data+0xc0` at `0xfffffff007272ee8`, and executes
`DSB SY`. That is the handler required for the idle saved-context return.

## What actually proves an idle context save

`Idle_save_context` at `0xfffffff00713c8a0` does the following in order:

1. gets the current thread from `TPIDR_EL1`;
2. reads its context pointer at `thread+0x4d8`;
3. stores X16-X30, including saved LR at `context+0x68`;
4. stores SP at `context+0x70` and the FP state through `context+0xd0`;
5. switches to the CPU idle stack; and
6. branches to `cpu_idle` at `0xfffffff00727248c`.

Ordinary idle later executes `DSB SY; WFI` at
`0xfffffff0072725d0..0xfffffff0072725d4`. It has a normal continuation after
WFI and publishes no `SUSP` token. If power gating resets the core, the retained
`resume_idle_cpu` handler eventually reaches `Idle_load_context`, which loads
X30 from `context+0x68`, SP from `context+0x70`, and returns.

The minimum safe positive predicate for the two-word patch is therefore:

```text
cpu_number == 1
cpu_phys_id matches the intended CPU1
cpu_sleep_token belongs to the current generation, not a stale sleep
cpu_reset_handler == resume_idle_cpu_pa
cpu_active_thread == staged_thread_va
*(staged_thread_pa + 0x4d8) == staged_context_va
context LR/SP equal the staged originals in two invalidated, stable samples
CPU1 is proven reset-held/power-gated, with its dirty context at PoC
```

The last line is mandatory. AOP is ARMv7 and cannot atomically replace two
64-bit fields; CPU1 must be unable to wake between the LR and SP stores. Stable
DRAM reads do not prove this. A read-only core power/reset-state register, or an
equivalent hardware acknowledgement that also guarantees CPU cache cleanout,
is required. The current retained callback has not established that MMIO
predicate for CPU1.

For the measured system-sleep callback, the predicate fails earlier:
`SUSP` is expected, but `reset_handler == resume_idle_cpu_pa` and the staged
idle-thread identity are not. No amount of double-sampling the old context
makes the `start_cpu` wake path consume it.

## Kernel slide and physical inventory in Trigon

On A10, Trigon maps IORVBAR (`0x202050000`), reads its kernel pointer, scans
backward by kernel pages, and calls `is_kernel_base()`. That function finds the
Mach-O `__TEXT` segment and sets:

```text
kernelBase  = __TEXT.vmaddr
kernelSlide = __TEXT.vmaddr - 0xfffffff007004000
```

The A10 static base is assigned in `info.c`, and `kslide(x)` is `x +
gDeviceInfo.kernelSlide`. Once Trigon has recovered `cpu_ttep`, its 16 KiB
page-table walker exposes `kvtophys_ppl()`.

Inventory must use both halves of `CpuDataEntries`; they are not aliases and
must not be reconstructed from a guessed linear kernel mapping:

```text
entries_va = 0xfffffff0077d0e18 + kernelSlide
entry1_va  = entries_va + 0x10
cpu1_pa    = read64(entry1_va + 0x0)
cpu1_va    = read64(entry1_va + 0x8)

active_thread_va = read64(cpu1_va + 0x30)
context_va       = read64(active_thread_va + 0x4d8)

resume_idle_pa = kvtophys_ppl(0xfffffff00713c000 + kernelSlide)
start_cpu_pa    = kvtophys_ppl(0xfffffff00713c00c + kernelSlide)
thread_pa       = kvtophys_ppl(active_thread_va)
context_lr_pa   = kvtophys_ppl(context_va + 0x68)
context_sp_pa   = kvtophys_ppl(context_va + 0x70)
```

Translate each final field address independently. Do not assume
`kvtophys(context_va)+offset` across an XNU 16 KiB boundary. Before sleep,
stage the resulting physical addresses, expected virtual pointers, original
LR/SP, generation, and checksums in the retained command page; the AOP callback
should not walk XNU page tables while the AP is down.

## Can the retained AOP callback access AP DRAM?

Yes at the MMU-primitive level, but not yet with a complete hostless patch
command in the current retained overlay.

Trigon's shell allocates two free AOP 4 KiB leaf slots and installs normal
descriptors of the form `PA|0x403`. Its commands 2 and 3 perform arbitrary
physical 32-bit reads and writes by retargeting the second leaf;
`aop_physread64`/`aop_physwrite64` are pairs of those 32-bit operations. The
live A10 work has already proved execution from shared AP DRAM and AOP reads of
that shared memory.

The resident deep-entry tracer, however, has no sleeping AP userspace to issue
those commands. Its present fixed mappings/status logic must be extended. The
safest extension is to preinstall dedicated, stable AOP leaves before sleep:

- CPU1 `cpu_data` physical 4 KiB page (`+0x30`, `+0xc0`, `+0x1e4` all fit);
- the staged thread page containing `+0x4d8`;
- the context page or pages containing `+0x68` and `+0x70`;
- the fake-stack/cookie arena; and
- the retained status/control page.

AOP uses 4 KiB pages even though XNU uses 16 KiB pages. Preinstalled leaves
avoid mutating a live LPAE descriptor in the deep-entry callback. If a mapping
would overlap an existing AOP mapping, cross a 4 KiB boundary, or require an
unproved memory type, arming must refuse.

## ARMv7 cache-publication contract

Before a callback reads an AP-updated line, invalidate the AOP copy, barrier,
then load. The existing retained tracer uses the exact operation below:

```armasm
    mcr p15, 0, r_addr, c7, c6, 1   // DCIMVAC: invalidate D line by MVA to PoC
    dsb sy
    ldr ...
```

After AOP stores a context field or status record, clean/invalidate it to PoC
before publishing the next phase:

```armasm
    str ...
    dsb sy
    mcr p15, 0, r_addr, c7, c14, 1  // DCCIMVAC: clean+invalidate by MVA to PoC
    dsb sy
```

Apply the operation separately to the MVAs containing `context+0x68` and
`context+0x70`; duplicate maintenance is harmless if they share a cache line.
Only after both context lines are at PoC may the callback store and clean the
`PATCHED` phase. Before every gate read (`cpu_data`, thread pointer, context,
control generation), invalidate the corresponding AOP line first.

If a deep callback ever has to change an AOP PTE rather than use preinstalled
leaves, use break-before-make, clean the descriptor line, `DSB SY`, invalidate
the target VA with `MCR p15,0,<va>,c8,c7,1`, `DSB SY`, then `ISB SY`. This audit
does not recommend that complexity for the first discriminator.

These operations solve AOP cache visibility. They do not themselves evict a
dirty CPU1 private-cache copy. That is why a real CPU1-off/cache-PoC predicate
is a hard gate, not an optional stability check.

## Smallest reversible discriminator and kill conditions

The first live rung needs one preinstalled normal leaf for CPU1 `cpu_data` and
the already-proved retained status page. At the exact AOP deep-entry LR, it
should:

1. invalidate/read `cpu_number`, `cpu_phys_id`, `cpu_sleep_token`,
   `cpu_reset_handler`, and `cpu_active_thread`;
2. write those observations plus the generation to its status page;
3. clean the status lines to PoC; and
4. tail-call Apple's original target without touching AP memory.

This is sufficient to settle the immediate route mismatch. Expected result:
`cpu_number=1`, `token=SUSP`, `handler=start_cpu_pa`. Do not add the two-word
write until a separate read-only rung unexpectedly observes
`handler=resume_idle_cpu_pa` and then proves the complete predicate above.

Immediate kill conditions are:

- handler is zero, `start_cpu`, or anything other than exact
  `resume_idle_cpu_pa`;
- token/generation or pointer chain is stale or changes between samples;
- `active_thread` is not the pre-armed idle thread;
- LR/SP differs from the pre-armed original before patching;
- any required object crosses an unmapped AOP 4 KiB page;
- CPU1 power/reset/cache completion is unknown; or
- status cannot be published with exact cache maintenance.

## Assessment

- Confidence in the static route mismatch: **high (about 95%)**. Exact D101
  instructions write `start_cpu` before quiesce, then publish `SUSP`; no later
  reset-handler rewrite is present in `_ml_arm_sleep`.
- Probability that the minimal AOP read-only `cpu_data` sampler works: **high
  (about 85-90%)**, because the retained callback and normal AP-DRAM mapping are
  already measured. The main residual is noncoherent visibility, handled by
  explicit invalidation and status-line cleaning.
- Probability that the current unmodified system-sleep callback can safely fly
  the saved-context ROP: **low (under 5%)**. It lacks both the required
  `resume_idle_cpu` wake contract and a proved CPU1-off/cache-PoC gate.
- A modified chain that independently parks CPU1 in reset after a completed
  ordinary-idle save could reopen the primitive, but that is a different
  synchronization mechanism and should not inherit the `SUSP` gate.

## Evidence sources

- Exact D101 kernel Ghidra server, especially reset
  `0xfffffff007138400`, idle save/load `0xfffffff00713c8a0` /
  `0xfffffff00713c920`, `cpu_sleep` `0xfffffff0072723d4`, and
  `_ml_arm_sleep` `0xfffffff007272c5c`.
- `third_party/xnu-8796.141.3/osfmk/arm64/cpu.c` and
  `osfmk/arm/cpu_data_internal.h` for names and structure intent.
- `third_party/Trigon/Trigon/Exploit/exploit.c`, `info.c`, `translation.c`, and
  `aop.c` for kernel-slide discovery, page-table translation, and AOP leaves.
- `scripts/kpp/aop-retained-trace.S` for the measured retained callback and
  exact ARMv7 cache operations.

