# A10 debug-entry state and instruction-transfer semantics (Lane 04)

Date: 2026-12-23. Target: iPhone9,3 / D101AP / T8010 (A10), iOS 14.1 18A8395.
Scope: research only; no phone, payload, build, service, source or ledger change.
Lane 04 is deliberately independent of lane 03: this report does not try to solve
the Hurricane/Zephyr physical-core binding. It studies debug-entry state,
ITR/DTR/memory-access semantics, breakpoint and OS-lock events, and what Arm
does and does not guarantee.

Labels: **[M]** existing measurement re-read here; **[M-log]** existing retained
log not previously cited in the ledger (provenance below); **[B]** exact local
binary; **[S]** public Apple source (supporting, not identical build); **[ARM]**
public Arm specification; **[I]** inference; **[U]** unknown.

## Evidence identity and one overlooked retained measurement

- Kernelcache `build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`
  SHA-256 `ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419`,
  image base `0xfffffff00564c000`, verified through shared Ghidra `:8784`
  `get_program_info`.
- `third_party/xnu-8796.141.3` is newer supporting source, not the exact
  kernelcache. Exact kernelcache addresses below are from `:8784`.
- Existing retained log `build/kpp/a10-aop-trigon/logs/selector-postboot-1797041107.txt`
  (SHA-256 `43492d64e4bbba0255f21dc1c162357562be317e025dfe38cc4a0967376dda56`),
  copied inside `build/kpp/a10-el1-editr/logs/selector-20261212T094625Z/a10-ops.log`
  (SHA-256 `3c61d5f3909cb9d862e67f9ba595c4450067b9654520967cf1425b162bf5f2bf`),
  contains the `cmd_lab` result block (`lab start, forced cluster state 1`).
  It is not recorded in the ledger or in the older debug reports. I treat it as
  existing retained evidence, not as a new flight; its structure matches
  `cmd_lab` in `tools/ios-kpp-probe/a10-krw.m`. It materially updates several
  older claims.

## 1. What this v8.0 unit actually exposes

All raw values below are existing measurements from
`a10-ktrr-locked-20261126.md:3007-3049` and the retained `lab` block unless noted.

| Register (offset) | Raw value | Decode [ARM] |
| --- | --- | --- |
| EDDEVARCH (`0xFBC`) | `0x09106a15` | PRESENT=1, REVISION=0, ARCHVER=`0x6` (Armv8.0 debug architecture), ARCHPART=`0xA15` (Armv8-A debug). Not v8.2/v8.4. |
| EDDEVTYPE (`0xFCC`) | `0x15` | SUB=1, MAJOR=5: debug logic in a PE. |
| EDDEVID (`0xFC8`) | `0x01000000` | AuxRegs=1 -> EDACR (`0x094`) implemented; DebugPower=0 -> FEAT_DoPD not implemented; PCSample field=0. |
| EDDEVID1 (`0xFC4`) | `0x2` | HSR=0 -> **EDHSR not implemented**; PCSROffset=2. Contradicts EDDEVID.PCSample=0; do not rely on EDPCSR as a PC readback. |
| EDLSR (`0xFB4`) | `0x1` | SLI=1 (software lock implemented), SLK=0 (unlocked after EDLAR key). |
| DBGAUTHSTATUS (`0xFB8`) | `0xF` | NSID=3 (non-secure invasive implemented+enabled), NSNID=3 (non-invasive enabled); SID/SNID=0 (no secure state). Halting is allowed for NS. |
| EDACR (`0x094`) | writes `0xffffffff`, reads back `0xffffffff`, restored 0 [M-log] | Auxiliary control register exists and is fully RW. All ones plus a NOP still produced EDSCR.ERR; it is not a documented ITR enable. |
| EDSCR (`0x088`) state L pre-write | `0x03053d13` | ITE=1 (bit24), PipeAdv=1 (bit25), ITO=0, ERR=0, MA=0, HDE=0, TDA=0, EL=1 (bits9:8=01), RW=1111 (AArch64 all levels), NS=1, SDD=1, STATUS=`0x13` external debug request. |
| EDSCR state L post-EDITR | `0x03053d53` | Only ERR (bit6) changed. ITE still 1, ITO=0, TXfull/RXfull=0, MA=0, HDE=0, STATUS still `0x13`. |
| EDSCR state R | `0x01053d27` [M] | ITE=1, ERR=0, MA=0, HDE=0, EL=1, STATUS=`0x27` reset catch. |
| EDSCR CWRR catch | `0x01053d27` [M] | Same reset-catch status. |
| EDSCR running | `0x02013c02` [M] | STATUS=`0x02` non-debug, PipeAdv=1, ITE=1 (UNKNOWN/WI outside Debug state), ERR=0. |
| EDPRSR (`0x314`) | `0x211` [M] | PU=1, HALTED=1, EPMAD=1 (bit9, external PMU access disabled; not core-debug auth); OSLK=0, DLK=0, EDAD=0, SR/SPD/R=0. Common in state L and state R after OSLAR clear. |
| EDPRSR state R before clear | `0x2bb` / `0x2b1` [M] | Adds SR=1/SPD=1 (sticky, read-clears), OSLK=1 (bit5), EDAD=1 (bit7). External OSLAR write 0 read back `0x211`. |
| EDPRSR CWRR catch | `0x219` [M] | Adds sticky SR=1; OSLK stayed 0 (Warm reset; OSLK resets to 1 on Cold reset only [ARM OSLSR_EL1]). |
| EDPRSR running | `0x201` [M] | PU=1, EPMAD=1; HALTED=0; OSLK=0. |
| EDESR (`0x020`) | `0x2` [M] | RC=1: reset-catch event pending; OSUC=0. |
| EDDFR low (`0xD28`) | `0x10305f06` [M] | ID_AA64DFR0 view: DebugVer=`0x6` (Armv8.0 debug), TraceVer=0, PMUVer=F (IMP DEF), BRPs field=5, WRPs field=3. XNU's `machine_cpuid.c` maps BRPs+1/WRPs+1 to 6 breakpoints/4 watchpoints. Caveat: BRPs is the highest context-aware index when ID_AA64DFR1.BRPs=0, not by itself a clean count register; EDPFR/EDDFR1 values in the raw dump do not expose an unambiguous independent count. |

### EDECR: correction of an unsupported negative

H9.2.28 (FEAT_DoPD not implemented, which EDDEVID `DebugPower=0` confirms)
defines EDECR (`0x024`) as RW in the Debug power domain with fields OSUCE bit0,
RCE bit1, SS bit2. Every retained A10 receipt found writes **only zero** to
`0x024` (e.g. `a10-ktrr-locked-20261126.md:3032`), then reads 0. That proves
nothing about nonzero fields. The repeated statements that EDECR is "missing"
or that single-step/OS-unlock catch are not implemented
(`lane7-historical...:214`, `swarm2-historical-methods...:275`) are not
supported by the measurements. A nonzero readback test has not been captured.

However, this does **not** mean an EDECR write was never implemented:
`tools/ios-kpp-probe/a10-krw.m:4665-4776` already contains `cmd_step`, which
writes `EDECR=4` (SS), restarts in a loop, and can probe a NOP after each
restart (`cmd_step <nsteps> [every]`). It is not a new proposal. Its source
records no EDECR readback and no assertion on EDSCR.STATUS/EDESR; bounded
searches of `build/kpp/a10-el1-editr/logs`, `build/kpp/a10-aop-trigon/logs`,
and `build/kpp/iphone7` for `step start`, `held at reset (power status`,
`nop test after`, `nop ran clean after step`, `stepping off, restarting`
found no retained receipt. Historical execution is therefore **unknown**, not
a verified clean flight and not an established negative.

### Breakpoint registers: unresolved, not closed

The standard external map places DBGBVR<n>_EL1 at `0x400+16n` (64-bit, two
32-bit words) and DBGBCR<n>_EL1 at `0x408+16n` [ARM H8.6]. In the retained
`lab` block, `w32 0x400 = 0x1000; r32 0x400` returned 0 with no bus fault. But
that write occurred with EDSCR.ERR still 1 from the preceding NOP test (the
same is true of the `0x080 = 0x12345678` test). H4.4.4 only explicitly makes
ERR block EDITR/DTR writes; it does not specify blocking DBGBVR. Either way the
result is not a clean access-admission test, and no conclusion about 6
breakpoints/4 watchpoints being usable externally should be drawn from it.

## 2. Instruction-transfer semantics and corrections

### 2.1 EDSCR.ERR / ITE: what the state L result actually means

- In state L, EDSCR is halted (`EDPRSR.HALTED=1`), powered, non-secure,
  EL1/AArch64, OSLK=0, DLK=0, EDAD=0, SW lock unlocked, ITE=1, ITO=0, MA=0,
  ERR=0. A 32-bit write to EDITR (`0x084`) is accepted by the fabric and leaves
  ERR=1, ITE=1, ITO=RXO=TXU=0.
- H4.3.1: an external write to EDITR triggers execution of the instruction
  when the PE is in Debug state. H4.4.4: ERR is set on any exception taken
  from Debug state or on a signalled overrun/underrun on DTR/EDITR. When ERR=1
  further external EDITR/DTRRX writes are ignored and DBGDTRTX reads have no
  side effects. ITO is the flag for ITR overrun (`Halted && (ITE==0 ||
  MA==1)`, H4.4.3 Table H4-2). H4.4.4 also notes `EDRCR.CSE` (clear error)
  while halted has CONSTRAINED UNPREDICTABLE effect if ITE=0; with ITE=1
  (measured) CSE clearing ERR works (observed via `0x090=0xc` and repeated
  before-NOP readings of ERR=0).
- Therefore `ERR=1` with `ITO=0`, `RXO=0`, `TXU=0`, `MA=0` is either the
  architectural signature of an exception taken in Debug state (H2.4.7.2:
  SPSR/ELR/DLR/DSPSR corrupted, ERR=1), or an undocumented implementation
  refusal that sets ERR directly. The earlier claim that ITE never dropping to
  0 proves "never consumed" is an over-reading: Arm does not require an
  external observer to see ITE=0 between write and immediate consumption.
- Arm does not provide an "instruction transfer disabled" bit. H2.4.2.1.2
  lists NOP, MOVZ/MOVK, MRS/MSR (including DTR transfers), DCPS/DRPS etc. as
  unchanged or defined in Debug state. At EL1, the tested NOP, `mov x0,x0`,
  `movz`, `msr dbgdtr*`, `mrs x0, dlr_el0`, `DCPS1` and `mrs x0,dbgdtrrx_el0`
  are legal instructions. The retained lab block confirms all of these still
  give ERR=1 after CSE clears ERR, including the case where CSPA (writing
  `0x090=0xc`) also cleared PipeAdv. Repeated failure of NOP/MOVZ is therefore
  not a conforming "instruction raised an ordinary exception" sequence: an
  Illegal Execution state exception clears PSTATE.IL in H2.4.7.2 and could
  cause at most the first failure, not every one after ERR clear. The A10
  behavior is either an undocumented core/fuse gate, a broken implementation,
  or a hidden condition not represented in EDSCR/EDPRSR.

### 2.2 Inbound DTR versus ITR and Memory access mode

- Offset `0x080` is DBGDTRRX_EL0 (host-to-target data), not ITR. In normal
  access mode a write fills DTRRX and sets RXfull (bit30) only if ERR=0;
  reads return the last written word and do not change RXfull [ARM H4.3.1].
  H4.4.4 says writes to DBGDTRRX are ignored while ERR=1. The `lab` test of
  `0x080` was made with ERR=1, so its readback 0 is **inconclusive** and is
  not evidence about DTR admission. Even with ERR=0, DTR is only a data
  channel; reading it in the core needs `MRS DBGDTRRX_EL0` through EDITR,
  which is the broken instruction path. It does not steer PC or registers.
- EDSCR.MA (bit20) memory access mode is a different mechanism [ARM H4.3.2],
  enabled only in Debug state; external writes to DBGDTRRX cause the
  equivalent of `MRS X1,DBGDTRRX_EL0; STR W1,[X0],#4`, external reads of
  DBGDTRTX cause the equivalent of `LDR W1,[X0],#4; MSR DBGDTRTX_EL0,X1`;
  EDITR writes generate an overrun error (ITO), and data aborts set ERR and
  write ESR_ELx/FAR_ELx. It still executes fixed instructions under the
  Debug-state execution engine; it is not a PC-write.
- In state L, X0 is `0x4545010167670101` (the second permission-register
  constant left by reset vector instructions +0x41c..0x42c), not a valid RAM
  address. Any MA LDR/STR would therefore data-abort if it executed, setting
  ERR; with ERR/ESR unreadable, that is observationally indistinguishable
  from the present refusal. MA in state L is not a decisive diagnostic or a
  primitive. It becomes useful only if a state with controlled X0 (e.g. a
  breakpoint/HLT state) exists.
- EDSCR.MA is forced to 0 on entry to Debug state and ignored in Non-debug
  state (H9.2.48); there is no persisted MA=1 from before an external halt.

### 2.3 ESR_EL1 / FAR_EL1 after a debug-state fault

H2.4.7.2 says an exception taken in Debug state reports its syndrome using the
target EL's registers (for AArch64: ESR_ELx and FAR_ELx), sets EDSCR.ERR=1,
makes SPSR_ELx/ELR_ELx and DLR/DSPSR UNKNOWN, and clears PSTATE.IL. ESR_EL1
reset behavior on Warm reset is UNKNOWN. There is no external memory-mapped
mirror of ESR_EL1 or FAR_EL1: EDESR is only pending-event status, EDWAR only
records watchpoint addresses, EDHSR is not implemented here (EDDEVID1=0x2),
and EDPCSR use is ambiguous in the ID fields.

Consequently the ledger's "read CPU0 ESR_EL1/FAR_EL1 afterwards" proposal
(`A10-WARM-JUMP-LEDGER.md:311-313`) has no demonstrated read path. Reading it
requires the target core itself to execute `MRS xN, ESR_EL1/FAR_EL1`; EDITR
is exactly what fails. Restarting after an exception cannot reliably return
to a known reader because DLR/DSPSR/ELR/SPSR become architecturally UNKNOWN,
and a Warm reset/reset vector or any intervening EL1 exception can overwrite
or invalidate ESR_EL1 (reset UNKNOWN). A meaningful ESR/FAR experiment would
first need an independent, verified instruction-execution path or a
reset-retained, sentinel-initialized ESR_EL1 plus a known post-restart reader;
neither exists. Likewise, an unverified raw ESR value could be stale from an
earlier kernel exception. This is a negative finding, not a candidate.

### 2.4 EDSCR.HDE and MDSCR_EL1.HDE: correcting the breakpoint proposal

MDSCR_EL1.HDE (bit14) is only an indirect save/restore view of EDSCR.HDE
while OSLSR_EL1.OSLK==1; when OSLK==0 it is read-only and software must treat
it as UNK/SBZP [Arm MDSCR_EL1; H9.2.48]. A raw EL1 write
`MDSCR_EL1 = HDE|KDE` with OS lock clear cannot set EDSCR.HDE. Moreover
H2.2.3 says MDSCR_EL1.MDE is ignored when deciding whether a breakpoint enters
Debug state; the conditions are **EDSCR.HDE==1, halting allowed, OSLK==0**.
KDE only enables self-hosted debug exceptions, not halting.

The correct small control is a direct external write to EDSCR bit14
(`0x4000`). The retained lab block already measured this in state L with
OSLK=0: after writing bit14, EDSCR read `0x1057d13` before the NOP probe
(bit14 set, ERR clear) and `0x1057d53` after (ERR set); PipeAdv was already
cleared by the earlier CSPA write. Thus HDE is writable/readable and by itself
did not change the state-L ITR refusal. The same direct-write path is the
valid basis for a real Breakpoint-entry test (candidate 3).

Additional correction: lane 3 C4 proposed DBGBCR0=`0x1E5` calling PMC=`0b10`
privileged. In Arm's PMC encoding (bits[2:1], HMC=0/SSC=0) `0b01` is
privileged/EL1 only and `0b10` is user/EL0 only. EL1-only address match is
`BAS=0xF` + `PMC=01` + E=1 = **`0x1E3`**; `0x1E5` is EL0-only. Also the
pre-lock reset vector executes at its physical address while MMU off (Dlr
expectation `phys(...)` in existing code and log), so a breakpoint targeting
the reset vector must use the live IORVBAR-derived physical address, not the
high kernel virtual address.

### 2.5 cmd_step reconciliation and exact proof of a Halting-Step state

`cmd_step` is an existing implementation of the EDECR.SS control, not a new
mechanism. Its sequence is: arm UTT halt-after-reset (`H=1<<29`), wait for
HALTED; unlock EDLAR and write OSLAR=0; write `EDECR=4`; loop N times writing
UTT bit30 restart, polling EDPRSR for SDR bit11 and HALTED bit4, sampling
EDSCR, optionally writing an EDITR NOP and on pass reading x0/DLR/SCTLR;
finally write EDECR=0 and restart. It does **not** read back EDECR, and it
does **not** require EDSCR.STATUS to be a Halting-Step status. It treats any
re-halt with SDR+HALTED as a step. Thus its absence of a receipt is not a
clean negative for Candidate 1, and a hypothetical run whose sampled EDSCR
was `0x27` or whose NOP hit L2 rejection would not test the Halting-Step
state.

Reset Catch / UTT bit29 can preempt or mimic a step in this flow:
- Arm H2.2.5 ranks Reset Catch (priority 1) above Halting Step (priority 3);
  Reset Catch is taken before the reset-vector instruction executes.
- H3.7: a Reset Catch event has DLR at the reset vector, sets EDESR.RC=1, and
  would re-enter Debug state with EDSCR.STATUS=`0x27` (measured on this A10:
  `0x01053d27`, EDESR=`0x2` RC=1). It is cleared on exiting Debug state, and
  H3.2.4.6 says a reset with EDECR.SS=1 also enters active-pending and sets
  EDESR.SS from EDECR.SS on reset. A stale or still-requested UTT bit29/RCE,
  or any new reset, can therefore produce a HALTED+SDR+EDESR.SS combination
  without any instruction retiring (or can preempt the Halting Step).
- H8.8 also resets EDESR.SS to EDECR.SS on Warm reset when FEAT_DoPD is not
  implemented, so EDESR.SS=1 alone is not proof that an instruction stepped.
- The exact proof of a distinct Halting-Step entry is all of:
  1. before restart, EDSCR.ERR=0, ITE=1, OSLK=0, EDECR=4 was written **and
     read back with bit2=1**, EDECR.RCE=0/OSUCE=0, and any pending
     EDESR.RC/OSUC is cleared (EDESR.RC=0); clear/cancel UTT bit29 and ensure
     H bit31=0 so no new Reset Catch/external request is armed;
  2. at re-entry, EDSCR.STATUS low6 is a Halting-Step value (`0x1B` normal or
     `0x3B` no-syndrome for the MSR step; `0x1F` exclusive is not legal for
     an MSR), explicitly **not** `0x27` Reset Catch, `0x13` external request,
     `0x07` breakpoint, `0x23` OS-unlock catch or `0x02` running; ERR=0;
     EDESR has SS=1, RC=0 and OSUC=0 (read before any W1C);
  3. if ITR is then proven to work, injected `MRS DLR_EL0` shows the reset
     vector physical address +0x404 (one retired instruction), not +0x400
     (Reset Catch) and not a post-lock address; `MRS SCTLR_EL1` shows
     `M=0`. Without ITR, the external state proof is status+EDESR+EDECR
     readback; EDPRSR.HALTED/SDR alone is not sufficient.

## 3. Existing negative coverage, summarised

Already closed by receipts (do not repeat as new):

- Fabric admission: GFX/Fender exact 4-byte Device PIO to CPU0 EDITR rejected
  by L2 (`addr map hole/size mis-match from snoop`); SmartIO same after
  Fender publication; AP/CPU1 in CWRR reset catch rejected; AP EL1/EL0 and
  AOP/PMP writes in state L accepted by fabric and set EDSCR.ERR.
- State-L/state-R/CWRR catch EDITR results: state L accepted->ERR, state R
  and CWRR status `0x27` rejected at L2; IORVBAR stays locked during state L
  and CWRR. Lane 03's physical-core binding and busy-core conflict remain
  unresolved here and are not duplicated.
- Retained lab block measured in state L (`EDPRSR=0x211`, cluster state 1):
  - baseline NOP, OS-lock clear, `0x090=0xc` (CSE|CSPA), `mov x0,x0`, `DCPS1`,
    `mrs x0,dbgdtrrx_el0`, EDSCR.OSLK clear, EDACR all ones, all still ERR=1;
  - EDSCR bits 14 (HDE), 21 (TDA), 23:22 writable/read-back; NOP still ERR=1;
  - EDPRCR (`0x310`) values 1, 8, 9 read back exactly; claim tags
    (`0xfa0=0xff`, `0xfa4=0xff`), HALT bit26 (low half `0x94000000`),
    HALT bit31/30/29 earlier tested; none changed ITR result;
  - `0x080` and `0x400` rows were executed with ERR=1 already set; as argued
    above they are not clean tests of DTR or DBGBVR/BCR.
- Fixed pre-lock reset vector [B]: `0xfffffff007138400` bytes `9f1010d5`
  (`msr oslar_el1,xzr`), +0x404 `df4f03d5` (`msr DAIFSet,#0xf`), +0x45c
  `71f21cd5` (`msr s3_4_c15_c2_3,x17`, KTRR lower), +0x460 `93f21cd5`
  (`msr s3_4_c15_c2_4,x19`, KTRR upper), +0x464 `310080d2` (`mov x17,#1`),
  +0x468 `51f21cd5` (`msr s3_4_c15_c2_2,x17`, KTRR lock). Once CPU reset runs
  past +0x468, the core KTRR range is locked; public KTRW/Project Zero states
  that this lock is one-way until core reset and that low/high/lock all freeze.
  Therefore an ITR capability in a post-KTRR Debug state is not a complete
  Linux route by itself; only a pre-lock redirect (or an unproven lock bypass)
  satisfies MMU-on Linux.
- Separately, mode 67 (`docs/kpp/experiments/a10-aop-amcc-write-20261223.md`)
  now records AOP-originated protected-DRAM writes rejected with exact AMCC
  target-address matches. That closes an IOP-AMCC permission path outside this
  lane and does not itself settle debug entry, ITR state, or these candidates.

## 4. Candidates (three, all debug-entry transitions distinct from external halt/reset catch)

### Candidate 1 — EDECR.SS Halting Step after the proven reset catch
**New missing edge:** enter Debug state as a Halting Step event (`STATUS`
`0x1B`/`0x3B`, or `0x1F` if reported) after executing exactly one pre-lock
reset-vector instruction, then test EDITR there.

**Evidence**
- Existing primitives [M]: reset catch state R via UTT halt-after-reset bit29
  and/or EDPRCR.CWRR (`a10-cpu1-idle-debug-bridge-20261211.md`,
  `A10-WARM-JUMP-LEDGER.md:1343-1371`; mode64 produced `EDSCR=0x1053d27`,
  `EDPRSR 0x211->0x219->0x201`, H0 restart bit30 works). External OS lock
  clear via `0x300=0` is proven (`0x2b1 -> 0x211`).
- Reset vector +0x400 is `msr oslar_el1,xzr` [B, exact bytes above]; the first
  KTRR write is not until +0x45c/+0x460/+0x468. Executing only +0x400 leaves
  KTRR untouched and OSLK clear.
- Arm H3.2.1/H3.2.3/H3.2.4: setting EDECR.SS=1 in Debug state and restarting
  exits to active-not-pending, executes one instruction, and enters Debug
  state before the next instruction; H3.2.8 reports Halting Step normal/no
  syndrome; H9.2.28 defines SS bit2 for non-DoPD. H8.8 puts EDECR in the
  External-debug reset domain, retained over Core powerdown/Warm reset.
- `cmd_step` (`a10-krw.m:4665-4776`) already implements the EDECR=4 write and
  restart loop; no retained output receipt was found in the bounded log
  searches. Its source does not read back EDECR or validate the Halting-Step
  state, so Candidate 1 is not a new control and there is no verified clean
  flight or established negative (section 2.5).

**Complete chain if pass:** state R -> write EDECR.SS=1 -> restart -> one
instruction -> Halting Step Debug state pre-lock -> self-verifying EDITR
probe confirms execution -> injected instructions read DLR/SCTLR to confirm
`DLR = reset-vector PA +0x404` and `SCTLR_EL1.M=0` -> load staged m1n1 entry
arguments/PC via MOVZ/MOVK + `msr dlr_el0` -> write EDECR.SS=0 externally ->
restart -> m1n1 at EL1 MMU-off with KTRR never locked -> m1n1 enables its
MMU and Linux boots with MMU on because the core KTRR lock/lower/upper were
never programmed (AMCC read-only range remains, but Linux code lies outside
the XNU RoRgn). [I]

**Why existing negatives do not falsify it:** all retained EDITR failures are
in external-halt state L (`0x13`), reset-catch state R/CWRR (`0x27`), or
fabric-rejected requester writes. A Halting-Step entry is a different
architectural debug event/state. `cmd_step` is an existing implementation,
not a new one, but it has no retained output receipt and does not verify
EDECR readback or the Halting-Step status; it is therefore not an established
negative. C1 is best characterised as an **implemented but unverified
control/entry prerequisite**: the concrete unmeasured prerequisite is the
verified EDECR.SS bit and distinct Halting-Step re-entry, not the mere idea
of writing EDECR=4.

**Strongest objection / falsifier:** EDECR may be RAZ/WI on this production
unit (readback of `0x024=4` stays 0), or the Halting-Step entry may still set
ERR/reject at L2. Also an exception taken in Debug state would corrupt
DLR/DSPSR/ELR/SPSR, so a failed EDITR probe must not assume normal resume.

**Minimum decisive test specification (no code/device action here)**
1. Capture known reset-catch R on CPU0 (existing proven UTT bit29/CWRR or
   ordinary idle path). Require `EDSCR.STATUS=0x27` (low6), ERR=0, ITE=1,
   EDPRSR.HALTED=1, PU=1, and unlock EDLAR key. Clear OS lock via OSLAR write
   and verify EDPRSR.OSLK=0 (or verify it is already 0).
2. Read EDECR baseline; write bit2 only (SS=1); read back and require bit2=1
   with bits1:0=0. If readback lacks bit2, stop (candidate dead; do not
   conclude from write values that other EDECR fields exist).
3. Clear pending EDESR.RC/OSUC (W1C) and cancel/verify no active UTT bit29,
   bit31 or EDECR.RCE/OSUCE; confirm EDESR.RC=0 and EDSCR.ERR=0. Before
   restart record EDESR (SS expected 0); then write UTT restart bit30 only.
   Poll bounded for HALTED to reassert. Pass requires HALTED=1, ERR=0, ITE=1,
   OSLK=0, EDSCR.STATUS low6 in {`0x1B`,`0x3B`} for the MSR step (explicitly
   not `0x27` or `0x13`), EDESR.SS=1 with RC=0/OSUC=0, no panic and no core
   running away; record full values. Read EDESR/EDSCR before any W1C and note
   that EDPRSR.HALTED/SDR alone does not distinguish entry reasons. On failure
   recover by watchdog/warm reset without assuming DLR.
4. In that state run the full self-verifying probe (drain DTR, clear ERR via
   CSE/ITE=1, write `movz x0,#imm`, `msr dbgdtrtx_el0,x0`, require ERR clear,
   ITE=1, TXfull set and exact DTR marker). Only a real marker counts.
5. On pass, inject MRS DLR_EL0 / MRS SCTLR_EL1 via ITR and require DLR to be
   reset-vector physical +0x404 (not +0x400 reset-catch DLR and before +0x468)
   and SCTLR.M=0 before claiming pre-lock. Then load staged m1n1 boot argument
   pointer in x0 and entry PC in DLR, clear EDECR.SS to 0 externally and
   verify, then restart. On failure do not attempt a DLR redirect; candidate
   is falsified for full Linux.

**Implementation unknowns [U]:** whether Apple implements EDECR.SS/RCE/OSUCE
at all (no verified nonzero readback/receipt; `cmd_step` writes 4 but does
not read it back); whether Halting Step status/acceptance is implemented on
this production debug block; whether DLR after the first instruction points
at physical reset-base+0x404; whether the self-verifying probe or L2 admission
differs by status `0x1B`; whether any historical `cmd_step` run occurred
without a retained receipt.

### Candidate 2 — EDECR.OSUCE OS-Unlock Catch at reset-vector +0x400
**New missing edge:** enable OS Unlock Catch; on a core reset that leaves OS
lock locked, the reset vector's first instruction `msr oslar_el1,xzr` changes
OSLK 1->0, pending an OS-Unlock-Catch debug event (`STATUS=0x23`), which is a
different event/state from external halt/reset catch.

**Evidence**
- Arm H3.6: when enabled by EDECR.OSUCE (FEAT_DoPD not implemented), OS lock
  locked->unlocked sets EDESR.OSUC=1 if PE is in Non-debug state; OS Unlock
  Catch is always pended and taken asynchronously (H3.1 Table H3-1, H2.2.5);
  it is not generated if OS lock is unlocked while already in Debug state.
- H9.2.29 EDESR.OSUC is W1C and resets to 0 on Warm reset. H9.2.28 OSUCE bit0
  is in the External-debug reset domain; OSLSR_EL1 resets OSLK to 1 on Cold
  reset only (H3.6/OSLSR_EL1).
- Reset vector first instruction at +0x400 is the OSLK-clearing write [B];
  KTRR lock is at +0x468. The event can therefore only give a full-Linux
  chain if Apple takes the pending asynchronous event before +0x468 (unknown
  implementation timing; architecture does not define when async debug
  events are taken - H3.9.1/H2.2.5).

**Complete chain if pass:** arrange OSLK=1 at reset (e.g. cold/power-gated
core reset after writing OSUCE=1; CWRR warm reset preserves prior OSLK=0 and
would not create a 1->0 transition) -> reset vector executes +0x400 ->
OSUC pends -> if taken pre-lock in Debug state status `0x23`, ITR probe works
-> read DLR/SCTLR via ITR to prove PC before +0x468 and MMU off -> load m1n1
args/PC, clear EDECR.OSUCE to 0 and W1C EDESR.OSUC while held -> restart ->
m1n1/Linux with KTRR never locked (same MMU-on argument as candidate 1). [I]

**Why not already falsified:** no receipt writes OSUCE nonzero, sets EDESR
before an OS unlock, or tests `STATUS=0x23`. CWRR mode64 used UTT bit29 reset
catch and OSLK stayed 0; it neither exercised OSUCE nor the reset vector's
OSLK clear.

**Strongest objection / falsifier:** event is architecturally pended and
asynchronous; if Apple takes it only after the vector reaches the KTRR writes
(or never before lock), positive ITR would only be a post-lock capability,
insufficient for Linux MMU-on. Also EDECR.OSUCE may be RAZ/WI; ensuring OSLK=1
at the reset while still being able to trigger the reset is awkward (OSLK=1
makes EDPRCR/CWRR RAZ/WI per H9.2.45; natural power-gated core reset or
external OSLAR=1 before self-idle is needed). If event is pended while the
core continues, ITR-probe only after halt; if no halt, no verdict on timing.

**Minimum decisive test specification**
1. Unlock block; verify EDECR RW by writing bit0=1 and reading back bit0=1
   (and bits2:1=0). If no readback, candidate dead. Clear stale EDESR.OSUC by
   W1C and verify 0.
2. Ensure EDECR.RCE=0 and UTT bit29=0 so no reset catch preempts. Arrange a
   core reset with OSLK=1 at reset (Cold/power-gated idle wake; or explicitly
   set OSLK=1 via OSLAR while core runs if that path is chosen) while OSUCE
   remains enabled across the reset (Debug power domain per H8.8/H3.2).
3. Observe CPU0 from CPU1. Pass entry requires HALTED=1, EDSCR.STATUS=`0x23`,
   ERR=0, ITE=1, OSLK=0 (EDPRSR bit5) within a bounded window. If core runs or
   halts only later with non-reset DLR, candidate cannot supply full Linux
   (if ITR unavailable, timing cannot be read; record negative).
4. On status `0x23`, run the full self-verifying EDITR probe at EL1. If it
   passes, read DLR_EL0 and SCTLR_EL1 via ITR and require DLR in reset-vector
   physical window before +0x468 and SCTLR.M=0. Only then load m1n1 and, while
   held, write OSUCE=0, W1C any pending OSUC, and restart. If OSUCE remains
   set, Linux's own OS-lock clear could asynchronously halt the core again.

**Implementation unknowns [U]:** EDECR.OSUCE availability; whether pending
OSUC is taken before reset-vector +0x468; whether OSUCE survives the chosen
core reset and whether OSLK resets to 1 on that Apple reset path; whether ED
block remains accessible when core power-gated.

### Candidate 3 — Pre-armed hardware Breakpoint at the first KTRR write
**New missing edge:** Breakpoint-entry Debug state (`STATUS=0x07`) at
pre-lock reset-vector PC, using corrected external EDSCR.HDE and
DBGBVR/DBGBCR, rather than external halt/reset catch.

**Evidence**
- Arm H2.2.3: breakpoint enters Debug state iff EDSCR.HDE=1, halting allowed,
  and OSLK=0 (MDSCR.MDE ignored). H3.3/H3.7/H3.2 show Breakpoint is a
  synchronous entry after the first reset instruction has cleared OSLK when
  targeting +0x45c. H9.2.48 EDSCR.HDE=bit14; lab measured direct write/readback
  works in state L. H9.2.28/H8.6: external DBGBVR/BCR map at +0x400/+0x408;
  EDDFR reports DebugVer=6 and BRPs/WRPs consistent with 6/4; the only
  retained +0x400 write was with ERR=1 and read 0, so clean access admission
  is untested.
- Reset vector exact bytes [B]: first instruction +0x400 clears OSLK; KTRR
  lower/upper/lock writes at +0x45c/+0x460/+0x468. Breakpoint target must be
  the **physical** reset-vector address (live IORVBAR bits[35:11]<<11 +0x45c)
  because MMU is off; high VA `0xfffffff00713845c` is wrong for this entry.
- DBGBCR0 encoding [ARM]: E=1, PMC=01 (EL1 only), BAS=1111, BT=0000
  unlinked address match, HMC=0, SSC=0 -> **`0x1E3`**; `0x1E5` is EL0-only.
- Warm reset via EDPRCR.CWRR is appropriate: EDSCR is Cold-reset-domain (HDE
  unchanged by Warm reset), DBGBVR/BCR field reset behavior is specified only
  for Cold reset (UNKNOWN) and Warm-retention is not guaranteed (must be
  tested); Cold/power-gated idle reset could clear HDE/breakpoint, so use a
  controlled warm reset, not an ordinary Cold power-gated reset. OSLK=0 at
  the time +0x45c is reached either because it was already 0 before warm reset
  or because +0x400 clears it on a reset that set it.

**Complete chain if pass:** unlock/set EDSCR.HDE=1 and readback -> program
DBGBVR0=physical reset-vector+0x45c and DBGBCR0=0x1E3, readback exact ->
warm reset CPU0 without reset catch -> breakpoint event at +0x45c before KTRR
write, EDSCR.STATUS=`0x07` -> self-verifying EDITR probe works -> read
DLR/SCTLR via ITR to confirm DLR=target PA and SCTLR.M=0 -> clear HDE and
DBGBCR0.E while held -> load m1n1 args/PC via ITR -> restart -> m1n1 and Linux
MMU-on because KTRR writes never executed. [I]

**Why not already falsified:** all existing EDITR probes in state L/R/CWRR
were external halt or reset catch; no Breakpoint entry was created with
HDE=1. The older C4 proposal had three errors (MDSCR HDE with OSLK clear,
EL0 PMC value, high VA/no reset survival) and was never a valid test.

**Strongest objection / falsifier:** external DBGBVR/BCR writes may be
RAZ/WI/ignored on this production unit (clean ERR=0 readback will show 0), or
the pre-armed registers/HDE may be lost by the Apple reset path. If no
Breakpoint halt occurs, this candidate is dead in the memory-mapped writer
path; an alternate privileged system-register writer via XNU/ROP would be a
different, harder primitive (XNU's `machine_thread_set_state` masks DEBUG
state PMC to USER and `arm_debug_set*` panics if privileged bits are set;
kernelcache twin functions at `0xfffffff00728213c`/`0xfffffff00728251c`
contain DBGBVR/BCR MSR sequences and the panic string at
`0xfffffff007048eb5`). Even if it works, architecture gives no state-specific
ITR guarantee beyond the `0x07` entry.

**Minimum decisive test specification**
1. Read live IORVBAR locked value (existing read-only path from CPU1) to derive
   reset-vector physical page; compute target PA = page +0x45c. Verify the
   page contains the known first-instruction bytes/offset assumptions (existing
   address geometry).
2. Unlock EDLAR key and require EDLSR.SLK=0. Read EDSCR; require ERR=0, ITE=1,
   OSLK=0. Write EDSCR with bit14 (HDE) set (direct external write, not
   MDSCR_EL1); read back and require bit14=1. Clear EDRCR/EDSCR side effects
   are explicit (ERR=0 before DBG writes).
3. Cleanly write DBGBVR0 (64-bit low/high at +0x400/+0x404) = target PA and
   DBGBCR0 (+0x408)=`0x1E3`; read both back and require exact match. Disable
   any other breakpoint/watchpoint enables; require no L2 fault. If readback
   fails, candidate dead (no retry with widths/instruction substitutions; the
   prior `0x400` row had ERR=1 and is not evidence).
4. Trigger a warm CPU0 reset without reset catch (no UTT bit29, EDECR.RCE=0),
   e.g. the proven CWRR path from a held/quiescent state; poll bounded for
   HALTED=1. Expected EDSCR.STATUS=`0x07` Breakpoint, ERR=0, ITE=1, OSLK=0,
   EDPRSR.PU/HALTED; DLR expected target PA (confirm later via ITR). If
   status is `0x27`/`0x02`/other or no halt, candidate fails (report whether
   HDE/DBGBVR survived in a safe non-preempting control if available).
5. At `0x07`, run the full self-verifying EDITR probe at EL1. If it passes,
   inject MRS DLR_EL0/SCTLR_EL1 and require DLR=target PA, SCTLR.M=0 before
   proceeding. Disable HDE/DBGBCR0, load staged m1n1 args/PC, restart. Do not
   call an ERR probe proof of instruction consumption; failed probe can
   corrupt DLR/DSPSR/ELR/SPSR (see 2.3).

**Implementation unknowns [U]:** DBGBVR/BCR writability/RAZ behavior on this
retail unit; whether breakpoint registers and EDSCR.HDE survive Apple's CWRR
warm reset; exact reset-vector PA derivation and physical breakpoint matching
with MMU off; whether Breakpoint-entry status `0x07` changes ITR admission or
L2 response.

## 5. Other diagnostics and negatives

- **Quickest falsifier of "core-executed debug event fixes ITR" (not a
  complete candidate):** with EDSCR.HDE=1 already proven writable, execute an
  A64 HLT from a mapped user page on CPU0. H3.3/H9.2.48 define Halt Instruction
  debug event entry with `STATUS=0x2F` when HDE=1 and halting allowed, at EL0,
  synchronous and core-powered. Run legal-at-EL0 ITR probes (MOVZ/NOP/MSR
  DBGDTR) and, if any pass, DCPS1 to EL1. This is post-KTRR so it cannot give
  Linux MMU-on by itself (KTRR lock is one-way until core reset), but an ERR
  here would strongly falsify the entry-state hypothesis for candidates 1-3;
  a pass would open a separate post-lock capability and require a KTRR-legal
  use. It needs no EDECR unknown fields and only uses measured HDE write.
- **Software Access debug event diagnostic:** EDSCR.TDA=1 was measured
  writable/readback in state L; H3.8 says TDA=1 makes system-register accesses
  `MRS/MSR DBGBVR/DBGBCR/DBGWVR/DBGWCR` generate Software Access debug event
  if OSLK=0 and halting allowed (memory-mapped accesses do not). Exact
  kernelcache twin XNU functions at `0xfffffff00728213c`/`0xfffffff00728251c`
  contain `msr dbgbvr15_el1,...` at `0xfffffff0072825a4` through
  `msr dbgbcr0_el1,x9` at `0xfffffff0072826d8`; `locore.s`/`status.c` in the
  supporting source call `arm_debug_set64` for current-thread debug state.
  A self `thread_set_state(ARM_DEBUG_STATE64)`/TDA test could force a
  core-executed Software Access entry (`STATUS=0x33`) without breakpoint
  hardware, but it is post-lock and only diagnostic. Not promoted to a
  Linux candidate.
- **Memory-access mode:** documented above; state-L MA test is expected to
  data-abort at X0's invalid constant and is uninformative without ESR read.
  Clean ERR=0 test of DTR (`0x080`/`0x08c`) normal mode is a cheap DTR
  semantics check only; it gives no MMIO/PC control and cannot substitute for
  EDITR.
- **ESR/FAR:** unobservable under current primitives; see 2.3. The proposal to
  read them after a halted-core fault is negative until an independent
  instruction-execution/reader path exists.

## Public sources consulted (Arm and public Apple/KTRR)

Arm DDI 0487 (current M.c HTML; section names match):
- H2.2.3 Breakpoint and Watchpoint debug events; H2.2.5 Debug state entry and
  debug event prioritization (Reset Catch priority 1 vs Halting Step 3);
  H2.4.2 Executing instructions in Debug state; H2.4.7 Exceptions in Debug
  state (7.1, 7.2); H2.4.9 Accessing memory in Debug state:
  `https://support.arm.com/documentation/ddi0487/mc/-Part-H-External-Debug`
- H3.1 Introduction to Halting debug events; H3.2 Halting Step; H3.3 Halt
  Instruction; H3.6 OS Unlock Catch; H3.7 Reset Catch; H3.8 Software Access;
  H3.9.1 Pending Halting debug events:
  `https://support.arm.com/documentation/ddi0487/mc/-Part-H-External-Debug/-Chapter-H3-Halting-Debug-Events`
  (subsections H3.2.1/3/4/8, H3.6, H3.7, H3.8, H3.9.1).
- H4.3.1 Normal access mode; H4.3.2 Memory access mode; H4.4.3 Overrun and
  underrun flags; H4.4.4 Cumulative error flag; H4.7 Pseudocode:
  `https://support.arm.com/documentation/ddi0487/mc/-Part-H-External-Debug/-Chapter-H4-The-Debug-Communication-Channel-and-Instruction-Transfer-Register`
- H8.6 External debug interface registers; H8.6.1 Access permissions; H8.8
  External debug register resets; H9.2.28 EDECR; H9.2.29 EDESR; H9.2.32 EDITR;
  H9.2.48 EDSCR:
  `https://support.arm.com/documentation/ddi0487/mc/-Part-H-External-Debug/-Chapter-H9-External-Debug-Register-Descriptions`
- AArch64_TakeExceptionInDebugState pseudocode:
  `https://support.arm.com/documentation/111108/2026-09/Shared-Pseudocode/aarch64-debug-takeexceptiondbg`
- MDSCR_EL1 HDE/OSLK rule:
  `https://support.arm.com/documentation/ddi0601/latest/AArch64-Registers/MDSCR-EL1--Monitor-Debug-System-Control-Register`
  (also DDI0487 H9.2.48 and Cortex-A55 MDSCR_EL1 mirror at
  `https://developer.arm.com/documentation/100442/0200/Debug-registers/AArch64-debug-registers/MDSCR-EL1--Monitor-Debug-System-Control-Register--EL1-`)
- DBGBCR<n>_EL1 / DBGBVR<n>_EL1 PMC, BT, BAS and reset:
  `https://arm.jonpalmisc.com/latest_sysreg/AArch64-dbgbcrn_el1.html`
  and linked Arm register pages; EDECR, EDESR, EDDEVID, EDDEVID1, EDDEVARCH,
  EDDEVTYPE, EDLSR, DBGAUTHSTATUS, EDPRSR, EDACR pages on the same mirror.
- Arm "Learn the architecture - AArch64 external debug" (documentation-service
  PDF `102196_0100_01_en`, 2022), external debug events and Debug state.
- Public KTRR facts: Project Zero/KTRW
  `https://projectzero.google/2019/10/ktrw-journey-to-build-debuggable-iphone.html`
  (once KTRR_LOCK_EL1 is 1 all three KTRR regs frozen until core reset) and
  Siguza KTRR `https://blog.siguza.net/KTRR`.

## Result for orchestrator

- **No complete untethered Linux route is established in this lane.** The main
  new result is architectural/negative: the state-L `ERR` without
  `ITO/RXO/TXU` is not explained by any documented gate, ESR/FAR are not
  externally readable and cannot be safely reached after a Debug-state
  exception, the old `MDSCR_EL1.HDE` proposal is invalid with OSLK=0, and the
  retained `lab` log shows EDSCR.HDE/TDA/EDACR/EDPRCR/claim/HALT-bit26 controls
  are writable but do not change the state-L EDITR refusal. The `EDECR reads 0`
  claim is based only on a zero write; no verified nonzero readback exists.
  `cmd_step` (`a10-krw.m:4665-4776`) already implements EDECR=4 and a
  restart/step loop, but has no retained output receipt and does not capture
  EDECR readback or validate EDSCR.STATUS/EDESR; C1 is an implemented but
  unverified prerequisite, not an established negative or a new control.
- **Three distinct pre-lock entry-transition candidates** are worth at most
  bounded tests if further debug work is requested: (1) verified EDECR.SS
  Halting Step after reset catch (existing `cmd_step` control; remaining
  missing proof is EDECR readback plus distinct Halting-Step state
  `0x1B/0x3B`, EDESR.SS=1/RC=0, and DLR=+0x404 if ITR works),
  (2) EDECR.OSUCE OS-Unlock Catch at reset-vector +0x400 (distinct but pended
  async timing and OSLK=1-at-reset setup risk), and (3) corrected pre-armed
  hardware Breakpoint at physical reset-vector +0x45c using external EDSCR.HDE
  and DBGBCR0=0x1E3 (requires clean DBGBVR/BCR write+readback and warm-reset
  survival; prior `0x400` row was not clean). Any positive ITR result still
  must be verified as pre-lock via DLR/SCTLR readback; a post-lock ITR success
  does not satisfy Linux MMU-on because KTRR is one-way until reset.
- **Entry-state proof caveat:** Reset Catch (priority 1, H2.2.5) outranks
  Halting Step (priority 3); pending EDESR.RC or a live UTT bit29/reset can
  preempt or mimic a step in HALTED/SDR-only logic. Status/EDESR/DLR checks in
  section 2.5 are required. Mode 67 (AOP protected-DRAM write rejection) is
  outside this lane and does not settle debug entry.
- **Additional cheap diagnostic:** HLT with HDE=1 at EL0 (`STATUS=0x2F`) after
  HDE readback tests whether any core-executed debug event makes ITR work; it
  is post-lock, so it is a falsifier/diagnostic, not a Linux candidate.
