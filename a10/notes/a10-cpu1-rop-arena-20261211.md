# D101 saved-context ROP arena audit

Date: 2026-12-11  
Target: D101AP / iPhone9,3 / T8010 / iOS 14.1 `18A8395`  
Scope: static analysis and retained measurements only. No device action was
performed.

This audits the `0x400` fake-stack/cookie arena for the role-inverted CPU0
halt-after-reset saved-context test. The arena layout comes from
`third_party/Trigon/Trigon/Exploit/a10_cpu1_rop_stage.{h,c}`, but the current
backend is CPU1-specific.

## Decision

Use one 16 KiB anonymous page allocated by the app, fault it in, and `mlock`
it. Initialize and flush it through its user alias. Obtain its exact PA by
walking the process TTBR0. Obtain a candidate kernel VA from the **live
eight-entry** PTOV table, then independently walk kernel TTBR1 and require that
the KVA maps the same PA as ordinary privileged-RW Normal memory.

The user VA itself is not a valid post-reset EL1 SP. CPU0 consumes the fake SP
after common start has reinstalled XNU TTBR1, so the stack/cookie address must
be the proven kernel physmap alias.

Current flight decision: **NO-GO until a no-halt arena preflight passes.** The
memory contract is satisfiable, but it has not been proved on a live allocation
and the current standalone tool/backend do not yet implement it completely.

PurpleGfxMem decision: **NO-GO for the EL1 stack/cookie arena.** Its tested
page has a user/exploit-entry alias and a proved AOP alias, but no proved
Normal RW TTBR1 alias.

## Evidence labels

- **Observed/exact**: exact `18A8395` Ghidra binary or cited implementation.
- **Observed/live**: retained device log.
- **Corroborated**: available newer XNU source, consistent with the exact
  binary but not source-identical to xnu-7195.
- **Inferred**: follows from the observed mapping/lifetime rules.
- **Unknown**: requires the arena preflight.

## Exact kernel findings

The exact Ghidra input is:

```text
build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3
SHA-256 ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419
```

All kernel addresses below are unslid.

### `phystokv`: eight entries, not four

**Observed/exact.** `phystokv` at `0xfffffff007275890` tests eight 24-byte
entries at `0xfffffff007104120`. Each entry is:

```c
struct ptov_entry {
    uint64_t pa_base;
    uint64_t va_base;
    uint64_t length;
};
```

It visits entries in order and stops at the first zero length. For the first
entry whose half-open range contains `pa`, it returns
`va_base + pa - pa_base`. If no preceding entry matches, it returns:

```text
pa - *(u64 *)(0xfffffff0070e3e98 + slide)   // gPhysBase
   + *(u64 *)(0xfffffff0070e3ea0 + slide)   // gVirtBase
```

Related exact globals are the boot memory size at `0xfffffff0070e3fa8` and
the 16 KiB-rounded physical span at `0xfffffff0070e3fb0`.

The Ghidra decompilation explicitly reaches entry 7 at
`0xfffffff0071041c8` with its length at `0xfffffff0071041d8`.
`arm_vm_init` at `0xfffffff007276d0c` initializes `gVirtBase` from
`boot_args+0x08`, `gPhysBase` from `boot_args+0x10`, memory size from
`boot_args+0x18`, constructs the maps, and publishes the eight PTOV triples.
The range-bounded companion at `0xfffffff007275a3c` uses the same eight
entries and clips fallback accesses at a 16 KiB boundary.

This corrects the four-entry description in
`docs/kpp/experiments/a10-ktrr-locked-20261126.md:2222` and the loop in
`tools/ios-kpp-probe/a10-krw.m:79`. The safer reference is
`tools/iphone7-kread/ip7-kread.c:52-108`, which already uses `PTOV_N = 8` and
does not treat the arithmetic fallback as proof that an arbitrary gap page is
mapped.

### Kernel page tables and attributes

**Observed/exact.** The global at `0xfffffff0070e39a8` points to the kernel
pmap. Its first two words are root KVA and root PA. Before any walk require:

```text
live_ptov(root_pa) == root_kva
```

D101 uses 16 KiB pages:

| Level | Index | Result |
| --- | --- | --- |
| L1 | VA bits 38:36 | table |
| L2 | VA bits 35:25 | 32 MiB block or table |
| L3 | VA bits 24:14 | 16 KiB page |

Table/page PA bits are 47:14. L1/L2 table and L3 page low bits are `3`; an L2
block has low bits `1` and PA mask `0x0000fffffe000000`.

The exact common-start code builds MAIR_EL1 as `0x0c08044f00bb44ff` at
`0xfffffff00713c2fc..340`. A usable kernel alias must have these effective
properties:

| Descriptor field | Required |
| --- | --- |
| valid | L2 block `1` or L3 page `3` |
| AttrIdx bits `[4:2]` | `0`; MAIR[0] is `0xff`, Normal WB |
| AP bits `[7:6]` | `0`, privileged RW / user no-access |
| SH bits `[9:8]` | `2`, XNU outer-shareable Normal mapping |
| AF bit 10 | set |
| PXN/UXN | either; arena data is never executed |
| nG/software bits | record, do not hard-code |

Table-level AP bits must not reduce the effective mapping below privileged RW.
RW is mandatory because the ROP chain stores the cookie through
`arena_kva + 0x380`; read-only is not enough for SP loads.

The user PTE should be a valid L3 page with AttrIdx `0`, AP `1`
(privileged/user RW), SH `2`, and AF set. Software wired bit 58 is useful
diagnostic evidence but not the sole lifetime test.

### Why the physmap KVA is valid after CPU0 reset

**Observed/exact.** `resume_idle_cpu` at `0xfffffff00713c000` enters common
start at `0xfffffff00713c018`. Before `Idle_load_context` consumes saved LR/SP,
the common path installs XNU translation state. Exact checked writers include:

| State | Checked writer / endpoint |
| --- | --- |
| TTBR1 | `0xfffffff00713c49c` -> `0xfffffff007770000` |
| TCR | `0xfffffff00713c4ec` -> `0xfffffff007770010` |
| TTBR0 | `0xfffffff00713caac` |
| MAIR | `0xfffffff00713c2fc..340` |
| VBAR | `0xfffffff00713c4c4` -> `0xfffffff007770008` |
| SCTLR | `0xfffffff00713c514` -> `0xfffffff007770018` |

Thus a validated global TTBR1 alias is independent of the app TTBR0 and PAN
state when CPU0 uses it as fake SP.

## Recommended arena contract

### Allocate and retain

```c
mach_vm_address_t uva = 0;
require(vm_page_size == 0x4000);
require(mach_vm_allocate(mach_task_self(), &uva, 0x4000,
                         VM_FLAGS_ANYWHERE) == KERN_SUCCESS);
require((uva & 0x3fff) == 0);
memset((void *)(uintptr_t)uva, 0, 0x4000); // fault every byte/page
require(mlock((void *)(uintptr_t)uva, 0x4000) == 0);
```

Immediately query `mach_vm_region_recurse` with
`VM_REGION_SUBMAP_INFO_COUNT_64`. Require a non-submap RW region covering the
whole page and `user_wired_count > 0`. Query it again on every validation.

Do not depend on `mach_vm_wire`: it needs an appropriate privileged host port.
The exact kernel exports `_vm_map_wire` at `0xfffffff00720d9c0` and
`_vm_map_wire_and_extract` at `0xfffffff00720da30`, but standalone libkernrw
has no kcall and does not need these functions.

**Corroborated.** In `third_party/xnu-8796.141.3/bsd/kern/kern_mman.c:1455`,
`mlock` page-rounds and calls `vm_map_wire_kernel(..., user_wire=TRUE)`.
`third_party/xnu-8796.141.3/osfmk/vm/vm_map.c:6310-6425` increments the map
entry's wire counts and retains the resident page until matching unwire/map
teardown. Runtime region and translation checks remain hard gates because this
is not the exact xnu-7195 source.

Keep a process-global handle containing the user page, PA, KVA, both PTE/leaf
slots and values, kernel-root pair, eight-entry PTOV snapshot, generation and
armed flag. Never `munlock`, deallocate, release an owning object, exit,
respring, or allow process teardown while CPU0 can consume the arena. Keep the
app foreground for the finite test.

### Resolve PA and KVA

Resolve the exact PA by walking the app's pmap. The existing offset chain in
`tools/ios-kpp-probe/a10-krw.m:109-141` is:

```text
proc + 0x10 -> task
task + 0x28 -> vm_map
vm_map + 0x48 -> pmap
pmap + 0x00 -> root KVA
pmap + 0x08 -> root PA
```

Cross-check `task+0x390 == proc` and `ptov(root_pa) == root_kva`. Walk `uva`
and `uva+0x3ff`; require a valid Normal user-RW L3 mapping to `pa` and
`pa+0x3ff`. Save the PTE slot/value. Require 16 KiB PA alignment and PA inside
the current XNU-managed DRAM interval.

Snapshot all eight live PTOV entries. For the first flight require that an
explicit nonzero PTOV entry contains the arena PA, then calculate:

```text
kva = entry.va_base + (pa - entry.pa_base)
```

The fallback may be logged but is a first-flight rejection. In all cases walk
`kva` and `kva+0x3ff` through live kernel TTBR1. Require translations `pa` and
`pa+0x3ff` and the descriptor invariants above. Canonicality or arithmetic
alone is never sufficient.

Publish exactly:

```text
arena.kva  = kva
arena.pa   = pa
arena.size = 0x400
fake SP    = kva + 0x200
cookie KVA = kva + 0x380
cookie PA  = pa  + 0x380
```

This places all `0x400` bytes inside one 16 KiB XNU page and the first 4 KiB
AOP page.

### Cache publication

Build the image through the user alias, then flush the full native page:

```c
sys_dcache_flush((void *)(uintptr_t)uva, 0x4000);
__asm__ volatile("dsb sy" ::: "memory");
```

The iOS SDK declaration in `libkern/OSCacheControl.h` specifies that this
operation writes data through to DRAM and removes cached copies. No I-cache
operation is needed because no arena byte is executed.

After the flush, compare all `0x400` bytes through the certified kernel alias.
If Trigon/AOP is integrated, also compare a direct PA read. Immediately before
context publication, repeat the region query, both endpoint walks, saved
descriptor/PTOV/root checks, full-page flush and full arena readback.

After CPU0 writes the cookie, use an acquire/barrier and read via the kernel
alias, or flush/invalidate the user alias before reading it. Zero, flush and
release the page only after exact LR/SP restoration and safe CPU0 resume.

## Exact `validate_wired_normal` contract

Return zero only when all checks pass:

1. `opaque` is the retained handle for the current generation and exact target
   fingerprints passed.
2. `len == 0x400`, KVA/PA equal the handle, are 16-byte aligned, do not
   overflow, have identical 16 KiB offsets, and remain within one 16 KiB page
   (and one 4 KiB AOP page if AOP is a consumer). KVA is in the canonical
   kernel half.
3. The user region remains RW, non-submap and `user_wired_count > 0`.
4. Fresh TTBR0 walks of both endpoints yield the recorded PA endpoints and the
   saved user PTE remains valid Normal/shareable/AF/user-RW.
5. PA remains inside live XNU-managed DRAM and outside PurpleGfxMem/VRAM.
6. The eight-entry PTOV snapshot, `gPhysBase`, and `gVirtBase` are unchanged;
   the same explicit entry computes the recorded KVA.
7. Kernel pmap/root KVA and PA are unchanged and still cross-check under PTOV.
8. Fresh TTBR1 walks of both endpoints yield the PA endpoints; the effective
   mapping is valid, AttrIdx 0/MAIR `0xff`, SH 2, AF set and privileged RW.
9. The saved kernel block/leaf slot and descriptor still describe that mapping.
10. The arena does not overlap context words or any page-table page.

The backend `kvtophys` must be this live TTBR1 walker, not an inverse
`phystokv` calculation.

## Standalone libkernrw assessment

The arena mechanics are satisfiable without kcall:

| Backend callback | Safe bounded implementation |
| --- | --- |
| `read_kva` | libkernrw 32/64-bit loop or buffer read |
| `write_kva` | accept only the retained arena tuple, copy through its user alias |
| `kvtophys` | fail-closed live TTBR1 walker |
| `clean_to_poc` | map tuple to retained user alias, flush full 16 KiB, `DSB SY` |
| `validate_wired_normal` | ten checks above |
| `read_pa` | for arm/staging, bounded read through the separately validated PTOV alias or retained arena user alias; full check/rollback also needs explicit-PTOV reads of the ordinary context PAs |

The final row satisfies the callback mechanically but is not an independent
arbitrary-physical primitive. `a10_cpu1_rop_arm` reads only the arena PA;
`a10_cpu1_rop_check` and rollback also read context LR/SP PAs, so a retained
user alias alone cannot implement the whole interface. A certified explicit
PTOV alias can cover those ordinary-RAM PAs. Stronger independent evidence
requires Trigon's exploit entry or an AOP physical read. Do not describe an
alias-backed callback as independent physical verification.

The complete current backend is not CPU0-ready:

- `a10_cpu1_rop_inventory` finds only `cpu_phys_id == 1`;
- record/state names and checks encode AOP READY/COMPLETE/DISARMED phases;
- `a10_cpu1_rop_arm` stages the arena but deliberately does not patch context;
  CPU0 hold/commit/release is separate; and
- `a10-krw.m` currently lacks these callbacks and has the four-entry PTOV bug.

The arena layout itself is reusable: `0x400` total, record `0x200`, fake stack
at `0x200` length `0x160`, cookie at `0x380`. Parameterize CPU identity and
phase semantics; do not redesign the page.

All allocation, walking, staging and libkernrw IPC must happen before CPU0 is
held. Do not assume jailbreak IPC/syscalls can run inside the short reset-hold
deadline.

## PurpleGfxMem comparison

**Observed/live.** AOP mode 41 passed on:

```text
PurpleGfxMem/VRAM  [0x87d1d4000, 0x87e0d4000)
tested PA          0x87e068000
AOP VA             0x010df000
AOP PTE            PA | 0x403
XNU managed DRAM   [0x800000000, 0x87d1d4000)
```

The retained log is
`build/kpp/a10-aop-trigon/logs/179700463711936-dram-witness/Documents/a10-warm-lab-mode-41-179700463711936.log`.
It proves AP initialization, AOP read/write, cache handoff, cookie restoration
and exact zero restoration on that carveout page.

It does not prove a usable XNU KVA:

- `0x010df000` is an AOP VA, not TTBR1;
- the exploit-entry mapping is a user mapping, not a physmap alias;
- the PA lies outside XNU-managed gPhys;
- no TTBR1 descriptor mapping that PA has been found or qualified; and
- `phystokv` fallback arithmetic can return a canonical-looking value for an
  unmapped page.

The exact kernel does retain an IOMemoryDescriptor for the named
`PurpleGfxMem` IORegistry region (Ghidra functions around
`0xfffffff005e59470`). That establishes an IOKit owner, not a stable Normal RW
kernel mapping suitable for SP. A retained IOSurface or memory entry preserves
backing lifetime but does not manufacture the required alias.

A conventional IOSurface backed by normal DRAM could be retained, locked,
`mlock`ed and dual-walked, but adds IOSurface/purge/cache-mode lifetime with no
benefit for a single `0x400` arena. Anonymous memory is safer.

The carveout interval comes from the exact retained handoff inventory at
`build/kpp/a10-aop-trigon/logs/179693909426397-handoff-inventory/Documents/a10-warm-lab-mode-18-179693909426397.log`.

## Evidence boundary

### Observed

- The exact kernel has the eight-entry PTOV algorithm, globals, kernel pmap
  pointer, 16 KiB translation geometry and common-start translation writers
  listed above.
- The ROP image writes the cookie through its kernel alias, so effective EL1
  RW is required.
- Existing project code uses anonymous `mach_vm_allocate` + touch + `mlock` +
  TTBR0 walk + `sys_dcache_flush` for retained 16 KiB pages
  (`tools/ios-kpp-probe/kcall16.m:3198-3260`).
- The measured PurpleGfxMem page is in the VRAM carveout, not gPhys, and its
  tested AOP mapping passed.

### Inferred

- A page which reports a positive user wire count and retains unchanged TTBR0
  and TTBR1 translations has a stable PA and physmap KVA for the process-held
  finite test.
- After common start reinstalls TTBR1, CPU0 can consume that physmap KVA as SP
  independently of the app's TTBR0.
- Full-page `sys_dcache_flush` plus `DSB SY`, followed by alias readback, is a
  sufficient publication path for this data-only arena.

### Unknown until Gate B

- Which live PTOV entry and kernel block/leaf cover the next allocation.
- Whether the exact iOS 14.1 app receives the expected positive region
  `user_wired_count` and stable descriptor values.
- Whether every required libkernrw alias read is reliable when prefaulted.
- Whether any PurpleGfxMem PA has another suitable TTBR1 alias; none is proved.

## Gate B: concise GO/NO-GO checklist

Gate B is arena-only: no CPU halt and no context mutation.

**GO only if every item passes:**

- exact D101/`18A8395`/kernel fingerprints;
- 16 KiB anonymous page allocated, touched, `mlock` succeeds;
- VM region is RW/non-submap with `user_wired_count > 0`;
- TTBR0 endpoint walks give one stable, aligned PA in XNU-managed DRAM;
- one of all **eight** explicit PTOV entries contains the PA;
- kernel root KVA/PA cross-checks under that PTOV snapshot;
- TTBR1 endpoint walks give the same PA endpoints;
- kernel descriptor is effective Normal WB, SH 2, AF, privileged RW;
- unique guard/generation written via user alias, full page flushed + `DSB`,
  exact `0x400` readback via kernel alias;
- guard restored to zero, flushed, and zero readback passes; and
- repeat validation shows no region, PA, PTOV, root or descriptor drift.

**NO-GO on any mismatch.** Discard the page. Do not fall back to
PurpleGfxMem, the linear `phystokv` candidate, a read-only kernel alias, a
Device-typed alias, or an unwired allocation. A Gate B pass proves the arena
contract for that boot; authorization for the later CPU0 context flight still
depends on the separate reset-hold/context gates.

