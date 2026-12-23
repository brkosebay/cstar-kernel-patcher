# Lane 07 — A10 MMU/KTRR interaction and translation-state study

Date: 2026-12-23. Research only: no phone, payload, source, ledger, build,
subagent, or new Ghidra server.

Target: iPhone9,3 / D101AP / T8010 A10, iOS 14.1 18A8395.
Exact kernelcache: `build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`,
SHA-256 `ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419`.
Shared Ghidra `:8784` verified that exact path/SHA-256, image base
`0xfffffff00564c000`, `AARCH64:LE:64:AppleSilicon`.

Evidence labels: **[M]** existing device measurement in the ledger;
**[B]** read in the exact 18A8395 binary through shared Ghidra;
**[S]** public XNU/local supporting source (8796/7195 are not identical to
18A8395); **[P]** public primary/research documentation; **[I]** inference;
**[U]** unknown/not measured.

## Result first

**Bounded negative.** No distinct translation state other than the two already
known exceptions — EL0, or `SCTLR_EL1.M=0` — has a concrete mechanism that
changes the A10 KTRR physical-execute restriction. EL0 already allows DRAM
execution but cannot execute privileged system-register instructions. MMU-off
entry permits an initial fetch, but KTRR persists and re-applies when the MMU
returns; `SCTLR_EL1` is reachable only through `__LAST.__pinst`, which is
non-executable with the MMU on. No supported way from there to m1n1 **and**
Linux with its MMU enabled is established.

One genuinely unmeasured translation-regime corner remains: an out-of-range
EL1 fetch translated through **TTBR1** (high kernel virtual address), whereas
all measured rejected out-of-range fetches used TTBR0/V=P mappings. Public
Apple/XNU-derived claims and the purpose of KTRR say TTBR1 is enforced
identically, and the mechanism below is therefore low-probability and strongly
contradicted, not a promoted candidate. A single-flight falsifier is specified
because "public XNU/KTRW says all EL1 fetches" is not itself an A10 silicon
measurement. TLB-fill-time and AArch32-EL1 corners are also unmeasured, but do
not provide a complete chain to Linux with the MMU on.

No public T8010-specific MMU/KTRR erratum was found. The only found A10 CPU
erratum adjacent to execution state is Linux's Apple Fusion/Zephyr 32-bit EL0
workaround, which does not grant AArch32 EL1 or change EL1 KTRR.

## 1. What the exact 18A8395 kernel does

### 1.1 KTRR range setup and lock

All addresses below are unslid **[B]**.

- `FUN_fffffff007271470` (`rorgn_stash_range` analogue) reads the live AMCC
  table at `0xfffffff0070e3a38` and computes the CPU KTRR range:
  - `ctrr_begin` at `0xfffffff0070e3b20` from `kvtophys(segLOWESTRO)`
    (`0xfffffff007271638`–`0xfffffff00727166c`);
  - `ctrr_end` at `0xfffffff0070e3b28` from
    `phys(__LAST) + ~size(__LASTDATA_CONST)` (`0xfffffff007271674`–
    `0xfffffff0072716b8`), i.e. the last byte of `__TEXT_EXEC`.
- `FUN_fffffff007271db8` (`rorgn_lockdown` analogue) flushes the AMCC range,
  programs AMCC enable/write-disable/lock from the table, then at
  `0xfffffff007271ee0/e4/ec` writes `S3_4_C15_C2_3` = `ctrr_begin`,
  `S3_4_C15_C2_4` = `ctrr_end`, `S3_4_C15_C2_2` = `1`, followed by
  `isb; tlbi vmalle1is; dsb ish; isb` (`0xfffffff007271ef0..efc`) before
  unmapping the AMCC apertures.
- The reset vector at `0xfffffff007138400` repeats the same three lock writes
  at `0xfffffff00713845c/460/468`, loading the bounds from
  `0xfffffff0070e3b20/28`. It self-loops if `lockdown_done` or either bound is
  zero (`0xfffffff007138438/448/458`). The accepted per-CPU handlers are
  compared against two fixed physical addresses before `blr x0`
  (`0xfffffff0071384b8..4e0`). This is the ordinary reset path; no writable
  branch target precedes the lock **[B]**.
- Before the lock, the reset vector installs permission-index registers through
  pinst thunks: `S3_4_C15_C2_1` receives `0x4455405566666677`, and
  `S3_4_C15_C2_0` receives `0x4545010167670101` (`0xfffffff007138408..42c`
  with thunks at `0xfffffff00713c564/58c`). These are the A10 APRR0/1-style
  permission registers discussed by Siguza; both thunks branch into
  `__LAST.__pinst` **[B][P]**.
- `__LAST.__pinst` at `0xfffffff007770000` is eight `msr ..., x0; ret` pairs
  (TTBR1, VBAR, TCR, SCTLR, SPSel, `c2_0`, `c2_1`, `c2_6`) **[B]**. Its only
  SCTLR/TTBR1/VBAR writers are here; the prior exact scan found no in-range
  `MSR SCTLR_EL1` or `MSR TTBR1_EL1` in `__TEXT_EXEC` and only the pinst
  thunks for those privileged registers
  (`docs/kpp/experiments/a10-cpu1-saved-context-rop-20261211.md:393-416`).

### 1.2 Normal translation regime and the EL0 transition

- In `FUN_fffffff00713c2bc` (`common_start` boot path), TCR is loaded from
  `0xfffffff0070e3b30`; Ghidra reads that cell as `0x000000226519a519`
  (`T0SZ=25`, `T1SZ=25`, 16 KiB granule, TBI0, 40-bit IPS) **[B]**. TTBR0 and
  TTBR1 point into locked `__DATA_CONST` tables at `0xfffffff0070e4000`
  (`0xfffffff00713c2d8..2f8`), MAIR is built to `0x0c08044f00bb44ff`, and
  SCTLR is built to `0x000000003454593d` and written through the pinst thunk
  at `0xfffffff00713c3c4` **[B]**.
- On the return-to-EL0 path at `0xfffffff0071319d4..19f4`, the kernel writes
  `TCR_EL1 = 0x00000022651aa519` (`T1SZ=26`), clears bit 48 of TTBR0 (the
  low ASID bit, selecting the user/even ASID), then `eret`; the EL0 vector
  path restores the kernel ASID/TCR. This is XNU's `__ARM_KERNEL_PROTECT__`
  two-ASID, split-TTBR1 regime **[B][S]**; XNU 8796 documents the same design
  at `third_party/xnu-8796.141.3/osfmk/arm64/proc_reg.h:282-346` and
  `locore.s:1069-1093`. Kernel mappings are non-global; the measured live
  executable leaf has bit 11 (`nG`) set.

### 1.3 The boot-handled KTRR fault

`check_ktrr_sctlr_trap` at `0xfffffff007131424..1468` accepts a synchronous
EL1 abort when `(ESR_EL1 & ~0x3f) == 0x86000000` and `ELR_EL1` equals the
physical address of `__pinst + 0x1c`, then returns to the caller via
`msr elr_el1, x30; eret` **[B]**. The corresponding XNU 7195 source comment
says the abort happens on the `ret` after enabling the MMU because the page
holding the privileged instruction is not executable at EL1 due to KTRR
(`third_party/xnu-8796.141.3/osfmk/arm64/locore.s:462-491`; public XNU 7195
`locore.s` has the same code) **[S]**. Because the early boot path executes at
physical/V=P addresses and has TTBR0 installed for the V=P map, this boot
fault is a **TTBR0** fault.

### 1.4 Identity-map replacement and block-crossing evidence

`FUN_fffffff007276d0c` is `arm_vm_init`. Its inline
`arm_replace_identity_map` sequence at `0xfffffff007276e28..276f5c` allocates
an L3 table page, zeroes the V=P root and L2 table, writes table descriptors,
and installs a single L3 leaf for the bootstrap page equal to

```
(paddr & ~0x3fff) | 0x4000000000000683
```

(`valid page`, AttrIdx0, AF, outer shareable, AP read-only, UXN set) **[B]**.
This matches the XNU source routine and comment at
`third_party/xnu-8796.141.3/osfmk/arm64/arm_vm_init.c:818-881` and public
XNU 7195 `arm_vm_init.c` (comment at `#L729`): an executable block mapping
that crosses the KTRR boundary causes a fault, so the bootstrap V=P block
mapping is replaced with a single L3 page mapping. This is direct contrary
evidence to the earlier executable-large-block boundary proposal; it is not
reopened here.

## 2. What the measured flights do and do not falsify

The three gateway flights (`A10-WARM-JUMP-LEDGER.md:169-183, 417-482`) used a
fresh TTBR0 root installed by protected-XNU ROP, `TLBI VMALLE1IS`, and a branch
to a private DRAM virtual address. The last flight measured:

```
L1 parent = 0x873d20003      PXNTable=0
L2 parent = 0x84592c003      PXNTable=0
leaf      = 0x044000081c1d4e83  (executable permission tuple copied from
                                live XNU executable leaf 0x00400008049f8e83)
ESR_EL1   = 0x8600000f
```

The fault occurred at the first private-page instruction (`ELR=FAR=private
VA`, `PC=LR`). Decoded, `EC=0x21` (instruction abort from the same EL),
`IFSC=0x0f` (permission fault, level 3). Arm documents that a permission
fault reports the level of the leaf/block descriptor and may be cached in a
TLB (`DDI 0487`, D8.15.1.5, permission-fault rules).

Therefore those flights establish on silicon:

1. A valid TTBR0 stage-1 translation with an executable leaf copied from live
   XNU executable text is still denied at EL1 by KTRR. PTE `AP`/`PXN`/`UXN`
   and parent `PXNTable` refinement cannot change the result. The prior APRR
   variants are likewise closed; additionally the APRR0/1 writers are thunked
   through pinst, and public KTRW states the restriction applies regardless of
   APRR or other system registers **[M][B][P]**.
2. The denial appears as a leaf-level permission fault, not an external abort
   or cache-refill error; this supports a check in the MMU permission path
   before data/cache refill **[M][I]**.
3. The TLB was invalidated after the TTBR0 root change, so this was a fresh
   table walk. It does **not** measure a translation already cached in the TLB
   from an EL0 or data-side access, nor a TTBR1 high-half translation.

Other measured negatives remain decisive for their scopes:

- Mode 63 measured live `ctrr=[0x802dd4000,0x804efffff]`,
  `rorgn=[0x802dd4000,0x804f07fff]`, AMCC
  `[0x802dd4000,0x804f04000]`: the entire CPU-executable range is inside the
  AMCC read-only range, so there is no writable page inside the KTRR fetch
  range (`A10-WARM-JUMP-LEDGER.md:1319-1341`).
- Mode 54 rejected a GFX requester store to protected `__LAST+0x100` at AMCC;
  PA-wrap rungs +2/+4/+8/+16 GiB did not alias (`A10-WARM-JUMP-LEDGER.md:796-828,
  1290-1317`). Translation-layer PA width/aliasing possibilities are lane 11's
  scope; no CPU translation escape is demonstrated here.
- MMU-off execution of `__LAST` after the lock and MMU-off m1n1 fetch are
  real: KTRR's execute check is contingent on MMU-on at EL1. But the SCTLR
  write is only in non-executable-with-MMU-on `__pinst`; no in-range writer
  exists. A core reset clears the per-core KTRR values, but the reset vector
  re-writes the lock before reading any writable continuation. Thus
  `SCTLR.M=0` entry is not Linux MMU-on, and KTRR persists/re-applies when the
  MMU is enabled again.

## 3. Translation-state audit

| State / mechanism | What it changes | Why it does or does not change KTRR | Status |
|---|---|---|---|
| PTE `AP[2:1]`, `APTable`, `PXN/UXN`, `PXNTable/UXNTable`, APRR | Descriptor / APRR permission computation | Tested executable leaf with parent PXN clear still faults; KTRW states independent of permission bits and APRR; APRR writers are pinst-only in exact reset path | Closed **[M][B][P]** |
| TTBR0 custom root, ASID, nG/global, CnP | Which table/ASID translates a low VA | Final PA is still outside `[ctrr_begin,ctrr_end]`; fresh walk after TLBI denied; TLB entries store the translated PA, so a stale/in-range TLB entry cannot turn into a private-PA translation | Closed for measured TTBR0 path **[M]** |
| TTBR1 kernel-half high VA | Only high-half translation base, same final PA check expected | All measured out-of-range faults used TTBR0/V=P; dynamic TTBR1 L2/L3 tables can live outside KTRR (XNU 7195/8796 heap allocation and prior 14.1 study), so this is the one untested regime with a possible complete chain | **Residual H1, unmeasured** **[U]** |
| `TCR_EL1` fields: `T0SZ/T1SZ`, `TG0/TG1`, `EPD0/1`, `TBI0/1`, `IPS`, `AS/A1`, `SH/IRGN/ORGN`, plus unsupported/newer `E0PD/HPD` | Walk geometry, VA split, attributes, ASID source, VA tag ignore, output size | These alter how a VA reaches an output address; none has a documented mechanism to skip the KTRR physical range comparison. TBI only ignores VA top byte. E0PD/HPD (if implemented) restrict EL0/hierarchical permissions, not grant EL1 execute. Exact boot TCR and EL0 TCR are measured above; no public T8010 erratum links a TCR setting to KTRR | No concrete mechanism **[B][S][P]** |
| Exception regimes: EL0, ERET, exception-vector fetch | Current EL / PSTATE | EL0 is outside KTRR but unprivileged; EL1 fetch (including ERET target and exception vector) is checked. VBAR write is pinst-only; VBAR/exception vector mapping cannot be changed from writable tables in the exact static tables. No EL2 on A7–A11 (project fact/AGENTS.md) and no EL3 monitor on A10 (Siguza), so no stage-2/EL3 regime is available. AArch32 EL1 is not evidenced (public A10 documentation says 32-bit support is usermode/EL0 only; Linux Apple Fusion erratum specifically concerns 32-bit EL0 on Zephyr; local DT `allow-32bit-apps=1` is userland), and even a hypothetical AArch32-EL1 KTRR skip would not run AArch64 m1n1/Linux | Closed / insufficient **[B][P][U]** |
| TLB fill-time vs per-access KTRR evaluation; EL0/data prefill; global entries | Could cache an EL1-executable translation without a fresh EL1 fetch walk | Arm permits caching a permission fault; public docs say every EL1 fetch outside range faults regardless of page tables/other sysregs. Existing gateway used TLBI, so a prefilled global TLB-entry experiment was not run. Even if one page could bypass via a fill-time-only bug, KTRR lock/AMCC remain, TLB capacity and TLB misses still deny Linux's many EL1 code pages; preserving Linux MMU-on would need every executable page to stay TLB-resident or a larger block whose crossing behavior is already contradicted by XNU's L3-replacement source. No documented mechanism supports fill-time gating | Not a complete-chain candidate **[M][P][I][U]** |
| Contiguous hint (16 KiB granule: 128 L3 entries, 2 MiB naturally aligned group) | Allows merging adjacent consistent PTEs into a larger TLB entry | Arm requires consistent attributes and contiguous OA range; final fetch PA still outside KTRR. A group crossing the KTRR boundary is the L3 analogue of the demoted block-crossing case; XNU's own comment and exact L3 replacement are contrary evidence, and no source says a contiguous group bypasses KTRR. XNU removes the hint in `arm_vm_kernel_pte` when creating mappings | Not a new candidate **[S][P][I]** |
| `SCTLR_EL1.M=0` / MMU-off | Disables translation and KTRR execute check | No in-range `MSR SCTLR_EL1` writer; only pinst outside KTRR range. Reset relocks before continuation. KTRR remains for the next MMU-on transition | Closed for complete chain **[B][M]** |
| Post-lock write to KTRR `c2_3/c2_4` via in-range reset/boot `msr` sites | Would change protected physical range if accepted | Public KTRR/Siguza says lock freezes lower/upper/lock until core reset; this is a protection-register question, already listed as prior swarm2 D4/out of this translation lane, and not evidence of a translation-state bug | Closed/public assumption; not re-proposed **[P]** |

### 3.1 Contiguous-bit detail

For the 16 KiB granule, local XNU 8796 defines
`ARM_PTE_HINT_ENTRIES=128`, `ARM_PTE_HINT_ENTRIES_SHIFT=7`, hint address shift
21 (`third_party/xnu-8796.141.3/osfmk/arm64/proc_reg.h:1634-1650`), i.e. a
2 MiB aligned group of 128 adjacent L3 entries. Arm's contiguous-bit rule
(D8.7.1) says it is a hint that permits caching adjacent entries as a larger
TLB entry only when the VA range is naturally aligned, the output addresses are
contiguous, and attributes are consistent. A group wholly outside KTRR still
translates to a physical address outside `[ctrr_begin,ctrr_end]`. A group
crossing the boundary is directly analogous to the block crossing that XNU
explicitly says faults; the exact 18A8395 `arm_vm_init` L3 replacement exists
to avoid it. Nothing in the Arm rule grants an executable permission for an
otherwise-outside physical page, so this is not promoted.

### 3.2 TCR / TTBR0 / exception detail

- The exact kernel boot TCR is `0x226519a519`; the EL0 TCR write at
  `0xfffffff0071319e4` is `0x22651aa519` (`T1SZ` 25→26), with TTBR0 ASID bit
  toggled at `0xfffffff0071319f0`. These are real regime transitions, but they
  only change address-range visibility and ASID; the KTRR comparator uses the
  final physical address and is unrelated to `T1SZ`/ASID.
- TTBR0 is writable by the proven in-range gadget at `0xfffffff00713caac` /
  `0xfffffff00713cab4` (`msr ttbr0_el1, x0; isb; ret`) and was already varied
  in the gateway flights. TCR is writable through in-range exception-path
  gadgets; neither has a documented setting that disables KTRR's physical
  execute check.
- `TCR_EL1.TBI0` is enabled; TBI ignores VA bits `[63:56]` only and cannot
  change a physical output address or the KTRR bounds check.
- No EL2 is implemented on A10 (A7–A11 project fact), and Siguza reports the
  A10 design removed the previous EL3 monitor; therefore there is no stage-2
  translation or higher-privilege exception regime to vary. EL0 is the only
  transition state with an observed KTRR exemption, and it lacks privilege.
- `__ARM_KERNEL_PROTECT__` keeps the exception vectors mapped in the EL0-visible
  TTBR1 range and switches them with TCR, but the vector pages are in the
  locked KTRR range; changing TCR does not make an unknown private physical
  page executable at EL1.

### 3.3 A10-specific errata search

A bounded public search found no T8010/Hurricane/Zephyr MMU, TLB, or KTRR
erratum. The A10-specific workaround encountered is the Linux
`ARM64_ERRATUM_APPLE_FUSION` / "Pretend that Apple A10(X), T2 does not support
32-bit EL0" handling, reflecting the physical P/E core switch and the E-cores'
lack of AArch32 EL0 (P-cores support 32-bit usermode). Local source:
`build/orchard-pr2/cs/a10-pr/arch/arm64/kernel/cpu_errata.c:204-215,662-667,1034-1039`,
`build/orchard-pr2/hardware/kernel/patches/hoolock/000-cpufeature-a10/0002-arm64-errata-Add-feature-to-denote-Apple-Fusion-Arch.patch`,
and `.../0003-arm64-cpufeature-Pretend-that-Apple-A10-family-does-.patch`.
It has no relationship to EL1 translation, KTRR, or AArch32 EL1. Absence of
a public erratum is not proof that no undisclosed silicon quirk exists; no
concrete mechanism is available to test without an identified erratum or
measurement.

## 4. Residual hypothesis H1 (not promoted)

### H1 — TTBR1/kernel-half EL1 fetch outside KTRR

**Mechanism:** The A10 KTRR execute comparator might be attached only to the
TTBR0/V=P translation path (or gated by a user-half translation attribute),
and not applied identically to TTBR1 kernel-half translations. Every measured
rejected EL1 fetch (the three gateway flights and the early-boot `__pinst`
fault via V=P) used TTBR0. No measured project flight has branched at EL1 to a
high TTBR1 VA whose final PA is outside `[ctrr_begin,ctrr_end]`.

**Existing support / why not already falsified:** The exact 18A8395 kernel
does have writable dynamic kernel page tables outside KTRR for its heap range
(XNU 7195/8796 `init_ptpages(..., FALSE, ARM_DYNAMIC_TABLE_XN)` and
`alloc_ptpage(FALSE)`; consistent with the earlier exact-binary study's
"slot-6 dynamic tables" note at
`docs/kpp/experiments/a10-cpu1-saved-context-rop-20261211.md:439-451`).
Protected ROP can therefore modify one of those high-half L3 leaves without
changing KTRR or AMCC. The `__pinst` and gateway measurements do not cover
that regime. Live dynamic page-table physical addresses are not in the
retained logs and remain unknown until read.

**Strongest contrary evidence:** Siguza's KTRR description and Project Zero's
KTRW write both state unconditionally that EL1 instruction fetches outside the
KTRR region fault, with no TTBR qualification; TTBR1 is where normal kernel
text lives, so the security purpose of KTRR would be defeated if TTBR1 were
exempt. This is strong, but it is a public/software-model statement, not an
A10 silicon test of a deliberately modified dynamic TTBR1 leaf. Prior
probability should therefore be treated as low.

**Complete chain if true:** With the existing Trigon/libkrw + protected-XNU
ROP primitives, write a high-half leaf in a dynamic TTBR1 L3 table mapping a
staged private DRAM page with PXN=0 (and live-XNU-style executable attributes),
invalidate the TLB, and branch to that high VA. If TTBR1 executes, Linux's
normal arm64 kernel layout already uses high-half TTBR1 mappings, and m1n1 can
be entered under a high-half mapping or use the same TTBR1 path; the AMCC-
protected XNU range can remain untouched and reserved in the Linux memory map.
No KTRR-register or AMCC write is required.

**Smallest decisive test specification (no code/device action here):**
1. Read-only precondition: verify `lockdown_done=1` and live `ctrr_begin/end`;
   locate one dynamic kernel-high-half L2/L3 table in ordinary DRAM (its own
   PA outside `[ctrr_begin, ctrr_end]`) and an unused 16 KiB L3 slot under
   TTBR1 (or an existing mapped non-critical slot that can be restored
   exactly). Confirm parent descriptors are valid and the current
   `TTBR0_EL1` ASID/TCR state is preserved (`TCR.A1`/ASID semantics).
2. Stage a tiny EL1 stub in a wired ordinary-DRAM page outside KTRR (e.g., set
   a known DRAM marker then loop/stop), and publish it coherently to the
   instruction side as required by the existing stage path.
3. Through the already-proven protected-XNU ROP chain, write that L3 leaf with
   the staged PA, Normal-WB AttrIdx0, AF, shareability, nG matching live
   kernel leaves, AP=EL1 read-only or read/write, PXN=0, UXN=1; perform
   `TLBI VMALLE1IS; DSB ISH; ISB`; branch/return to a canonical high-half VA
   selecting that leaf. Do not install a new TTBR0 root.
4. Decisive observation: a pass is execution of the stub (DRAM marker or
   visible latch). A failure is a synchronous EL1 instruction abort at that
   high VA with `ESR_EL1 & ~0x3f = 0x86000000` (expected `0x8600000f`,
   permission fault level 3) and `ELR/FAR` at the high VA. A translation/
   address-size fault or a fault at a parent level would instead indicate a
   mapping/setup error and must be treated as inconclusive, not as a KTRR
   verdict.
5. Include an in-boot control if feasible: first verify the same dynamic
   table can execute a known in-range executable page through a temporary
   high-half leaf, then swap only the output PA to the outside-KTRR stub, or
   otherwise pre-validate the table walk/permissions so the failure mode is
   distinguishable. This closes H1 with one panic if the expected denial
   occurs, and would be a major finding if it does not.

## 5. Public and local sources

Primary/public sources used:

- XNU 7195 `arm_vm_init.c` KTRR block/identity-map comment and L3
  replacement: <https://github.com/apple-oss-distributions/xnu/blob/xnu-7195.81.3/osfmk/arm64/arm_vm_init.c#L729>
  and `locore.s` `check_ktrr_sctlr_trap`.
- Arm Architecture Reference Manual for A-profile, D8.7.1 (contiguous bit)
  and D8.15.1.5 (permission fault level and TLB caching of permission
  faults): <https://developer.arm.com/documentation/ddi0487/latest/>.
- Siguza, "KTRR": <https://siguza.github.io/KTRR/>. States EL1+MMU-on
  execute restriction, the three `S3_4_C15_C2_2/3/4` registers, and lock
  behavior.
- Siguza, "APRR": <https://siguza.github.io/APRR/>. A10 APRR0/1 presence,
  reset-state semantics, and separate permission-remap behavior.
- Project Zero / Brandon Azad, "KTRW: The journey to build a debuggable
  iPhone": <https://googleprojectzero.blogspot.com/2019/10/ktrw-journey-to-build-debuggable-iphone.html>.
  States that all EL1 instruction fetches outside the MMU KTRR region fault
  regardless of page permissions and other system registers (including APRR).
- Linux A10 32-bit EL0 / Apple Fusion handling:
  <https://lkml.rescloud.iu.edu/2409.0/09187.html>,
  <https://github.com/rzxvx/Project-Cascadia/blob/main/devices/a10/docs/research/j171-cpu.md>,
  and local `build/orchard-pr2/cs/a10-pr/arch/arm64/kernel/cpu_errata.c` /
  `build/orchard-pr2/hardware/kernel/patches/hoolock/000-cpufeature-a10/`.

Local sources audited (not identical to the exact 18A8395 binary unless
marked **[B]** above):

- `third_party/xnu-8796.141.3/osfmk/arm64/arm_vm_init.c:818-881` (KTRR
  identity-map replacement and comment).
- `third_party/xnu-8796.141.3/osfmk/arm64/locore.s:459-491,1069-1093`
  (`check_ktrr_sctlr_trap`, `__ARM_KERNEL_PROTECT__` EL0 regime switch).
- `third_party/xnu-8796.141.3/osfmk/arm64/proc_reg.h:282-346,983-999,1634-1650`
  (`__ARM_KERNEL_PROTECT__`, TCR values, contiguous-hint geometry).
- `third_party/xnu-8796.141.3/osfmk/arm64/platform_tests.c:1595-1630`
  (Apple's CTRR test expects `IABORT_EL1` + `FSC_PERMISSION_FAULT_L3` for an
  execute mapping outside the protected region).
- `docs/kpp/A10-WARM-JUMP-LEDGER.md` sections for gateway faults, mode 54,
  mode 61–63, and exact reset-vector/lock facts.
- `docs/kpp/experiments/a10-cpu1-saved-context-rop-20261211.md:393-456`
  (exact `__TEXT_EXEC` privileged-register scan and dynamic slot-6 tables).
- `build/kc/iphone7/dt/d101.json` and `build/adt-dl-t8010/d101.txt`
  (`allow-32bit-apps`, CPU compatible `apple,hurricane-zephyr`, `ARM,v8`).

## 6. Explicit uncertainty and limits

- **Measured vs inferred:** Measured silicon facts are the existing TTBR0
  gateway faults (`ESR=0x8600000f`), MMU-off fetch success, mode 63 bounds,
  mode 54 AMCC rejection, and PA-wrap negatives. The statements "KTRR applies
  to every EL1 translation, including TTBR1 and TLB hits, and regardless of
  all TCR/APRR/exception states" come from public Apple-derived documentation
  and source architecture, not from a complete A10 silicon matrix.
- No live TTBR1 out-of-range fetch, no global-TLB-prefill test, no AArch32
  EL1 test, and no post-lock KTRR-register-write readback were performed here;
  phone operations are prohibited for this lane.
- The exact 18A8395 binary is pinned; xnu-8796.141.3 is newer supporting
  source only. XNU 7195's `arm_vm_init.c` comment is the closest matching
  public source for the exact L3 replacement seen in the 18A8395 binary.
- The hardware microarchitecture of the KTRR comparator (per-fetch vs TLB-fill
  and exact treatment of translation regimes) is undocumented and unknown.
- No numerical probability is assigned; the earlier swarm probabilities were
  subjective and not measurements.

## Result for orchestrator

Lane 07 returns a **bounded negative**, with no promoted candidate. The exact
18A8395 kernel shows KTRR framing as an EL1+MMU-on physical fetch restriction
independent of descriptor/APRR permissions; all measured outside-KTRR fetches
were TTBR0/V=P and faulted with same-EL permission fault L3; `SCTLR_EL1`/TTBR1
writers are pinst-only; reset relocks before any writable continuation; MMU-off
entry does not survive re-enabling the MMU for Linux. The only unmeasured
translation regime with a complete Linux chain is a hypothetical TTBR1
exemption (H1), strongly contradicted by public KTRR statements and requiring
one low-risk single-flight falsifier specified above. TLB-fill-time/EL0-prefill,
AArch32 EL1, contiguous-bit crossing, and TCR variants either lack a documented
mechanism or cannot sustain Linux with the MMU on. No A10 MMU/KTRR erratum is
documented publicly.
