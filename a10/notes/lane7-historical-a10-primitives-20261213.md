# Lane 7 — historical A9/A10/A11 hardware, boot, sleep, debug and KTRR techniques

Date: 2026-12-13. Research only: no device access, no source edits, no flight.
Inputs read first: `docs/kpp/A10-WARM-JUMP-LEDGER.md` (including the 2026-12-13
swarm block), `docs/kpp/experiments/a10-ktrr-locked-20261126.md`,
`docs/kpp/experiments/a10-debug-inbound-20261127.md`,
`docs/kpp/experiments/a10-aop-sleep-entry-20261210.md`,
`docs/kpp/experiments/a10-el1-editr-rop-20261212.md`,
`docs/kpp/ROADMAP-AFTER-A9.md`, plus offline RE of
`build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`
(iOS 14.1, T8010) and of the public XNU sources for the same era.

Marks: **[B]** read in a binary here (offset/VA given), **[S]** public Apple
source, **[P]** public write-up or third-party source, **[M]** a device
measurement already in this project (document cited), **[I]** inference.

Goal of the lane: one pre-KTRR CPU0 PC redirect into retained m1n1. Already
closed by the ledger and not reopened here: direct EDITR injection, GFX/Fender
to EDITR, post-lock private-DRAM execution, AMCC locked-range writes, late
AOP/PMP IORVBAR writes, direct DLR/PC steering, re-porting Trigon/libkrw.

---

## 0. Answer first

1. **The target's own reset vector, decoded here, is the strongest new fact.**
   On iOS 14.1 / iPhone9,3 the KTRR lock is 26 instructions after the reset
   entry, inside `LowResetVectorBase`, and it happens **before** any writable
   per-CPU data is read. The pre-lock window contains exactly one read of
   memory outside the AMCC/KTRR range: a one-word `cbz` gate that can only
   hang the core, never steer it. So "pre-KTRR data-dependent control pointer"
   is empty on this build: lane 8 should not spend a flight on it. Details in
   §1.
2. **History agrees with the project's negatives and says why.** dmaFail's
   CTRR/AMCC write rejection is the same class as our mode-54 `AMCC Error!`;
   KTRW explicitly lists "L2 cache corruption: no"; Yalu's 2017 bypass needed
   an *accidental* executable `msr ttbr1_el1` in `__LAST.__pinst`, which iOS
   14.1 replaces with `check_instruction` spin guards. So a *write* primitive
   alone cannot produce code execution any more: it must also get past the MMU
   fetch rule, whose control words are in `__TEXT_EXEC`/`__LAST`. §2–§4.
3. **The only historically attested, not-yet-flown mechanism left is the
   demoted boot** (checkm8 `--demote`) followed by a KTRW-shaped reset capture
   inside that same boot. The A10 debug unit has no single-step/EDECR enables
   (measured), so the method reduces to "halt at reset, then inject", but it is
   still one DFU cycle, it is diagnostic *and* an enabler, and apart from the
   free read in item 5 it is the only path here with a non-trivial probability
   of a warm redirect into m1n1 (§5, R1, ~25–35 %).
4. **The AOP explanation for "IORVBAR already locked at P0"** is now sourced:
   on A9 and later the reconfig engine, not iBoot, restores IORVBAR on wake,
   from the event-7 command sequence in locked AOP SRAM. Our earliest AP-side
   sample is therefore always *after* the AOP wrote the locked value. §3.4.
5. **One zero-cost read can retire the cheapest remaining mechanism.** The
   vector page is a normal DRAM page at `gPhysBase+0x134000`; if it turns out
   to sit *below* the AMCC RoRgn base (i.e. iBoot's offset is larger than the
   vector's own image offset), the existing mode-53 Fender store patches
   `reset_vector` itself and the next CPU0 reset enters m1n1 with KTRR clear.
   That is very unlikely (the offset must include `__TEXT_EXEC`, which is
   lower), but it costs one AMCC register read and settles lane 1's T2. §5 R0.

---

## 1. The exact pre-KTRR window on this target **[B]**

File offsets are in `build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`;
VA = unslid kernelcache VA (`__TEXT_EXEC` starts at VA `0xfffffff007128000`,
file offset `0x124000`; physical address = `gPhysBase + file_offset`, verified
against the mode-54 flight, where `__LAST` file offset `0x76c000` produced
panic PA `0x804a14000` on `gPhysBase = 0x8042a8000`). Nothing here is slid.

`LowResetVectorBase` is page-aligned at VA `0xfffffff007138000`
(file offset `0x134000`). Reset enters at its first instruction:

```
0xfffffff007138000: b  reset_vector          ; RVBAR/VBAR page entry
0xfffffff007138200: b  .                     ; EL1 SP1 sync   (hang stub)
0xfffffff007138280: b  .                     ; EL1 SP1 irq    (hang stub)
0xfffffff007138300: b  .                     ; EL1 SP1 fiq    (hang stub)
0xfffffff007138380: b  .                     ; EL1 SP1 serr   (hang stub)
```

```
reset_vector:                                 ; +0x400, MMU OFF, KTRR UNLOCKED
+0x400  msr  oslar_el1, xzr                    ; OS lock cleared by the core itself
+0x404  msr  daifset, #0xf
+0x408  movk x0, #0x4455, lsl #48              ; Apple permission/UPERM value
+0x40c  movk x0, #0x4055, lsl #32
+0x410  movk x0, #0x6666, lsl #16
+0x414  movk x0, #0x6677
+0x418  bl   0xfffffff00713c58c                ; __TEXT_EXEC helper, pre-lock
+0x41c  movk x0, #0x4545, lsl #48              ; second permission value
+0x420  movk x0, #0x101, lsl #32
+0x424  movk x0, #0x6767, lsl #16
+0x428  movk x0, #0x101
+0x42c  bl   0xfffffff00713c564                ; __TEXT_EXEC helper, pre-lock
+0x430  adrp x17, 0xfffffff0077d0000           ; *writable* global (__DATA), pre-lock
+0x434  ldr  w17, [x17, #0xe98]
+0x438  cbz  w17, .                            ; zero => spin forever
+0x43c  adrp x17, 0xfffffff0070e3000           ; _rorgn_begin (__DATA_CONST, RO)
+0x440  add  x17, x17, #0xb20
+0x444  ldr  x17, [x17]
+0x448  cbz  x17, .                            ; zero => spin forever
+0x44c  adrp x19, 0xfffffff0070e3000           ; _rorgn_end (__DATA_CONST, RO)
+0x450  add  x19, x19, #0xb28
+0x454  ldr  x19, [x19]
+0x458  cbz  x19, .                            ; zero => spin forever
+0x45c  msr  s3_4_c15_c2_3, x17                ; KTRR_LOWER_EL1
+0x460  msr  s3_4_c15_c2_4, x19                ; KTRR_UPPER_EL1
+0x464  mov  x17, #1
+0x468  msr  s3_4_c15_c2_2, x17                ; KTRR_LOCK_EL1  <-- window ends
+0x46c  adrp x19, 0xfffffff0070d8000           ; ResetHandlerData (__DATA_CONST, RO)
+0x470  add  x19, x19, #0x60
+0x474  mrs  x15, mpidr_el1
+0x478  and  x0, x15, #0xff
+0x47c  ldr  x1, [x19, #8]                     ; cpu_data_entries (PA array)
+0x480  add  x3, x1, #0x30
+0x484  ldr  x21, [x1]                         ; cpu_data PA
...    (loop over entries, compare [x21,#0x1d0] = CPU_PHYS_ID)
+0x4b0  ldr  x0, [x21, #0xc0]                  ; CPU_RESET_HANDLER  (post-lock)
+0x4b4  cbz  x0, .                             ; no handler => hang
+0x4b8  adrp x2, ...                           ; == PA(resume_idle_cpu)?
+0x4c8  adrp x2, ...                           ; == PA(start_cpu)?
+0x4d4  b.ne .                                 ; anything else => hang
+0x4d8  ldr  x13, [x21, #0x30]                 ; TPIDR_EL1
+0x4dc  msr  tpidr_el1, x13
+0x4e0  blr  x0                                ; only these two targets exist
```

Consequences, ordered by how much they constrain the design:

- **The KTRR relock is inside the vector and before any writable per-CPU
  data.** The ledger's model is confirmed instruction-by-instruction, and it
  matches KTRW's A11 trace shape (`CBZ X17` / `MSR LOWER` / `MSR UPPER` /
  `MOV #1` / `MSR LOCK`) **[B]+[P]**.
- **The only pre-lock read outside the protected range is one word.**
  VA `0xfffffff0077d0e98` lies past the kernel image (`__TEXT_EXEC` ends at
  VA `0xfffffff00776c000`), i.e. outside the AMCC RoRgn, so it *is* writable by
  our mode-53 requester. But its only consumers are `cbz -> self`. It can hang
  the reset, not redirect it, and writing it cannot skip the lock.
- `_rorgn_begin/_rorgn_end` are read from `__DATA_CONST` (read-only, inside both
  ranges); a zero there also hangs. The "make the range zero so the lock is
  skipped" idea is dead twice over (the `cbz` hangs, and the words are not
  writable).
- **The post-lock indirect branch is validated to two physical addresses**
  (`resume_idle_cpu`, `start_cpu`, both inside the image). Yalu's 2017
  "writable data in the reset path" (§2.1) survives only as this validated
  `blr`; it is not a redirect.
- **The self-clearing OS lock is explained**: `msr oslar_el1, xzr` is the first
  instruction of the vector. Any core that has *run* the vector has OSLK=0.
  A core halted at reset (state R) has not, which is consistent with the
  lane-3 X2 hypothesis for the `+0x084` bus error **[M]**.
- **Second KTRR lock site**: VA `0xfffffff007271ee0` (also `__TEXT_EXEC`) writes
  the same three MSRs, then `isb; tlbi vmalle1is; dsb ish; isb`, reading the
  bounds from the same two globals. Two writers of `s3_4_c15_c2_2` exist in the
  whole kernelcache: the reset vector above and this one. Hand this to lane 1/8
  for function identification; it is the boot-time (single-caller) lockdown
  described by Siguza **[P]**, not a second per-reset path.
- **Physical placement.** `LowResetVectorBase` is at image file offset
  `0x134400` from `gPhysBase` (slid per boot), i.e. PA `gPhysBase+0x134400`.
  The AMCC RoRgn base is *computed as* `(rRORGNBASEADDR << 14) + gPhysBase`
  **[S]**, so it is anchored at the image; whether the programmed offset is
  small enough to cover the vector page is **not in the kernelcache** and must
  be read from the AMCC (project doc `a10-ktrr-locked`, test T2). Two facts
  make "covered" nearly certain: the KTRR fetch rule must allow the kernel's
  own `__TEXT_EXEC` (file offset `0x124000`), which is *below* the vector, so
  the base offset must be ≤ `0x124000/0x4000` pages; and mode-54's rejected
  store landed at `__LAST+0x100`. But because this one number decides a whole
  mechanism, §5 R0 makes it the first test. Cross-check for lane 1: a live
  IORVBAR should read `(gPhysBase + 0x134400) | 1` in bits [35:11]/[0]; the
  low 32 bits we log (`0x049f0001`, `0x033e8001`) are consistent with
  different KASLR slides, *not* with a vector outside the image.

Encodings for kernelcache scans (any Rt):
`msr s3_4_c15_c2_2/3/4, xN` = `0xd51cf240|N`, `0xd51cf260|N`, `0xd51cf280|N`.
Both writers in this build use Rt 17/19 (vector) and Rt 9/10 (boot site).

---

## 2. Historical bypasses, re-read against this target

### 2.1 Yalu, iOS 10.1.1 (A10) — "KTRR bypass #1" **[P]**

Two components: (a) writable data used in `LowResetVectorBase` to get code
execution *after* every reset (post-lock, MMU on — a persistence hook, not a
pre-lock redirect); (b) an off-by-one that left `msr ttbr1_el1, x0` executable
in `__LAST.__pinst`, then ROP'd to it to install a shadow TTBR1 and remap
`__DATA_CONST` writable.
Transfer: **(a)** is the ancestor of our validated `[x21,#0xc0] -> blr` and is
closed by the two-target check **[B]**. **(b)** is what Apple then hardened:
iOS 14.1 `pinst.s` wraps every `msr` in `check_instruction`, which re-reads the
two `__pinst` words and spins on mismatch **[S]**. Net: a *write* primitive
into the RoRgn is no longer sufficient for code execution — patching `__pinst`
trips the guard whose constants live in a different protected segment.
This is the single most important negative for lanes 4 and 6.

### 2.2 KTRW, A11 (KTRR bypass #2) **[P]**

Method: `EDLAR(+0xfb0)=0xc5acce55`; `DBGWRAP`=`1<<29` (halt after reset) so the
core stops at `LowResetVectorBase` before its first instruction;
`EDPRSR(+0x314)` bit 4 until halted; `OSLAR(+0x300)=0`; `EDECR(+0x24).SS`
single-step; read PC via `DLR_EL0`; at the KTRR block write `X17=0` so the
`CBZ` skips lockdown; at `MSR TTBR1_EL1` substitute the attacker's root;
restart with `1<<30 | 1<<26`. Register map from that work: ED `+0x00000`,
CTI `+0x10000`, PMU `+0x20000`, halt/UTT `+0x30000` relative to the DT
`reg-private` base; `DBGWRAP` bits 31 halt, 30 restart, 29 halt-after-reset,
28 ack, 26 "disable reset" (Azad's own guess: no-power-down).
Differences that matter for A10 **[P]**: "the debugging registers … appear only
partially functional on A9 (`0x202010000`) and A10 (`0x202210000`, which
differs from the device tree)", and "it is difficult to know for sure …
without greater insight into the hardware; they might work perfectly under
some slight variation of the setup … or if they are first configured using
some proprietary mechanism." Our project has already measured the variation
space partly (§ available in `a10-debug-inbound-20261127.md`): EDSCR read,
halt/ack, `+0x314=0x211`, `+0xfb8=0xf` (non-secure invasive debug *enabled*),
`+0xfb4` unlocked, but `+0x024` (EDECR) accepts writes and reads 0 — i.e. the
standard single-step/enable bits are *not implemented* on this unit, and a
write to `+0x084` in state L is accepted but always raises `EDSCR.ERR` **[M]**.
So KTRW's exact recipe cannot be replayed; only a *reduced* form (halt at
reset, then no stepping) is conceivable, which is why §5 R2 is worth one cheap
discriminator and §5 R1 (demote) is the real test.

### 2.3 Ian Beer's self-hosted debugger, iOS 11.1.2 **[P]**

`MDSCR_EL1.KDE` + `DBGBVR/DBGBCR` breakpoints, reached by ROP. Apple's
response is visible in 14.1: `update_mdscr()` clears KDE unconditionally and
panics with "MDSCR.KDE was set" if it survives **[S]**. Also, on reset both
RVBAR and VBAR point at the same page, so a pre-lock breakpoint exception lands
in the `b .` stubs at `+0x200/0x280/0x300/0x380` **[B]**. Closed, and worth
recording as closed: breakpoint-based pre-lock capture is structurally
unavailable (VBAR is reloaded from RVBAR at reset).

### 2.4 checkm8 → checkra1n / pongoOS (A10 is vulnerable) **[P]**

The relevant public facts are in pongoOS `src/boot/patches.S`:

- IORVBAR per CPU: A10 = `0x202050000` / `0x202150000` (A10X adds
  `0x202250000`). Layout: bits [35:11] address (mask `0xffffff800`), bits
  [63:36] hold an unexplained read-only value, bit 0 = lock; iBoot does
  `dmb sy` after writing it.
- `iorvbar_yeet` patches iBoot's `and/orr` pair so iBoot sets the address but
  never the lock bit. "Before A9, devices go through ROM and LLB after deep
  sleep and relock … On A9 and later this is handled by the AOP reconfig
  engine, which enables us to actually keep this patch persistent, but
  obviously needs a separate patch."
- `recfg_yoink` nops `reconfig_lock()`; the reconfig tables live in AOP SRAM
  (`A10: AOP_CFG_TABLE 0x210000100`, `AOP_SRAM_LOCK_RANGE 0x21000011c`,
  `AOP_SRAM_LOCK_SET 0x210000120`, `AOP_SRAM_BASE 0x210800008`) and iBoot locks
  them before booting XNU. This is exactly the pair our PMP write was refused
  by (status `0x13`) **[M]**.
- `aes_keygen` / demote: production status is `0x2102bc000` bit 0, locked by
  `0x2102bc004` bit 31 *set by SecureROM*; `palera1n -d` / checkra1n demote
  clears the working copy per boot so XNU takes the debug-fused path
  (`/chosen/effective-production-status-ap == 0`).

Transfer: (i) it proves IORVBAR is not fused, only software-locked, and that a
boot-chain patch keeps it unlocked across sleep on A9+; (ii) it gives the exact
A10 register geometry and the AOP lock addresses; (iii) it makes the demoted
boot the cheapest way to answer "is the A10 debug block only production-fused,
or is it architecturally reduced?". Not a warm jump by itself (DFU), but §5 R1
uses it *inside* one boot.

### 2.5 dmaFail / Gallium, CVE-2023-38606 (A12–A14) **[P]**

Kaspersky's chain: undocumented AGX debug registers let them overwrite AGX L2
cachelines for arbitrary PAs, then force writeback; the GFX has no DART. Public
description of the CTRR case: "The vulnerability also allows for triggering a
write to CTRR-protected memory, but when the actual write-back occurs, the AMCC
will reject the write as it is within the read-only kernel code region. This is
why there were initial rumours of dmaFail being a KTRR bypass." Our mode-54
`AMCC Error!` with `MCCAFERRLOG[0]` matching the target PA is the same
mechanism and the same verdict **[M]**. Consequence: for A10, GFX-style cache
poisoning is a *requester* primitive only; it is not, and cannot be, the
protected-write primitive.

### 2.6 momentarius (A12/A13 PPL) **[P]**

The methodology we reused: `IOMobileFramebuffer` client, `POWER_CHANGE`/
`START_SWAP` to cross the GPU firmware power/reset edge, continuous
republish of the poisoned cacheline, firmware-side store as the write, and
`momentarius_tlb_flush` for page-table work. Important difference: it targets
**PPL page tables** (A12+ protection domain), not KTRR. On A10 there is no PPL,
so the only analogous target would be the RoRgn, which rejects the write.

### 2.7 Trigon, CVE-2023-32434 (A9–A16) **[P]**

A10-relevant pieces: `iboot-handoff` gives the mapping base (a retained DRAM
page that contains its own physical address), AMCC KTRR limit registers give
the kernel base (A10 only, A11 panics on page tables inside the range), and
IORVBAR is used as an alternative kernel-base oracle on non-KTRR devices only.
Two things transfer: the *iboot-handoff* page is a stable, sleep-surviving
anchor in ordinary DRAM (usable as the retained m1n1 handoff record), and the
AMCC limit registers are readable but not writable (the lock is separate).
Nothing in Trigon produces a pre-lock redirect; its A10 "IORVBAR way" is a
read-only scan.

### 2.8 Project Sandcastle / Linux on iPhone 7 (A10) **[P]**

checkra1n+pongoOS boots a patched chain on A10, which is the public proof that
Linux-class code can own an A10 after a boot-chain patch, and the fallback if
all warm routes fail. It is cold-boot-shaped, and the iPhone 7 port is the
closest public A10 Linux precedent.

### 2.9 JTAG/SWD: Bonobo on T8010 **[P]**

`lambdaconcept/bonobo-configs t8010.cfg` + the OpenOCD fork: DAP AP1 at
`0xc2010000`/`0xc2110000` for the debug registers, AP4 for memory, and halt via
`0x202040000`/`0x202140000` (the *documented* per-CPU halt, not the
`0x202240000` alias). Two targets, not four; the T8010 config is byte-identical
to the A9 one, so it is weak evidence of A10 exercise. But it establishes two
useful things: the documented per-CPU windows exist in Apple's own layout, and
the halt ack protocol is `0x80000000` then wait — the same one the SDK's
`cpu-debug-interface` device-tree sequences use ("light-em-up": set halt, wait
for acknowledge). If a production iPhone 7 exposes a live SWD DAP, this is a
complete solution; it needs the case opened, so it is an owner decision.

### 2.10 Siguza's KTRR invariants **[P]**

The design argument that our vector satisfies exactly: "IORVBAR must point to
memory within the RoRgn, and any code executed before the MMU is turned on must
not have its control flow controlled by data outside the RoRgn." §1 shows
Apple implements the second half with a validated two-target branch and a
hang-only writable flag. That is the reason the *data* half of the problem is
finished and only a *hardware* lever remains.

### 2.11 CTRR/APRR/PPL differences (why A11/A12 write-ups do not port)

- A9 and earlier: no KTRR registers; EL3 monitor (KPP/WatchTower) with periodic
  checks. Not applicable.
- A10: KTRR v1, no APRR (the vector's `s3_4_c15_c2_0/1` writes are the older
  per-core permission registers, not the A11 APRR), no PAC, no PPL, no EL3.
- A11: KTRR v1 + APRR + the debug registers KTRW uses.
- A12+: CTRR + PPL + PAC; the debug aperture is gone (KTRW notes + Apple's
  `effective-production-status-ap` gate). Any A12+ PPL bypass (dmaFail,
  momentarius, Titan, badRecovery) is a *page-table* primitive and does not
  help against KTRR's physical-fetch rule.

---

## 3. Where the "already locked" measurements come from (synthesis)

**3.1 IORVBAR is written by iBoot once and re-written by the AOP on every
wake** **[P]**. pongoOS: on A9+ the deep-sleep relock is the reconfig engine's
job; the IORVBAR value comes out of the event-7 (`AOP_DDR_AWAKE_POST`) command
sequence that lives in locked AOP SRAM. So:
- our PMP-at-P0 sample (`0x033e8001`, lock=1) is *after* the reconfig engine
  installed the locked value — the AP never sees an unlocked register;
- the only pre-lock IORVBAR window is inside the AOP's own command execution,
  which post-lock code cannot reach;
- event-7 *editing* after `AOP_SRAM_LOCK_SET` is refused (`0x13`) **[M]** and is
  not a candidate.

**3.2 The lock bit is not a fuse** **[P]**. It is a bit iBoot ORs into the
register; pongoOS removes it by patching one instruction. This is why
"unlocked IORVBAR" is a *boot-chain* property, and also why nothing in EL1 can
clear it.

**3.3 KTRR state on the AMCC side is one-shot per boot; on the core side it is
per reset** **[P]+[B]**. The AMCC `rRORGNLOCK` has no reset-clearing path in
the kernel; the core-side MSRs are re-written by the reset vector on every
reset (the only per-reset writer we found). Our "reset clears KTRR" premise is
therefore correct *only* for the interval before `+0x468`, which the vector
itself defends.

---

## 4. What public history says about our two big negatives

| Our negative | Public parallel | What it means |
| --- | --- | --- |
| AMCC rejects GFX locked-range store (mode 54) | dmaFail: CTRR write "rejected by AMCC"; dmaFail is a PPL bypass, not a KTRR bypass **[P]** | Cache/requester poisoning cannot beat the RoRgn. Only a *different* protection domain (PPL on A12+) made it useful, and A10 has none. |
| `__pinst` / kernel text not writable, fetch rule blocks DRAM code | Yalu needed an *accidental* executable `msr ttbr1_el1`; iOS 14.1 wraps it in `check_instruction` **[P]+[S]** | Even an AMCC bypass must also patch the guard constant (in another protected segment) — or the core spins. A one-shot write primitive is not enough. |
| EDITR accepted but `EDSCR.ERR` every instruction | KTRW: A10 registers "partially functional"; `+0x024` reads 0 on our unit **[P]+[M]** | The A10 debug block is a reduced implementation on production silicon, not a permissions problem. |

---

## 5. Ranked transferable mechanisms

Probabilities are *my* estimate for "this yields the required pre-KTRR CPU0
redirect into retained m1n1, inside this project's constraints". Each item names
the smallest decisive test that does not require new code from this lane.

### R0. Is the reset-vector page inside the AMCC RoRgn? — 5 % yes-it-is-outside, but the cheapest decisive read in the whole lane

- **Mechanism if outside.** `LowResetVectorBase` is ordinary DRAM at
  `gPhysBase+0x134000`. It is *outside* the MMU KTRR range by construction
  (that range is what the vector itself installs) and it is entered with the
  MMU off, so a 4-byte store to `reset_vector` (+0x400) or to the page entry
  (+0x0) is executed with no fetch check at all. The mode-53 primitive already
  proves a Fender/GFX-requester store to a chosen ordinary PA; the PTE's target
  PA would simply be `gPhysBase+0x134400` instead of the scratch page, and the
  payload one instruction: `b <m1n1 physical entry>` (or a 2-instruction
  `adrp/br`). Next CPU0 reset (state L → idle reset) enters m1n1 with KTRR
  still clear and the MMU off. Nothing is repopulated: IORVBAR points at the
  image, not at a per-reset copy **[B]**.
- **Why it is almost certainly closed.** Apple's invariant is "IORVBAR must
  point to memory within the RoRgn" **[P]**, and the KTRR/AMCC base is anchored
  at `gPhysBase` with an offset small enough to include `__TEXT_EXEC`
  (file offset `0x124000`), which is *below* the vector.
- **Why it is still worth one read.** It is the only mechanism in this lane
  that needs no debug unit, no DFU, no boot-chain patch and no new primitive —
  just one AMCC register read plus, if the answer is surprising, one existing
  mode-53 flight. It also settles lane 1's open T2 question, and it is *not* a
  reopening of the closed "AMCC locked-range write": that verdict was for a PA
  inside the range; this asks whether this specific page is outside it.
- **Smallest decisive test.** `rRORGNBASEADDR/ENDADDR/LOCK` through the AMCC
  aperture (`amcc_base + 0x7e4/0x7e8/0x7ec`, values are page offsets relative to
  `gPhysBase`) and compare with `0x134400 >> 14 = 0x4d`. If
  `BASE > 0x134000/0x4000` and the page is below `END`, the idea is dead.
  Same-session, read-only; no flight needed for the verdict.

### R1. Demoted boot + KTRW-shaped reset capture, in the same session — 25–35 %

- **Mechanism.** One DFU boot with checkm8 demote (`palera1n -d`, or
  `ipwndfu --demote`) so the AP's production bit is clear for that boot. XNU
  then maps and unlocks the documented CoreSight windows itself
  (`effective-production-status-ap == 0` → `coresight_debug_enabled = TRUE`)
  **[S]**. With our kernel RW, re-run the reset-halt capture at the *documented*
  cpu0 addresses (`0x202010000` debug / `0x202040000` halt) and test one
  `nop` through `+0x084`; if instructions execute, use the reduced form (no
  single-step is implemented) — halt at reset, then either a one-instruction
  `EDITR` branch stub (`movz/movk xN, <m1n1 PA>; br xN`) or, if only data
  registers work, write `DLR_EL0`/`ELR_EL1` and restart.
- **Why it is plausible.** It separates the two remaining explanations from
  `a10-debug-inbound-20261127.md` §3.3: Y1 (production fuse) versus Y2/Y4
  (core pairing / missing enable). It is the only test that can distinguish
  "production-fused" from "architecturally reduced". It also reuses the exact
  demote path the project already lists as P6.
- **Honest limits.** Demote is per boot. Even on success, the *warm* property
  lasts only for that boot; a cold reboot returns to production. And it needs
  one DFU cycle, i.e. an owner-visible physical action.
- **Smallest decisive test.** Boot demoted; read `0x2102bc000` (expect
  `0x286` with bit 0 clear), `0x202010fb8` (expect `0xf`), `0x202010314`;
  `w64 0x202040000 = 0x80000000`, wait ack, `w32 0x202010084 = 0xd503201f`,
  read `0x202010088`. Pass = instruction-register bit 24 with error bit 6
  clear. One reboot worst case.
- **If it passes**, the ordering to test next is: halt-at-reset with
  `0x202040000` (documented) instead of the `0x202240000` alias, then the
  branch stub. If the stub executes, m1n1 is one flight away.

### R2. `DBGWRAP` bit 29 armed together with bit 26, followed by a *real* reset — 10–15 %

- **Mechanism.** KTRW arms `1<<29` and, at restart, uses `1<<30 | 1<<26`
  ("disable reset"). Our runs wrote bit 29 and then *waited*; they did not
  combine 29 with 26 or 27 before the core actually reset, and bit 29 alone
  produced a state-R bus error on `+0x084`. If the halt-at-reset only arms
  when the no-power-down/no-reset companion is also set, the current
  conclusion ("halt at reset is unusable") is premature.
- **Why the probability is low.** `a10-debug-inbound` run 1 (bit 27 set, 29
  kept) killed the phone at restart, and `+0x314=0x211` in state R says the
  core is powered but the inbound registers are refused — consistent with "the
  core side of the unit is not live", which a companion bit may or may not fix.
- **Smallest decisive test.** In one session, with CPU0 idle and a spin thread
  on CPU1: `w64ED+0xfb0=0xc5acce55`, `w64 HALT = (1<<29)|(1<<26)`, then trigger
  a genuine deep-idle reset (system sleep, or PMGR core power-down), then read
  `HALT` and `+0x314` before touching `+0x084`. Pass = bit 28 set (ack) and
  bit 29 still armed after the reset. Only then do the `nop` test.

### R3. A *new* requester that bypasses the AMCC entirely (lane 4/6 hand-off) — 8–12 %

- **Mechanism.** Not cache poisoning (closed). The remaining classes are
  requesters that reach DRAM without AMCC's write filter: the AOP's
  S2R/DDR-restore path, a DRAM-controller maintenance/scrub path, or a
  device whose writes are attributed as "AMCC-internal". Public precedent is
  thin: checkm8-era work used SecureROM, not runtime requesters.
- **Critical constraint this lane adds.** Even a successful RoRgn write is not
  enough: because of `check_instruction`, the payload must patch **both**
  `__pinst` and the guard constant in `__TEXT_EXEC` (`0xd65f03c0d5182020` for
  `msr ttbr1_el1; ret`) in the same power-on window, before any core runs the
  guard. That raises the bar from "one write" to "two segments, atomically".
  Combined with the already-proven MMU fetch rule, I would fund this only if a
  requester can demonstrate a *read-back* of an RoRgn word it wrote.
- **Smallest decisive test.** Read `rRORGNBASEADDR/ENDADDR/LOCK` through the
  AMCC aperture (`amcc_base + 0x7e4/0x7e8/0x7ec`) from the exploit, confirm the
  range covers the vector page, then attempt a single 4-byte write of the
  *existing* value to `__LAST` via the candidate requester and read it back.
  Same-value writes are the only safe form.

### R4. Hardware debug port (SWD/JTAG) — 3–5 % that production silicon exposes it, ~100 % if it does

- **Mechanism.** Bonobo/OpenOCD over the debug port; halt the core at reset,
  set PC to m1n1, run. No KTRR/AOP dependency at all.
- **Smallest decisive test.** Non-destructive: read the SWD IDCODE
  (`0x4ba02477`) at the test pads. Requires opening the phone; owner decision,
  out of scope for a device-free lane.

### R5. AOP/reconfig as the redirect owner — <3 %

- **Mechanism.** Let the reconfig engine install our vector (event-7 slot
  rewrite). Closed after `AOP_SRAM_LOCK_SET` **[M]**, and the only other writer
  is iBoot (cold). Public source confirms the tables are in locked AOP SRAM on
  A10 and that the lock is a one-bit, one-way register. Recorded so nobody
  re-derives it a third time.

### R6. IORVBAR-side games (unlocked window, alternate address) — <2 %

- **Mechanism.** Any way to get an unlocked IORVBAR without a boot-chain patch.
  §3.2 says the lock is software and one-way; the AOP writes it before the AP
  starts. Only a boot-chain patch reopens it.

### Not ranked (structurally impossible or already closed)

- Pre-lock writable-data branch: §1 (only a hang flag).
- VBAR/MDSCR breakpoint capture: §2.3 (VBAR reloaded from RVBAR; KDE panics).
- `__pinst` exec + AMCC write without guard patch: §2.1/§5 R3.
- PPL/dmaFail/momentarius as KTRR solutions: §2.5/§2.6.
- SEP: out of scope.
- Post-lock private-page execution, direct EDITR, late IORVBAR: ledger.

---

## 6. Exact differences that must be respected when porting a write-up

| Item | A9 (j71t) | A10 (D101, target) | A11 | A12+ |
| --- | --- | --- | --- | --- |
| Integrity | EL3 KPP / WatchTower, periodic | KTRR v1 (MMU + AMCC) | KTRR v1 + APRR | CTRR + PPL |
| IORVBAR | `0x202050000`/`0x202150000` → TZ1 (KPP) | same addresses → XNU `LowResetVectorBase` | `0x208450000` + E-cores | `0x211050000` + E-cores |
| KTRR MSRs | absent | present, reset-vector writer at image offset `+0x13445c` | present, inline in vector | replaced |
| Debug ED/UTT | `0x202010000` (partial) | `0x202210000`/`0x202240000` (alias slot 2; DT says `0x202010000`) | DT base works | closed |
| APRR | no | old permission regs only (`s3_4_c15_c2_0/1`) | yes | yes |
| PAC/PPL/EL3 | no EL3 | no PAC, no PPL, no EL3 | PAC (A11b?) / APRR | PAC + PPL |
| Sleep relock owner | AOP reconfig (A9+) | AOP reconfig, event 7 | reconfig + AOP_CFG_LOCK | reconfig + AOP_CFG_LOCK |

---

## 7. Cross-lane hand-offs (one line each)

- **Lane 1 (reset-vector/IORVBAR ordering):** the vector is at image file
  offset `+0x134400` (PA `gPhysBase+0x134400`); KTRR lock at `+0x134468`;
  verify live IORVBAR == `gPhysBase+0x134400 | 1`; second lock site at
  `0xfffffff007271ee0`. Please answer §5 R0 in the same session as T2.
- **Lane 2 (AOP/reconfig/event-7):** pongoOS documents the A10 geometry and the
  fact that the reconfig engine (not iBoot) restores IORVBAR on wake; this
  explains "already locked at P0" without a new measurement.
- **Lane 3 (debug/CTI/DAP):** the documented per-CPU windows
  (`0x202010*/0x202110*`, halt `0x202040000/0x202140000`) are distinct from the
  alias we test; demoted boot (§5 R1) is the only way to separate production
  fuse from reduced implementation; `+0x024` reading 0 matters.
- **Lane 4/6 (other requesters / cache):** any RoRgn write must also patch the
  `check_instruction` guard constant, else the core spins; dmaFail's CTRR
  rejection is the same verdict as mode 54.
- **Lane 8 (pre-KTRR data pointers):** there are none outside the protected
  range on this build; the only writable pre-lock read is a hang gate at
  `0xfffffff0077d0e98`. Don't spend a flight.

---

## 8. Falsifiers — what would change these rankings

- If a demoted boot still gives `EDSCR.ERR` on a `nop`, then the A10 debug
  block is architecturally reduced (Y1) and R1/R2 collapse; only R3/R4 remain.
- If `+0x024` accepts a value other than 0 in state L on a *demoted* boot,
  single-step exists in that configuration and KTRW's exact loop becomes
  available.
- If an AMCC word can be written and read back by any requester, R3 jumps to
  the top (but the dual-segment guard patch still has to be atomic).
- If IORVBAR is ever observed unlocked by an AP-side reader, §3 is wrong and
  R6 becomes live.
- If `gPhysBase + 0x134400` does not match the live IORVBAR, then this
  kernelcache's vector is not the one executed (wrong build/slide assumption)
  and every conclusion in §1 must be re-derived.

---

## 9. Sources

Primary (Apple / vendor source):
- XNU 7195.141.2 (iOS 14 era), `osfmk/arm64/start.s` (reset vector, `start_cpu`,
  `common_start`), `osfmk/arm64/pinst.s` (`check_instruction`, `__pinst`),
  `osfmk/arm64/dbgwrap.c` (halt + EDITR + EDPRSR/OSLK + MA/ERR),
  `osfmk/arm64/cpu.c` (`effective-production-status-ap`,
  `coresight_debug_enabled`, sleep-path `DBGLAR`/`DBGPRCR`),
  `osfmk/arm64/machine_routines_asm.s` (`update_mdscr` KDE panic),
  `osfmk/arm64/amcc_rorgn.h`. https://github.com/apple-oss-distributions/xnu
- pongoOS `src/boot/patches.S` (IORVBAR geometry, `iorvbar_yeet`,
  `recfg_yoink`, A10 AOP SRAM lock addresses) and `src/boot/stage3.c`.
  https://github.com/checkra1n/PongoOS
- Apple Platform Security, Kernel Integrity Protection (KIP v1).
- Offline RE of `build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`
  (this lane; listings in §1).

Public research:
- Siguza, "KTRR" (2018) — https://blog.siguza.net/KTRR/ ; "APRR" (2019) —
  https://blog.siguza.net/APRR/
- Brandon Azad / Project Zero, "KTRW: The journey to build a debuggable
  iPhone" (2019) —
  https://googleprojectzero.blogspot.com/2019/10/ktrw-journey-to-build-debuggable-iphone.html
  and https://github.com/googleprojectzero/ktrw (source facts in §2.2)
- Project Zero, "A survey of recent iOS kernel exploits" (2020) — KTRR
  twice-bypassed note, LucaIan Beer debugger —
  https://googleprojectzero.blogspot.com/2020/06/a-survey-of-recent-ios-kernel-exploits.html
- Kaspersky, 37C3 "Operation Triangulation" —
  https://media.ccc.de/v/37c3-11859-operation_triangulation_what_you_get_when_attacking_iphones_of_researchers
- The Apple Wiki, "dmaFail" (CVE-2023-38606, A12–A14, CTRR write rejected by
  AMCC) — https://theapplewiki.com/wiki/DmaFail
- Dopamine 2.x `dmaFail`, `momentarius` —
  https://github.com/opa334/Dopamine
- Alfie CG, Trigon series (CVE-2023-32434), A10 part 1 and part 2 —
  https://alfiecg.uk/2025/03/01/Trigon.html ,
  https://alfiecg.uk/2025/07/16/Trigon.html
- lambdaconcept, Bonobo T8010 OpenOCD config —
  https://raw.githubusercontent.com/lambdaconcept/bonobo-configs/master/t8010.cfg
- Project Sandcastle (Linux on iPhone 7) — https://projectsandcastle.org/

Project measurements reused (not re-flown):
- `docs/kpp/experiments/a10-ktrr-locked-20261126.md` (§1 answer, §4 two ranges,
  §8 iBoot IORVBAR lock, §11 debug dump)
- `docs/kpp/experiments/a10-debug-inbound-20261127.md` (states L/R/N, EDSCR
  decoding, `+0x024` reads 0, `+0xfb8=0xf`, production fuse lock)
- `docs/kpp/experiments/a10-aop-sleep-entry-20261210.md` (event-7 slots,
  `AOP_SRAM_LOCK_SET`, P0 IORVBAR already locked)
- `docs/kpp/A10-WARM-JUMP-LEDGER.md` (mode 51/53/54/55, ROP0, EDITR, PMP)
