# Swarm 2 — A10 instruction-side, cache and physical-alias execution after KTRR

Date: 2026-12-13. Research only: no device access, no source edits, no flight.
Target: iPhone9,3 / D101AP / T8010 / iOS 14.1 18A8395
(`build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`,
shared Ghidra `:8784`). Linux/m1n1 evidence from the local A10 tree
(`build/orchard-pr2/cs/a10-pr/arch/arm64/mm/cache.S`), the T8010 device tree
(`build/orchard-linux-sparse/arch/arm64/boot/dts/apple/t8010.dtsi`) and the
m1n1 start path (`build/m1n1-armv7-a6/src/start.S`).

Evidence tags: **[M]** project measurement already in the ledger; **[B]** read
in the exact 18A8395 binary here (Ghidra/VA given); **[D]** device tree or
live ADT; **[S]** public source/architecture; **[I]** inference, explicitly
not measured; **[P]** public research.

Scope: can the already-staged trampoline be executed **without** a true
KTRR/AMCC write, by instruction-side cache retention, I/D coherence, VIPT/PIPT
aliasing, cacheline poisoning, BTB/speculation, instruction-refill requester
identity, physical tags, or a protected-text alias? Fixed inputs: ordinary
DRAM post-lock EL1 fetch faults even after TTBR0/TLBI; protected XNU ROP
works; Fender writes ordinary DRAM but locked-range writes fail; CPU0 pre-lock
halt works but EDITR is refused.

---

## 0. Verdict

**No instruction-side or cache mechanism can execute the trampoline at EL1
while KTRR is locked (confidence ~98%).** The measured fault is a **translation
permission fault**, not a refill/external abort, and the reset path executes
`__LAST` (outside the KTRR CPU range) with the MMU off *after* the lock. Both
facts place the check in the MMU permission path, before any cache lookup. An
I-cache line, TLB hit, BTB prediction, prefetch, or refill requester cannot
change that check.

**Two unmeasured silicon questions remain, and both are physical address
decode, not cache:**

1. **Is the CPU (KTRR) range actually inside the AMCC read-only range?** A
   read-only comparison of `ctrr_begin/end`, `rorgn_begin/end` and the AMCC
   limit registers. Expected: yes, with a small margin. A mismatch would be a
   writable+executable window, but only *post-lock* EL1 code — it still does
   not patch the AMCC-protected reset vector. **(~5%)**
2. **Does the A10 DRAM controller alias an out-of-aperture physical address
   back into the 2 GiB DRAM aperture?** The Fender 36-bit PTE can address
   `target_pa + 0x80000000` (and +4/+8/+16 GiB), which is outside the AMCC
   range and outside the 2 GiB aperture. If the fabric/controller aliases it,
   the write lands at `target_pa`; the AMCC never sees an in-range address.
   This is the **only complete warm-jump path in this lane**: patch the reset
   vector entry to `b m1n1`, reset CPU0, enter m1n1 with the MMU off and KTRR
   clear. **(~10–15%)**

**Recommendation.** Add the range comparison to the next mode-1 inventory
(free, read-only). If the orchestrator wants one new flight, make it the
one-line mode-53 alias delta (T-B below). Do **not** fly I-cache, TLB,
prefetch or coherence variants: they are settled by the measured permission
fault and the MMU-off post-lock execution of `__LAST`.

---

## 1. What the A10 actually checks (18A8395 evidence)

### 1.1 Two ranges, computed once and re-applied per core reset

`FUN_fffffff007271470` (the `rorgn_stash_range` analogue) computes and stores
the two ranges **[B]**:

| Range | Source | Stored at (unslid VA) |
|---|---|---|
| AMCC read-only (`rorgn_begin/end`) | live AMCC plane limit registers | `0xfffffff007814a00`, `+8` |
| CPU execute (`ctrr_begin/end`) | `kvtophys(segLOWESTRO)` and `phys(__LAST) - size(__LASTDATA_CONST) - 1` | `0xfffffff0070e3b20`, `+8` |

Exact instructions **[B]**: `0x72715f8` loads the page shift, `0x7271604`–
`0x7271618` compute `DRAM_base + (lower << 14)` and store it at
`0x7814a00`; `0x7271620`–`0x7271630` compute
`DRAM_base + ((upper + 1) << 14) - 1` and store it at `0x7814a08`; `0x7271638`–
`0x727166c` call `kvtophys(segLOWESTRO)` and store `ctrr_begin`; `0x7271674`–
`0x72716b8` call `kvtophys(__LAST)` and store
`ctrr_end = phys(__LAST) - size(__LASTDATA_CONST) - 1`.

`FUN_fffffff007271db8` (the `rorgn_lockdown` analogue) then **[B]**:

1. flushes the data cache over `[rorgn_begin, rorgn_end]` (`0x7271dfc`);
2. per aperture/plane writes enable, write-disable and lock
   (`0x7271e80`, `0x7271ea4`, `0x7271ec8`);
3. writes KTRR lower/upper/lock from `ctrr_begin`, `ctrr_end`, `1`
   (`0x7271ee0/ee4/eec`), then `isb; tlbi vmalle1is; dsb ish; isb`
   (`0x7271ef0..efc`).

The reset vector repeats step 3 on every core reset: it loads
`ctrr_begin/end` at `0x7138444/0x7138454` and writes the three MSRs at
`0x713845c/0x7138460/0x7138468` **[B]**. So the CPU range is per-core and
cleared by a core reset; the AMCC range/lock is one-shot per boot.

### 1.2 The MMU-off proof

After the lock at `0x7138468`, the vector still has `SCTLR_EL1.M = 0`. It
reads the per-CPU handler pointer from writable data, validates it against
exactly two physical addresses (`0xfffffff007194000` and
`0xfffffff00719400c`) and executes `blr x0` at **`0x71384e0`** **[B]**. The
handler then uses the `__LAST` page (`0xfffffff007770000`, **outside** the CPU
range) to write TTBR1/VBAR/TCR/SCTLR; the `msr sctlr_el1, x0` word is at
`0xfffffff007770018` **[B]**. That code executes with the MMU off and the KTRR
lock already set. Therefore **KTRR is an MMU translation attribute**: with
the MMU off, fetches outside the CPU range are allowed; with the MMU on they
are denied. This is the single most important fact in this lane, and it is
already measured in the 19H422 study **[M]** and confirmed by the 18A8395
vector/handler layout **[B]**.

### 1.3 The measured fault is a permission fault, not a refill abort

The decisive gateway flights ended at the first private-page instruction with
`ESR_EL1 = 0x8600000f` **[M]**:

- `EC = 0x21` → instruction abort from the same EL;
- `IFSC = 0b001111` → **permission fault, level 3**.

A cache/refill/fabric rejection produces a *synchronous external abort*
(IFSC `0b010000` or `0b0101xx`), not a permission fault. A permission fault
can only come from the MMU permission check. The gateway page had been written
by the kernel and its bytes were in the memory hierarchy (dirty L2 line, and
the user alias was explicitly `sys_icache_invalidate`d) **[B]**; the EL1 fetch
still faulted. So the check happens **before** the cache/refill is consulted.
No I-cache state can change it.

### 1.4 EL0 vs EL1

The KTRR execute restriction is **EL1-only**: iOS userland executes outside
the CPU range on every instruction, so EL0 fetches outside the range must be
allowed **[S][D]** (the 19H422 study records the same conclusion). The L1I is
shared between EL0 and EL1 for the same PA/ASID. Therefore the I-cache is
routinely filled with non-RoRgn code, and EL1 fetches of those same lines are
still denied. This is a direct counterexample to "the line is already in the
I-cache, so the fetch will hit and execute": the line is there, the EL1
permission check is not.

### 1.5 The AMCC is the write filter, not the execute check

`AMCC Error` comes from `AppleT8010PlatformErrorHandler` and reports
`AMCC_IRERRDBG_INTSTS`, `MCCAFERRLOG0/1/2`, `RNKCFG` etc. **[B]** (strings at
`0xfffffff005c8f904..`). Mode 54's Normal-WB Fender store to the protected
`__LAST+0x100` raised that error **immediately**, with
`MCCAFERRLOG[0] = 0x04a14100` matching the target PA **[M]**. The filter is on
the write transaction (the AMCC is the memory/cache controller), not merely on
a later DRAM writeback — this is an inference from the immediate error, and it
is what T-D would falsify; the lockdown also flushes the protected range
before locking **[B]**. There is no demonstrated L2 dirty-line window in which
attacker bytes can sit in a protected line while the filter is unaware.

### 1.6 The exact 18A8395 geometry (for the test cards)

Main-image segments (unslid VA / file offset) **[B]**:

```
__TEXT            0xfffffff007004000 / 0x000000   (size 0x098000)
__DATA_CONST      0xfffffff00709c000 / 0x098000   (size 0x08c000)
__TEXT_EXEC       0xfffffff007128000 / 0x124000   (size 0x644000)
__LASTDATA_CONST  0xfffffff00776c000 / 0x768000   (size 0x004000)
__LAST            0xfffffff007770000 / 0x76c000   (size 0x004000)
__KLD             0xfffffff007774000 / 0x770000   (size 0x004000)
__DATA            0xfffffff007778000 / 0x774000   (size 0x0ac000)
```

`__TEXT_EXEC` ends at file offset `0x768000`, so
`ctrr_end = image_base + 0x767fff`. The AMCC range ends at the end of
`__LAST` (`image_base + 0x76ffff`). The reset vector is at
`0xfffffff007138000` (file offset `0x134000`), so
`image_base = vector_pa - 0x134000`. Because the main segments are contiguous
with a constant `VA - file_offset = 0x7004000`, the variable addresses in the
main image are exactly:

| Variable | VA | PA relative to the vector page |
|---|---|---|
| `ctrr_begin` | `0xfffffff0070e3b20` | `vector_pa - 0x544e0` |
| `ctrr_end` | `0xfffffff0070e3b28` | `vector_pa - 0x544d8` |
| `rorgn_begin` | `0xfffffff007814a00` | `vector_pa + 0x6dca00` |
| `rorgn_end` | `0xfffffff007814a08` | `vector_pa + 0x6dca08` |
| `lockdown_done` | `0xfffffff0077d0e98` | `vector_pa + 0x698e98` |
| `__LAST+0x100` | `0xfffffff007770100` | `vector_pa + 0x638100` |

(Do not use `vector_pa - 0x54e0`: that is a factor-of-0x10 slip. The correct
offset is `0x544e0`.)

For the test60 boot **[M]** (`iorvbar = 0x8037b0001`, `vector_pa =
0x8037b0000`, `gPhysBase = 0x800000000`):

- AMCC raw `0x72e/0xf7a` → `[0x801cb8000, 0x803debfff]`;
- expected `ctrr_end = 0x803de3fff` (end of `__TEXT_EXEC`);
- expected `ctrr_begin` = the prelink/trust-cache PA, i.e. a few pages above
  `0x801cb8000`; the read, not this note, settles it.

---

## 2. Instruction-side mechanisms, one by one

### 2.1 Retained I-cache across debug halt, core reset, sleep

**Cannot help (architecturally).** For the EL1 fetch to hit a line containing
our bytes at the target PA, the line must have been *filled* with our bytes.
Every fill is made through a translation; the target PA is outside the CPU
range, so an EL1 fill is denied at the MMU before the cache. An EL0 fill is
allowed (§1.4), but the subsequent EL1 fetch of the same line is still denied.
The pre-lock window cannot fill our page: it is Apple's reset vector with the
MMU off, and the only PAs it fetches are Apple's. A debug halt does not
invalidate caches, but it also does not create a fill of our page, and EDITR
is the only instruction/PC injection path (refused, §2.7). Core reset and
sleep power down the per-core L1 anyway; retention is moot because the line
would contain Apple's bytes.

Measured/structural status: **closed**. The only remaining question would be
"can an EL0 fill be reused at EL1 without re-checking the PA", which the
permission-fault signature and the EL1-only rule both answer no.

### 2.2 I/D coherence asymmetry

The A10 has separate L1I/L1D and a shared L2 (T8010 DTS: **64 KiB L1I, 64 KiB
L1D, 3 MiB L2** **[D]**). ARMv8 I-cache is not coherent with the D-side; the
required sequence is `DC CVAU` over the written range followed by `IC IVAU`.
XNU's `_invalidate_icache` at `0xfffffff00712d624` is exactly an `IC IVAU` loop
(`0x712d528`), with the `DC CIVAC` loop at `0x712d580` **[B]**. Linux's
`caches_clean_inval_pou` uses `DC CVAU` + `invalidate_icache_by_line` **[S]**
(`build/orchard-pr2/cs/a10-pr/arch/arm64/mm/cache.S`), and m1n1 starts with
`msr sctlr_el1, xzr` (MMU and caches off) **[S]**
(`build/m1n1-armv7-a6/src/start.S`).

These operations only make D-side bytes visible to the I-side; they do not
change the PA or the execute permission. A stale I-cache line can execute
*old* bytes (a coherence bug), but our page was never EL1-executable, so no
stale line of ours exists. The direction "write via alias, execute stale
line" requires the stale line's bytes to already be ours, which is the same
circular fill problem.

### 2.3 VIPT/PIPT aliases and physical tags

`IC IVAU` (VA → PA) is the architectural invalidate; XNU and Linux both use it,
which is consistent with a PIPT or VIPT-with-physical-tags L1I. With a 64 KiB
L1I, 64-byte lines and 16 KiB pages, a 4-way or 8-way cache has index bits
inside the 14-bit page offset (`64 KiB / 64 B = 1024` lines; 4-way = 256 sets =
8 index bits, 8-way = 128 sets = 7 bits), so VIPT can be physically tagged
with no synonyms. A true VIVT cache could in principle return a line filled
through a different PA for the same VA; but then the fill would have to be
ours, and the only allowed fill of our page is EL0. Even in that case the tag
would be the VA, and remapping the VA to an approved PA at EL1 would be the
only way to pass the permission check. No Apple ARMv8 core is known to use a
VIVT L1I; prior **<2%**, and the A10's `IC IVAU`/`DC CVAU` usage plus the
16 KiB-page geometry argue against it.

A VIPT-with-physical-tags cache (the likely case) makes the alias attack fail:
the tag is our PA, the EL1 translation to an approved PA misses and refills
Apple's bytes, and the permission check is on the approved PA in any case.

### 2.4 Executable cacheline poisoning / lockdown

dmaFail/momentarius-style AGX cacheline poisoning is the same primitive as
mode 54 on A10: a Fender/GFX Normal-WB store to a protected PA. The AMCC
rejected it **immediately** with `MCCAFERRLOG[0]` equal to the target PA
**[M]**. The lockdown flushes the protected range before the filter is armed
**[B]**, so there is no pre-lock dirty line to inherit. A cache-hit write to a
protected line would still be a write transaction into the AMCC filter; no L2
"dirty window" has been demonstrated. A10 has no PPL and no CTRR-vs-PPL
distinction to exploit (lane 7 §2.5/§2.11); the A12+ PPL bypasses do not port.
There is also no architectural L1I/L2 way-lock that could pin attacker bytes
into an executable line, and even a pinned line would still be subject to the
MMU check.

Status: **closed by mode 54 + the AMCC decode**; a cache-hit variant is at
best a ~2% diagnostic (T-D), not a candidate.

### 2.5 BTB, speculation and TLB fill

The BTB/indirect predictor chooses a *speculative* target; the architectural
target is the register value at `blr`/`br`. Speculative fetches are
permission-checked and cannot retire or change architectural state. A
predicted branch to our page cannot make the architectural fetch pass the
permission check, and the real branch still goes to the validated handler.

The TLB is the only cache-like structure that could theoretically carry a
pre-lock permission state. But the only KTRR-clear window runs with the **MMU
off** (§1.2), so it cannot create a TLB entry. Every post-lock entry is
created after the lock and is subject to the check (whether forced at fill or
re-evaluated per fetch), and the ROP's `tlbi vmalle1is` (proven in the gateway
chain) removes stale entries anyway. There is no pre-lock MMU-on window on
this target.

Status: **closed**. Speculation is a data-leak primitive, not an execution
primitive here.

### 2.6 Instruction-refill requester identity

Instruction fetch is a **read** from the core's port. The AMCC is a write
filter; reads of the protected range are allowed (that is how the kernel
executes). The KTRR execute check is in the MMU, not in the fabric. Lane 6's
descriptor-identical differential (PMP accepted vs Fender refused at the CPU0
debug aperture) is about the *write* aperture and external master ports; it
does not create an instruction-refill path. There is no EL1-writable register
that changes the refill requester, and even a spoofed requester would only get
a read of our page, not an EL1 execute permission.

Status: **closed**.

### 2.7 Debug-side instruction/cache writes

- `EDITR` (+0x084) accepts the write but always sets `EDSCR.ERR` on this unit
  (mode-49 selector/ROP and the AOP-originated NOP) **[M]**. It is the only
  architectural instruction/PC injection path.
- `DLR_EL0` is not separately memory-mapped on A10; reading/writing it needs an
  injected `MRS`/`MSR`, i.e. EDITR **[M]**.
- Halt/restart resumes at the stopped PC; it does not write the PC and does
  not create an EL1 fetch of our page.
- There is no architectural "write I-cache line" or "fill I-cache by PA"
  debug register. Cache maintenance is by VA (`IC IVAU`, `DC CVAU/CIVAC`) and
  cannot inject bytes.
- Breakpoints (`DBGBVR/DBGBCR`) would enter the kernel's VBAR/handler, not our
  code; pre-lock VBAR is the reset page's `b .` stubs **[B]**.

The demoted-boot test (lane 7 R1) is the only way to separate a production
fuse from a reduced debug implementation, and it does not change any cache
argument.

Status: **closed** for the cache/instruction-side question; the demote route
belongs to lane 7.

### 2.8 What is actually left: address decode, not cache

The only lever that changes the physical address seen by the MMU is an
address-decode alias:

- **CPU range outside the AMCC range**: a page that KTRR allows to execute but
  the AMCC does not write-protect. This is writable+executable **post-lock**
  EL1 code. It can execute a copied `msr sctlr_el1, x0` to turn the MMU off
  (KTRR is then disabled, §1.2), but it still cannot patch the AMCC-protected
  reset vector, and m1n1 cannot turn the MMU back on while KTRR is locked. So
  this is a powerful primitive but **not** the warm jump by itself.
- **DRAM wrap alias**: an out-of-aperture PA that the controller maps back into
  DRAM. This bypasses the AMCC address filter because the AMCC sees the
  out-of-range address. A 4-byte alias store can patch the reset vector entry;
  the next CPU0 reset enters m1n1 with the MMU off and KTRR clear. This is the
  **complete** path.

Both are physical, not cache. That is why the cache/ICache routes are a dead
end and the two tests below are the only remaining silicon questions.

---

## 3. The two unmeasured silicon questions

### 3.1 Test A — CPU range vs AMCC range (read-only)

**Why it matters.** `ctrr_begin/end` are computed at runtime from
`segLOWESTRO` and `__LAST`; the AMCC range is iBoot-programmed from the device
tree. They are *supposed* to satisfy `[ctrr_begin, ctrr_end] ⊆ [amcc_lo,
amcc_hi]`, but the CPU begin can be lowered at runtime (trust cache /
`EXTRADATA`), and the AMCC upper limit is a separate iBoot value. A mismatch is
a writable+executable window.

**Exact reads** (all physical; `vector_pa` from CPU0 IORVBAR):

```c
uint64_t iorvbar = physread64(0x202050000);
uint64_t vector_pa = iorvbar & 0xffffffc000ULL;       /* 16 KiB vector page */
uint64_t ctrr_begin = physread64(vector_pa - 0x544e0);
uint64_t ctrr_end   = physread64(vector_pa - 0x544d8);
uint64_t rorgn_begin= physread64(vector_pa + 0x6dca00);
uint64_t rorgn_end  = physread64(vector_pa + 0x6dca08);
uint32_t amcc_lo_raw= physread32(0x2000007e4);
uint32_t amcc_hi_raw= physread32(0x2000007e8);
uint32_t amcc_lock  = physread32(0x2000007ec);
uint32_t lockdown   = physread32(vector_pa + 0x698e98);
uint64_t amcc_lo = 0x800000000ULL + ((uint64_t)amcc_lo_raw << 14);
uint64_t amcc_hi = 0x800000000ULL + (((uint64_t)amcc_hi_raw + 1) << 14) - 1;
```

**Pass/fail.** `lockdown == 1`, `amcc_lock & 1 == 1`, and
`ctrr_begin >= amcc_lo && ctrr_end <= amcc_hi`. For the test60 boot the
expected values are `amcc_lo = 0x801cb8000`, `amcc_hi = 0x803debfff`,
`ctrr_end = 0x803de3fff`; `ctrr_begin` should be a few pages above
`amcc_lo` (prelink/trust cache). Report the margins, not just the boolean.

**If a gap is found.** The gap `[ctrr_begin, amcc_lo)` or
`(amcc_hi, ctrr_end]` is a writable+executable PA. Map it through the proven
gateway TTBR0 leaf, stage a small EL1 stub that does
`mrs x1, sctlr_el1; bic x1, x1, #((1<<0)|(1<<2)|(1<<12)); msr sctlr_el1,
x1; isb; br x2` (clear M/C/I; x2 = m1n1 PA), and execute. The `msr` encoding
is copied from the `__LAST` pinst page; the `check_instruction` guard is a
software check in Apple's callers, not a hardware restriction on the
instruction, and the gap page is inside the CPU range. This proves post-lock
arbitrary EL1 code and the
MMU-off transition; it does **not** patch the reset vector (still AMCC) and
m1n1 cannot enable its MMU while KTRR is locked, so it is not yet the warm
jump. Record it as a major primitive, then continue with T-B for the vector
patch. **Cost:** one read-only call in the existing tester; no flight.

### 3.2 Test B — DRAM wrap alias (one flight, one-line delta)

**Mechanism.** The Fender PTE output address field is 36 bits
(`A10_GFX_LEAF_PA_MASK = 0x000000fffffff000`). Pick an alias PA outside the
2 GiB DRAM aperture but inside 36 bits:

```
alias_pa = target_pa + 0x80000000      /* +2 GiB; 0x8fb684000 for the mode-53 scratch page */
        or + 0x100000000 / 0x200000000 / 0x400000000
```

The AMCC range is in the low 64 MiB, so every alias is outside it; the AMCC
filter sees an out-of-range address and allows the write. If the fabric /
DRAM controller ignores the high aperture bit, the write lands at `target_pa`.

**Minimal decisive delta to the proven mode-53 artifact**
(`third_party/Trigon/Trigon/Exploit/a10_gfx_test.c`,
`a10_gfx_dual_cache_test`): keep everything, change only the leaf PA:

```c
uint64_t alias_pa = (scratch_pa + 0x80000000ULL) & A10_GFX_LEAF_PA_MASK;
uint64_t new_pte  = alias_pa | A10_GFX_NORMAL_LEAF_ATTRS;
```

The Fender VA stays `0x87000`, the literal poison and cookie
(`0x47584632`) stay, and the check stays
`physread32(scratch_pa) == A10_GFX_DRAM_COOKIE`.

**Outcomes.**

- `dram-cookie-landed` and the normal PA reads the cookie → **the controller
  aliases**. Repeat with +4/+8/+16 GiB to map which aperture bits are ignored.
- No cookie, no panic → no alias (or a cached line not written back). Retry
  with the mode-55 Device-nGnRE leaf (`AttrIdx1`, 4-byte store) so the write
  goes straight to the fabric; a cached Normal-WB line tagged with the alias
  PA would not be seen by `physread32(normal_pa)`.
- Panic with an L2C bus/PIO record whose `addr` is the alias and `cmd=8` →
  the fabric saw the out-of-aperture write and rejected it; no alias. An
  `AMCC Error` would be unexpected here (the alias is outside the AMCC range)
  and would mean the filter compares the decoded address, not the input.

**If the alias passes — the warm jump.** Use the same pipeline against the
reset vector entry:

```c
/* vector_pa = iorvbar & ~0x3fff; the first word is "b reset_vector" */
uint32_t b_m1n1 = 0x14000000u |
    (((int64_t)(m1n1_pa - vector_pa) >> 2) & 0x03ffffffu);
/* map Fender VA -> (vector_pa + 0x80000000); store b_m1n1 at VA offset 0 */
```

Then trigger a CPU0 idle reset (the proven reset catch/ROP path). The reset
fetches `vector_pa+0` with the MMU off and KTRR clear, executes `b m1n1`, and
m1n1 runs in the pre-lock state. Constraint: `m1n1_pa` must be within ±128 MiB
of `vector_pa` for the single `b`; otherwise patch a 3-word
`adrp x0, page; add x0, x0, #off; br x0` sequence (or a 2-word
`ldr x0, [pc, #8]; br x0` with the literal in the same vector page). The m1n1
image must be placed in retained ordinary DRAM (ledger `Exact next work`
item 2); put it inside the branch window. The reset path runs before the
caches are enabled, so a Device store or a forced writeback is preferable to a
dirty Normal-WB line.

**Optional first rung (safer AMCC differential).** Before the vector, alias
the AMCC-protected `__LAST+0x100` (`vector_pa + 0x638100`) and store a marker.
Mode 54 already proved a direct write there raises `AMCC Error!`; an alias
write that lands and reads back is the AMCC bypass proof without touching a
live instruction. Restore the word afterward.

**Cost/risk.** One flight, one-line delta to a proven pipeline; possible
panic/reboot on a fabric hole. The scratch-page rung is non-destructive.

### 3.3 Secondary physical-alias checks (offline or same flight)

- **Segment duplicates.** The memory map names `BootKC-ro/rx/rw/bx`,
  `Kernel-__TEXT`, `Kernel-__TEXT_EXEC`, etc. No duplicate copy of
  `__TEXT_EXEC` at a second PA was found in the 18A8395 segment list **[B]**;
  `BootKC-*` are the same boot image's regions, not a second executable copy.
  A duplicate would only matter if it were writable and inside the CPU range,
  and the reset still fetches the IORVBAR PA. Prior ~1%.
- **AMCC range end.** Confirm `amcc_hi` is the inclusive `upper+1` page end,
  not the printed `upper << 14` start (test60's log printed the start of the
  last page). The test60 inclusive end is `0x803debfff`.
- **`__KLD` placement.** In 18A8395 `__KLD` is *after* `__LAST`
  (`0x7774000`), i.e. outside the CPU range; it is data, not the executable
  kext text (that is `__PLK_TEXT_EXEC`, inside the range). Do not use the
  19H422 "`__KLD` inside the range" sentence for this build.

### 3.4 Optional diagnostics (only if T-A/T-B both fail)

**T-C — EL0 fill / EL1 reuse (two stages, one flight).** This is the direct
falsifier of the only cache hypothesis that could survive §2.3. Modify the
gateway artifact:

- clear UXN in the private leaf: `gateway_desc &= ~(1ULL << 54)`;
- set the saved CPSR to EL0t (`0x3c0`, DAIF masked);
- replace the gateway payload with `str x0, [x1]; b .`, with `x0` a cookie and
  `x1` a user-writable VA mapped by a second leaf (AP[2:1]=0b00, RW EL1&0, so
  EL0 may store; execute permission for that data page is irrelevant).

Stage 1: if the cookie lands, EL0 executed the page outside the CPU range
(expected, §1.4). Stage 2: switch back to the normal EL1 gateway state
(UXN=1, PXN=0) and branch to the same VA. Expected: the same
`ESR 0x8600000f` permission fault. If stage 2 executes, the I-cache content
is a real EL1 bypass and the architecture model in §1 is wrong. Prior **~1%**
(the permission-fault signature already argues against it).

**T-D — cache-hit protected store (last resort).** Fill the target protected
line with a read, then perform the same Normal-WB Fender store as mode 54
(same-value first). If the AMCC error still fires, the filter checks the store
transaction and the dirty-line hypothesis is closed. If it does not fire and
the readback changes, there is a dirty-line window; restore/reboot. Prior
**~2%**; do not run before T-A/T-B.

---

## 4. Ranked probabilities

Probabilities are engineering priors for "this yields EL1 execution of the
staged trampoline without a true KTRR/AMCC write". They are not independent;
the cache rows share the §1 argument.

| # | Hypothesis | P | Status / expected signature | Smallest test |
|---|---|---|---|---|
| H1 | DRAM wrap alias (`+2/4/8/16 GiB`) | **10–15%** | Unmeasured. Pass = cookie at the normal PA; fail = L2C hole/bus record or no cookie. | T-B one-line mode-53 |
| H2 | CPU range extends outside AMCC | **~5%** | Unmeasured. Read-only; gap is writable+executable post-lock. | T-A |
| H3 | Cache-hit write to a protected line (L2 dirty window) | ~2% | Mode 54 immediate AMCC error; lockdown flush. | T-D |
| H4 | VIVT I-cache / virtual-tag alias | <2% | PIPT/VIPT physical tags; `IC IVAU`; index fits 16 KiB page. | T-C/offline |
| H5 | I-cache retention across halt/reset/sleep | <1% | No attacker fill pre-lock; EL0 fills still fail EL1 check; L1 reset. | T-C |
| H6 | I/D coherence stale line | <0.5% | Same circular fill; no EL1-executable line of ours. | none |
| H7 | Instruction-refill requester identity | <0.5% | Read path; KTRR in MMU; no writable requester. | none |
| H8 | Debug-side cache/PC write | <0.5% | EDITR refused; no cache-write debug register. | none |
| H9 | BTB/speculation | <0.1% | Prediction cannot change architectural target/retire. | none |
| H10 | Protected-text duplicate | ~1% | No duplicate in the 18A8395 segments; reset still uses IORVBAR PA. | offline/ADT |

**Combined:** cache/instruction-side routes **<2%**; physical-alias routes
**~14%**; the only complete warm jump is **H1 (~10–15%)**. H2 is a powerful
post-lock primitive but not the pre-lock entry.

---

## 5. Exact test cards

### T-A — range consistency (read-only, no flight)

- **Artifact delta:** in the mode-1 inventory (`a10_aop_test.c`, after the
  AMCC raw reads at line ~803), add the six physical reads and the four
  comparisons above. Log `vector_pa`, `ctrr_begin/end`, `rorgn_begin/end`,
  `amcc_lo/hi`, `lockdown`, and `gap_lo/gap_hi`.
- **Pass:** `lockdown=1`, `amcc_lock&1=1`, `ctrr_begin>=amcc_lo`,
  `ctrr_end<=amcc_hi`.
- **Expected test60 example:** `amcc [0x801cb8000,0x803debfff]`,
  `ctrr_end 0x803de3fff`, `ctrr_begin` a few pages above `0x801cb8000`.
- **If fail:** record the gap; do not fly a cache variant. The gap is
  post-lock EL1 code; the vector still needs T-B.
- **Cost:** zero flights; same read-only session.

### T-B — alias of the mode-53 scratch page

- **Artifact delta:** exactly one line in `a10_gfx_dual_cache_test`:
  `new_pte = ((scratch_pa + 0x80000000ULL) & A10_GFX_LEAF_PA_MASK) |
  A10_GFX_NORMAL_LEAF_ATTRS;`
- **Keep:** Fender VA `0x87000`, literal poison, cookie `0x47584632`,
  `physread32(scratch_pa)` check, exact restore.
- **Pass:** `dram-cookie-landed`; the normal PA reads the cookie.
- **No cookie:** retry with the mode-55 Device leaf (AttrIdx1, 4-byte store);
  an alias-tagged Normal-WB line may not be visible at the normal PA. If the
  Fender port still rejects it, repeat with the CPU gateway TTBR0 leaf mapping
  the alias PA and a protected store gadget (`ROP0_G_STORE_POP`), because the
  CPU and GPU ports can have different aperture decode.
- **Panic:** decode the L2C record (lane 6 decoder). `addr = alias`,
  `cmd=8` = fabric rejected the hole (no alias). `AMCC Error` = unexpected;
  the AMCC is seeing the decoded address.
- **Follow-up:** +4/8/16 GiB aliases; then the `__LAST+0x100` AMCC marker;
  then the vector entry `b m1n1`.
- **Cost/risk:** one flight; possible panic/reboot; the scratch rung is
  non-destructive.

### T-B2 — vector patch (only after T-B passes)

- **Target:** `vector_pa = iorvbar & 0xffffffc000`; the first word is
  `b reset_vector` (18A8395: `0x14000100` at `0xfffffff007138000`).
- **Value:** `0x14000000 | (((m1n1_pa - vector_pa) >> 2) & 0x03ffffff)`.
  `m1n1_pa` within ±128 MiB; otherwise a 3-word `adrp/add/br` patch (or a
  2-word `ldr/br` with the literal in the same vector page).
- **Mapping:** Fender leaf PA = `vector_pa + 0x80000000` (or the alias that
  passed), Device attrs preferred; store at VA offset 0.
- **Trigger:** CPU0 idle reset via the proven reset catch/ROP path.
- **Pass:** CPU0 enters m1n1 with the MMU off and KTRR clear. This is the
  first warm m1n1 entry.
- **Fail:** the vector word reads back unchanged (alias not applied to the
  protected page) or the reset still runs `b reset_vector` (stale line; use a
  Device store/clean).

### T-C — EL0 fill / EL1 reuse (diagnostic)

- **Delta:** UXN=0 leaf, CPSR `0x3c0`, payload `str x0,[x1]; b .`, x0=cookie,
  x1=user-writable VA with a second AP[2:1]=0b00 (RW EL1&0) leaf.
- **Stage 1 pass:** cookie lands (EL0 executes outside the CPU range).
- **Stage 2:** normal EL1 gateway state; expect `ESR 0x8600000f`. Execution =
  I-cache bypass (breakthrough, ~1% prior).
- **Cost:** one flight; the expected stage-2 fault panics like the existing
  gateway flight.

### T-D — cache-hit protected store (last resort)

- **Delta:** mode 54, but read the target line first and then use a same-size
  Normal-WB store of a marker to `__LAST+0x100` (non-executed padding).
- **Pass (bypass):** no AMCC error and the readback shows the marker; restore
  through the same path and reboot.
- **Expected:** immediate `AMCC Error!` (mode 54), closing the dirty-line
  window. A same-value first pass that still errors is the cleanest form; the
  marker form is needed to observe an accepted store.
- **Cost:** one flight; only if T-A/T-B fail.

---

## 6. The short architecture argument (why cache routes are impossible)

1. The measured fault is `ESR 0x8600000f` = permission fault, level 3. A
   refill/cache/fabric failure would be an external abort. Permission faults
   are produced by the MMU, before the cache.
2. The reset vector sets the KTRR lock and then executes `__LAST` (outside the
   CPU range) with the MMU off. So KTRR is an MMU attribute; with the MMU off
   it does not apply. The only MMU-off window is Apple's reset path.
3. The KTRR check is EL1-only. EL0 executes outside the range every day and
   fills the same L1I; the EL1 fetch of those lines still faults.
4. A pre-lock TLB entry cannot exist: the only KTRR-clear window has the MMU
   off. Post-lock entries are created after the lock and are subject to the
   check, and the ROP's `tlbi vmalle1is` removes stale ones.
5. No architectural debug or cache-maintenance operation writes I-cache
   contents or fetches by PA; EDITR is refused and DLR is not memory-mapped.
6. Therefore the only remaining levers are address-decode aliases: the CPU
   range outside AMCC (H2) or a DRAM wrap alias (H1). H1 is the complete warm
   jump; H2 is post-lock EL1 code only.

## 7. Falsifiers

- **T-A gap** → H2 jumps to the top; the gap is a writable+executable EL1
  page. It still does not patch the AMCC-protected vector; T-B remains the
  warm-jump test.
- **T-B cookie** → H1 is real; the vector patch is one flight away. Then the
  only remaining work is the m1n1 staging window (±128 MiB) and the reset
  trigger.
- **T-B fabric hole at every alias** → the address decode is exact; H1 is
  closed and the pre-lock redirect must come from another lane (debug/demote,
  requester, reset-vector inputs).
- **T-C stage 2 executes** → the I-cache is a real bypass; §1 is wrong and
  the whole cache model must be re-derived.
- **T-D no AMCC error and a changed word** → there is a protected-line dirty
  window; the AMCC filter is at writeback, not at the store, and the exploit
  moves to L2 poisoning.
- **Demoted boot makes EDITR work** → lane 7 R1 reopens the debug route; that
  is independent of this lane.

## 8. Sources and artifacts

Primary 18A8395 RE (shared Ghidra `:8784`):

- `FUN_fffffff007271470` (`rorgn_stash_range`): range computation
  `0x72715f4..0x72716b8`; writes `0x7814a00/08` and `0x70e3b20/28`.
- `FUN_fffffff007271db8` (`rorgn_lockdown`): flush `0x7271dfc`, AMCC
  enable/write-disable/lock `0x7271e80/ea4/ec8`, KTRR lower/upper/lock
  `0x7271ee0/ee4/eec`, `tlbi` `0x7271ef4`.
- `FUN_fffffff007271720` (`/chosen/lock-regs/amcc` parser): page-size-shift,
  lower/upper limit, enable/write-disable/lock properties.
- Reset vector `0xfffffff007138400`: lock `0x713845c/460/468`, handler
  validation `0x71384b8..d4`, `blr x0` `0x71384e0`; valid handlers
  `0xfffffff007194000` / `0xfffffff00719400c`.
- `__LAST` pinst page `0xfffffff007770000`: `msr ttbr1_el1` at +0,
  `msr sctlr_el1` at +0x18.
- `msr ttbr0_el1; isb; ret` gadget `0xfffffff00713cab4`.
- `_invalidate_icache` `0xfffffff00712d624`; `IC IVAU` loop `0x712d528`;
  `DC CIVAC` loop `0x712d580`.
- AMCC strings `0xfffffff005c8f904..` (`AMCC Error`,
  `AMCC_IRERRDBG_INTSTS`, `MCCAFERRLOG`, `RNKCFG`).

Project measurements reused (not re-flown):

- `docs/kpp/A10-WARM-JUMP-LEDGER.md`: gateway flights and `ESR 0x8600000f`;
  Gate B arena publication; ROP0; mode 53 (Fender ordinary DRAM store); mode 54
  (`AMCC Error`, `MCCAFERRLOG[0]=0x04a14100`); mode 55 (Device PIO to EDITR);
  PMP/AOP EDITR refusal; test60 AMCC range `0x72e..0xf7a`.
- `docs/kpp/experiments/a10-ktrr-locked-20261126.md`: two ranges, reset
  vector, MMU-off `__LAST`, `__pinst`, `ctrr` formula, AMCC lock.
- `docs/kpp/research/lane6-fabric-l2-requester-20261213.md`: AMCC/L2C record
  decoder; requester 1 = snoop; descriptor-identical differential.
- `docs/kpp/research/lane7-historical-a10-primitives-20261213.md`: reset-vector
  trace, KTRW, demote, dmaFail/momentarius, A10-vs-A12 differences.

Local source/device tree:

- `build/orchard-pr2/cs/a10-pr/arch/arm64/mm/cache.S` (`DC CVAU` + `IC IVAU`).
- `build/orchard-linux-sparse/arch/arm64/boot/dts/apple/t8010.dtsi`
  (64 KiB L1I/L1D, 3 MiB L2).
- `build/m1n1-armv7-a6/src/start.S` (`msr sctlr_el1, xzr`).
- `build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`
  (segment table and the Ghidra functions above).
- `build/adt-dl-t8010/d101.json` / `d101.txt` (CPU `reg-private`
  `0x202010000/0x202110000`; the kernel's alias `0x202210000` is lane 3's
  scope).
- `third_party/Trigon/Trigon/Exploit/a10_gfx_test.c` (mode 53/54/55
  constants: `0x0060000000000403`, `0x000000fffffff000`, `0x86fc0`,
  `0x87000`, `0x47584632`).
- `tools/ios-kpp-probe/a10-krw.m` (gateway ROP: `ROP0_TTBR0_SWITCH`
  `0xfffffff00713caac`, `ROP0_TLBI_POP`, gateway payload and state).

Public architecture/research:

- ARMv8-A address translation and cache maintenance (`IC IVAU`, `DC CVAU`,
  permission-fault IFSC encodings).
- Siguza, "KTRR" (EL1-only execute restriction; AMCC read-only range).
- Project Zero, "KTRW" (A11 debug; A10 partial/reduced).
- Kaspersky, "Operation Triangulation" / dmaFail (A12+ CTRR write rejected by
  AMCC; PPL bypass, not KTRR).
