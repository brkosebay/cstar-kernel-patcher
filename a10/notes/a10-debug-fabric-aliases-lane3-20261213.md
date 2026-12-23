# Lane 3: debug fabric, aliases, DLR/PC — A10 pre-KTRR redirect

Date: 2026-12-13. Coordinator lane 3/8.
Target under test: iPhone9,3 / D101AP / T8010 / iOS 14.1 18A8395.
Scope of this report: static analysis of local artifacts and existing receipts, plus
public architecture sources. **No device action, no code change, no ledger edit.**

Marks: **[meas]** existing device receipt re-read here, **[bin]** local binary/source,
**[pub]** public architecture text, **[inf]** inference, **[open]** needs a flight.

---

## 0. Headline

1. Nothing in the debug fabric can redirect PC without a working instruction transfer.
   That is architectural, not a gap in our search (section 6).
2. On the A10 every instruction transfer in the two states we can create errors
   **synchronously and the instruction is never consumed**, from three independent
   requesters. That is now a three-requester statement, not a two-requester one, and it
   moves the remaining question off the fabric and onto the *core/unit*.
3. The A10 refusal is **not** explained by any state bit we can read: in the failing state
   EDSCR reports ITR **empty**, no overrun, no sticky error, memory-access mode off,
   STATUS = External debug request, EDPRSR OS/double lock clear, DBGAUTHSTATUS `0xf`,
   lock register unlocked. Measured pre-state is `0x03053d13`, post-write `0x03053d53`
   (only `ERR` changes) **[meas]**.
4. A **known-good control flight exists on the A9 iPad** with this exact method, in
   `build/kpp/flights/ipad-dbg-20261126-*`. It is the pass signature to compare against,
   and it shows the receipt design any A10 retry must use (section 2).
5. Three A10 discriminators have **never been flown**: (i) injection after halting a
   genuinely busy core (not the pre-lock loop), (ii) reading the physical-core halt
   register `0x202f500b0` while CPU0 is held, (iii) the A9's address family
   (`0x2021_0084`) on the A10 with the A9's halt path. Sections 4.1–4.3.

Consequence for the program: the "debug PC" family should be treated as **OPEN with one
cheap discriminator left**, not as CLOSED. Everything else in it (requester identity,
descriptors, locks, authentication, memory-access mode, CTI, DAP, DLR-by-address) is
closed with receipts or by architecture.

---

## 1. What is actually measured on the A10 (corrected EDSCR decode)

EDSCR bit assignment used here is from the Arm external-debug register description
(H9.2.48) and cross-checked against the encoding XNU itself uses **[bin]**
`osfmk/arm64/dbgwrap.c`: `ERR` = 1<<6, `MA` = 1<<20, `ITE` = 1<<24, `TXfull` = 1<<29,
`EDRCR_CSE` = 1<<2, `EDPRSR_OSLK` = 1<<5, `DBGLAR` = 0xfb0, key `0xc5acce55`.

| Reading | STATUS | ERR | ITE (ITR empty) | ITO (overrun) | TXfull | MA | PipeAdv | Meaning |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `0x03053d13` | 0x13 external debug request | 0 | **1** | 0 | 0 | 0 | 1 | state L, ready, nothing pending |
| `0x03053d53` | 0x13 | **1** | 1 | 0 | 0 | 0 | 1 | after one EDITR write: refused |
| `0x01053d27` | 0x27 reset catch | 0 | 1 | 0 | 0 | 0 | 0 | state R, ready |
| `0x02013c02` | 0x02 non-debug | 0 | – | 0 | 0 | 0 | 1 | running core |
| `0x03053c13` | 0x13 | 0 | 1 | 0 | 0 | 0 | 1 | halted at EL0 (bit 8 clear) |

Notes that matter, because two of them were mis-read in earlier docs:

- `0x03053d13` has **`ITE` = 1 (ITR empty), `ITO` = 0, `TXfull` = 0**. The instruction
  register is *ready*. So the standard "overrun because a previous transfer was pending"
  explanation does **not** apply, and no drain/CSE/retry loop can help. After the write the
  unit sets only `ERR` and `ITE` never drops to 0 — the transfer is refused before it is
  consumed, which per `AArch64_TakeExceptionInDebugState` is also what an exception taken
  inside Debug state looks like.
- Bits `[9:8]` track the EL the core was halted at (bit 8 set = EL1) **[inf]**, per the A9
  runner's own reading of the same fields. Bits 8, 10–13, 16, 18 are the same constant
  pattern in every halted reading; they are not state we can use.
- `TXfull` was **already set** in the 2026-11-26 A9 flights and in the A10 `whoami`
  flows, because the "am I on CPU1" proof writes `msr dbgdtrtx_el0`. Any receipt that uses
  `TXfull` as evidence must be preceded by draining the DTR (read `+0x080` and `+0x08c`)
  and by recording `TXfull` *before* the probe.

The A10 injection receipts:

- `build/kpp/a10-aop-trigon/logs/179704358486561-editr-nop/aop-hold-host.log` **[meas]**
  `before=0x3053d13 after=0x3053d53 changed=1` — AOP-originated NOP, no MMU, no AP fabric.
- `build/kpp/a10-aop-trigon/logs/179708060431539-trigon-selector-rop/postreboot/...mode-49...log`
  **[meas]** `EDSCR_RECEIPT value=0x3053d53 direct=0x3053d53 before=0x3053d13` — protected
  EL1 ROP store, selector and readback proven, so the store is the only variable.
- EL0 physical-map primitive: same `EDSCR.ERR` **[meas]** (ledger).

**Three independent requesters, one result.** The AP protected-EL1 "L2C PIO reject" from
the earlier single flight is contradicted by mode 49, where the same EL1 chain reached
EDITR. The honest statement is: the AP path is admitted; the GFX/Fender path is separately
rejected by the L2 decode (`addr=0x202210084 cmd=0x8`, "addr map hole/size mis-match from
snoop") and stays closed. **Do not spend more flights on AP descriptors, AP/PAN,
TTBR0-vs-TTBR1 or AF/PXN variants**: the descriptor used is already a true Device leaf
(`0xc4f`/`0xc0f`, AttrIdx 3 = `MAIR_DISABLE` = Device-nGnRnE in XNU's `MAIR_EL1`
**[bin]** `osfmk/arm64/proc_reg.h:1095,1114`), and the transaction demonstrably lands.

---

## 2. The A9 control flight: an injection that worked, and the receipt template

`build/kpp/flights/ipad-dbg-20261126-144327/exec-1.log` **[meas]**, runner
`scripts/kpp/ipad-dbg-halt-exec.sh` (header: "the debug-register experiment on the A9
iPad"). Device is the A9 iPad, not the A10 — recorded here because it is the exact
known-good sequence for this method and the only working transfer receipt in the tree:

```
map 0x202110000 -> user Device PTE
r32 +0x314            -> 0x20b            ; powered
busy 2 ; halt 1       -> 0               ; XNU's own dbgwrap halt, cpu_data redirected
w32 +0xfb0 0xc5acce55 ; r32 +0xfb4 -> 0x1
r32 +0x088            -> 0x03053c13      ; halted at EL0, ITR empty, ERR 0
w32 +0x084 0xD5130400 ;  msr dbgdtr_el0, x0
r32 +0x088            -> 0x23053c13      ; ERR 0, TXfull 1  -> consumed
r32 +0x080 / +0x08c   -> 0x00000001_05d07b78   ; the halted thread's real x0
w32 +0x084 0xD2824680 ;  movz x0, #0x1234
w32 +0x084 0xD5130400 ;  msr dbgdtr_el0, x0
r32 +0x08c            -> 0x1234          ; the movz took effect
w32 +0x08c / +0x080   ; restore x0 through the DTR
w32 +0x084 0xD5330400 ;  mrs x0, dbgdtr_el0
r32 +0x088            -> 0x03053c13      ; clean again
w32 <halt> 0x40000000 ; restart
r32 +0x314 -> 0xa0b ; r32 +0x088 -> 0x03053c02   ; running, system alive
```

Two details make it usable as a template:

- The two attempt directories give **different x0 values** (`0x1_05d07b78`,
  `0x7_77024800`) and then `0x1234` after `movz`. That is what a real transfer looks like.
- `mrs x0, midr_el1` (`0xD5380000`) in the EL0 halt sets `ERR` (`0x03053d53`) — expected,
  the core is at EL0. The A9 author therefore switched the probe to EL0-legal instructions.
  **A `ERR` receipt alone does not prove the unit is broken; it can mean the probe was
  illegal at the halted EL.** Our A10 probes were `nop`/`movz`/`msr dbgdtr_el0`, all legal
  at EL1, so this does not rescue the A10 result — but it is the reason future A10 probes
  must be self-verifying (section 5).

Also worth noting from the same runner: the halt was issued by **XNU's own dbgwrap**
(`ml_dbgwrap_halt_cpu`, `*dbgWrapReg = DBGWRAP_DBGHALT`, wait for DBGACK) after patching
`cpu_data->coresight_base[CORESIGHT_ED]` and `[CORESIGHT_UTT]`, because on a production
chip XNU leaves those fields zero (`coresight_debug_enabled` gate, **[bin]**
`osfmk/arm64/cpu.c:1206`). The A10 work instead wrote `0x202240000 = 0x80000000` directly.
Those are the same register write, but they are not the same *sequence*.

---

## 3. Aliases: what the A10 decode actually is

Facts, all **[meas]** unless marked:

- Working A10 debug block: `ED0 = 0x202210000`, halt wrapper `H0 = 0x202240000`
  (= ED0 + 0x30000, the "UTT" slot of XNU's `CORESIGHT_OFFSET` scheme **[bin]**
  `osfmk/arm64/proc_reg.h:2025`).
- `0x202310000` and `0x202410000` answer and **mirror** `0x202210000`: identical transfer
  register content, sticky bits cleared by reading the other, a marker written on CPU1 is
  never visible in either, and `w64 0x80000000` to `0x202340000` stops CPU0. They are the
  same unit reached through different address bits, so **alias probing at the 64 KiB
  granularity cannot select a different core**. This closes "try the sibling alias" as a
  family.
- The device-tree windows `0x202010000` / `0x202110000` do not answer as ED blocks on this
  retail A10 (one read of `0x202110314` panicked as `L2C PIO addr map hole`; a `+0x08c`
  read reset the phone) **[meas]**, `docs/kpp/experiments/a10-ktrr-locked-20261126.md`
  15.8/15.9. Their `+0x30000` PMU sub-blocks **are** live: XNU writes `0xc5acce55` to
  `0x202030fb0` and `0x202130fb0` on every CPU start on this phone **[bin]/[meas]**, so the
  `0x2020`/`0x2021` megabytes are decoded; only `+0x10000` is a hole *in the performance
  state that was measured*.
- A10 is `apple,hurricane-zephyr`: two **physical** cores per logical CPU (PMGR events
  `CPU0_E`, `CPU0_P`, `CPU1_E`, `CPU1_P`; cluster halt value `0xf` = four cores; the kernel
  reads MPIDR bit 16 and a migration-status register `s3_4_c15_c0_4`) **[bin]**
  `build/kc/iphone7/dt/d101.json`, `osfmk/arm64/machine_routines.c`.
- Unused but present: the cluster debug block `0x202f50000` (firmware writes bits 18:13;
  `cpu_halt` at `0x202f500b0`, 64-bit, one bit per physical core, `0xf`; trace control at
  `0x202f50050`/`0x202f500a8`) **[bin]** `/arm-io/cpu-debug-interface` and `/arm-io/pmgr`.

**The A10-specific difference that is left.** A9 and A11 (both without hardware
core-pairing) execute injected instructions; A10 is the only SoC in the family where a
logical CPU is a *pair* of physical cores with migration below the OS. If the ED unit at
`0x202210000` is bound to one physical core of the pair while the halt stopped the logical
CPU on the other, the transfer target is not in Debug state and the transfer is refused.
Nothing measured so far rules this out, and nothing measured so far tests it.

---

## 4. Ranked candidates with the smallest decisive test

Each is a single flight unless stated. "Cost" is the expected worst case.

### 4.1 C1 — Did we ever halt a *busy* core and inject? (cheapest, largest information)

**Why it is open:** every A10 injection attempt was made in the pre-lock loop (state L) or
in a reset catch (state R). The one attempt at a normally running core is recorded in
`a10-ktrr-locked-20261126.md` 15.11 case (c) as "phone died, log not read yet", and the
current tool path for it (`cmd_halt_live`, which prints `nop before OS-lock clear`) has no
receipt anywhere in `build/`.

**Test:** `a10-krw halt-live` (already implemented, no edit):
pin a busy EL1 spinner, wait until it is certainly on CPU1, require `EDPRSR == 0x201`,
`H0 = 0x80000000`, wait DBGACK, then `+0x088` must read `0x03053d13`, then one
`0xD503201F`, then `+0x088` again, then `+0x090 = 4`, restart.

**Prediction / interpretation:**
- `ERR` clear and `ITE` back to 1 → injection works on A10 for a busy-core halt, and the
  refusal is specific to the reset-derived state. That reopens the lane with a concrete
  next step (put the halt where the reset path can be caught, e.g. via a breakpoint,
  4.4).
- `ERR` set, exactly as in state L → the refusal is not state-specific; A10 refuses the
  instruction transfer as such, and the debug-PC family is effectively closed (then C2/C3
  are the only remaining A10 chances).

Cost: one watchdog reset if the probe is refused and the core is left in a bad state.

### 4.2 C2 — Which physical core is actually stopped? (read-only, no risk)

**Test:** while CPU0 is held in the existing state-L procedure, read the cluster debug
block: `r64 0x202f500b0`, and `r64 0x202f50000`, `0x202f50050`, `0x202f500a8`. Read
`0x202f20020` (p-state, bits 4:0) in the same window.

**Prediction:**
- Two bits of `0x202f500b0` set → the logical halt covers both physical cores of the pair,
  and the pairing hypothesis loses its mechanism (an ED unit bound to either core would
  find it halted).
- One bit set → the pair is not fully stopped; compare that bit against the p-state and
  against which core the app was on. That is a direct reading of the A10's core-pair
  binding and it decides whether C3 is worth flying.

### 4.3 C3 — Reproduce the A9's address family and halt path on the A10

**Why:** the only working transfer in the tree used `0x2021_0084` **and** XNU's dbgwrap
halt. Every A10 attempt used `0x2022_1084` and a direct halt write. On the A10 the `0x2021`
ED window has only ever been *read* (twice, both fatal) — never the SUBJECT of an
injection, in either power state.

**Test (two variants, one boot each):**
1. Performance state (spinners, p-state ≥ 4): halt CPU1 through XNU's dbgwrap with
   `cpu_data->coresight_base[ED]/[UTT]` patched to `0x202110000`/`0x202140000`, then
   `w32 0x202110084 = 0xD5130400` (`msr dbgdtr_el0, x0`), read `0x202110088`.
   Accept only if `ERR` stays 0 and `TXfull` becomes 1 with a plausible register value;
   then restore and restart exactly as the A9 flight did.
2. Same, but first drive the cluster into an efficiency state (p-state 1–3) and use
   `0x202010000` (CPU0's device-tree ED) for the injection while CPU1 does the work.

**Prediction:** if the A10's ED blocks were moved *out* of the per-CPU megabytes (the
current reading of 15.8/15.9), variant 1 gets the L2 PIO hole again and variant 2 is the
only untested corner. If the current reading is wrong (the hole is the *powered-off*
core's block), one of the two answers with a real EDSCR and the injection probably works.

Cost: one panic per wrong window; both variants are recoverable.

### 4.4 C4 — A debug *event* entry instead of an external halt request (mid cost, high value if C1 fails)

The refusal may be specific to "the core was stopped by an external halting request".
A breakpoint entry is a different architectural path (`STATUS = 0b000111`, `ITO` cleared,
core already running at full power). We can create it without the external map because
XNU programs `DBGBCR0_EL1`/`DBGBVR0_EL1` from per-thread state on every context switch
**[bin]** `osfmk/arm64/pcb.c:561-570`; `MDSCR_EL1` bit 14 (`HDE`) selects halt-instead-of-trap.

**Test order:**
1. From EL1, write `MDSCR_EL1 = HDE|KDE` and read it back (does production allow HDE?).
2. Arm `DBGBVR0 = 0xfffffff0072725d0` (idle `DSB;WFI`) or `0xfffffff007138438` (the
   pre-lock loop), `DBGBCR0` with E=1, PMC=0b10 (privileged), BAS=0xf, BT=0b00 address
   match, HMC=0 (`0x1E5` in XNU's own bit numbering, `osfmk/arm64/proc_reg.h:233-249`;
   confirm the exact BT/LBN field positions against the C6 read map before flying, since
   XNU's masks put BT at 22:21 while the Arm manual puts it higher in the register).
3. Require `EDSCR.STATUS == 0x07`; then the self-verifying probe of section 5.

**The prize if it works:** a breakpoint at `0xfffffff00713845c` (the first KTRR write,
`docs/kpp/experiments/a10-cpu1-saved-context-rop-20261211.md:36-70`) gives a *deterministic*
pre-lock halt with the core fully powered and a fresh ITR — exactly the state that has
never existed. Whether `DBGBVR/DBGBCR` survive the power-gated idle reset is the open
sub-question, and step 3 answers it: `0x07` = survived, `0x13`/`0x27` = did not.

### 4.5 C5 — The one remaining power gate the A10 plan already built

`0x210280008` (PMGR `DEBUG` ps-reg, target/actual `0xf`) forced on around the transfer.
The stage exists (`A10_EL1_EDITR_STAGE=editr-pmgr`) and was declared secondary; it has no
receipt. Cheap, and the architecture does say EDSCR/EDITR sit in the *core* power domain
while EDPRSR does not (XNU's own comment, **[bin]** `dbgwrap.c:240-248`). If the core-side
debug logic is gated separately from the wrapper we read, this is the only software knob
that would show it.

### 4.6 C6 — Read-only register map of the working block (no risk, do it once)

In state L (nothing is refused there) read the whole 4 KiB at `0x202210000` and compare it
against `0x202310000` and against the architectural map: `0x000` (DBGDIDR), `0x004-0x00C`
(DBGDEVID0-2), `0x020` (EDDEVARCH), `0x100+8n`/`0x104+8n` (DBGBVRn/DBGBCRn pairs),
`0x024` (EDECR), `0x090` (EDRCR), `0xfb0-0xffc` (LAR/LSR/AUTHSTATUS/DEVAFF/CLAIM/CIDR).

Purpose: (a) confirm the breakpoint register offsets C4 needs, (b) find any
non-architectural register that tracks PC (the only conceivable "DLR without EDITR"),
(c) identify a proxy: a real v8 ED block carries `DBGDIDR`/`DBGDEVID` and a CoreSight
component ID (`0x0d,0x90,0x05,0xb1` at `0xff0-0xffc`, already seen), while a pure wrapper
would not. If `0x202210000` turns out to be a wrapper with no ident registers, that alone
explains the whole refusal and the fix is to find the real block (C3).

### 4.7 Not candidates (do not fly)

- Any further GFX/Fender transaction at the CPU-debug aperture (closed at L2, and the
  requester cannot be made to look like a core).
- Any AP descriptor / AP-bit / PAN / TTBR0-vs-TTBR1 variant (mode 49 already proved the
  AP path lands).
- Any DLR/PC-by-address scheme (section 6).
- CTI/cross-trigger as a redirect (it can only *trigger* and *halt*).
- PMP/AOP-at-P0 IORVBAR (closed in the ledger, and not this lane).

---

## 5. The probe every future attempt must use

Stop using a bare `nop` as the pass/fail probe. Use the A9's self-verifying pair:

```
drain:      r32 ED+0x080 ; r32 ED+0x08C            ; clears TXfull/RXfull
clean:      w32 ED+0x090 = 4 (EDRCR.CSE)           ; clears sticky ERR
gate:       r32 ED+0x088 must have ITE=1, ITO=0, ERR=0, MA=0
probe 1:    w32 ED+0x084 = 0xD5130400              ; msr dbgdtr_el0, x0
            r32 ED+0x088 -> expect ERR=0 and TXfull=1   (consumed)
            r32 ED+0x080 / +0x08C -> a plausible register value
probe 2:    w32 ED+0x084 = 0xD2824680              ; movz x0,#0x1234
            w32 ED+0x084 = 0xD5130400
            r32 ED+0x08C -> 0x1234                 (the movz took effect)
restore:    w32 ED+0x08C / +0x080 ; w32 ED+0x084 = 0xD5330400   ; mrs x0, dbgdtr_el0
```

All four words are legal at EL1 and at EL0. Record `EDSCR` before the first write and after
each write, plus both DTR halves, and never derive a verdict from `TXfull` without the drain
step.

If the goal sequence ever runs, the PC transfer itself is one more injected instruction,
`msr dlr_el0, x0` (`0xD51B4520`), after loading x0 with `movz`/`movk`, followed by the
proven restart `H0 = 0x40000000`; the core then resumes at DLR. That is the *only*
architectural PC-set mechanism (section 6), and it is exactly the instruction the earlier
A10 plan listed at `a10-ktrr-locked-20261126.md:1061`.

---

## 6. Architectural impossibilities (do not spend flights)

1. **No memory-mapped PC or DLR.** In Armv8-A the external debug interface has no PC/DLR
   register; PC is read at `mrs x, DLR_EL0` and written at `msr DLR_EL0, x`, both of which
   must be *injected*. XNU does exactly this **[bin]** `dbgwrap.c:281-285`, and public
   AArch64 debuggers write PC the same way (inject `MSR DLR_EL0`, then restart) because
   there is no other path **[pub]/[inf]**. The
   ledger's "no system-memory DLR" is therefore an architectural fact, not a gap: any
   "DBGDTR/DLR transfer without EDITR" family is unreachable from software.
2. **Memory-access mode cannot set PC.** `EDSCR.MA=1` only lets the debugger read/write
   *memory* through the DTR; it is measured 0 in every halted state here, and XNU's own
   helper clears it before injecting because **with MA=1 every EDITR write sets ERR**
   **[bin]** `dbgwrap.c:176-181`. So MA is a data primitive we already have (and the
   protected-XNU ROP already provides it), not a redirect.
3. **Halt, breakpoint, vector catch and reset catch only stop the core.** They enter Debug
   state and set DLR to the stop PC. None of them takes a target from writable memory.
4. **CTI/cross-trigger has no redirect capability** — triggers, acks and halts only.
5. **The DAP/APB-AP path is not reachable from software.** CPU0/CPU1 debug bases are
   `0xc2010000`/`0xc2110000`, CTIs `0xc2020000`/`0xc2120000` in the APB-AP space, reachable
   only through the physical SWD DP (`lambdaconcept/bonobo-configs` `t8010.cfg`: MEM-AP 4
   for the `apple-utt` system registers `0x202040000`/`0x202140000`). There is no
   system-mapped alias of the APB-AP on this SoC that we have any evidence for, so
   "different requester identity via the DAP" is not available without hardware.
6. **Debug authentication and locks are not the blocker** — measured `DBGAUTHSTATUS=0xf`
   (non-secure invasive and non-invasive enabled), lock register `0xfb4=0x1` (implemented,
   unlocked), `EDPRSR` OS lock and double lock clear, `0xfb8` identical to the A11 value
   where injection works, and `0xaf`-vs-`0xf` is the missing secure world, not a permission
   difference.
7. **KTRR's physical-fetch rule is unaffected by any of this.** Even a working EDITR gives
   *control transfer*, not an executable DRAM mapping after the lock. The redirect must
   still land before `0xfffffff00713845c`, i.e. the halt must be pre-lock (or the
   breakpoint must be at `0x845c`).

---

## 7. Corrections this lane proposes to the ledger (for the orchestrator, not applied)

- **Scope the CLOSED row.** "Direct EDITR instruction execution" should read "direct EDITR
  instruction execution *in the A10 reset-derived hold states (L and R)*". The A9 control
  flight proves the instrument works on a sibling SoC with identical register semantics and
  identical pre-state (`0x03053c13`, ITE=1), so the A10 result is a property of the A10 (or
  of the 0x2022 window), not of our sequence.
- **Drop "requester policy" as the explanation for the AP path.** Mode 49 reached EDITR
  from protected EL1. Only the GFX/Fender requester is fabric-blocked. Three requesters
  now reproduce the same core-side refusal; that is the strongest single argument that no
  requester/alias variant will help.
- **Keep the 0x2022/0x2023/0x2024 alias family closed** (they are one unit, measured).
- **Note the missing receipt** for the busy-core halt (case (c)) — it is the oldest unread
  measurement in this project and it is now the cheapest discriminator (C1).

## 8. One-flight recommendation

Fly **C1** (busy-core halt + the section 5 probe). It needs no new build, it is the only
measurement that separates "A10 refuses all instruction transfers" from "our pre-lock hold
state is special", and every later candidate's value depends on the answer. If C1 shows
`ERR`, fly **C2** (read `0x202f500b0`) and **C3 variant 2** (efficiency state, `0x2020`
window) before declaring the debug-PC family closed; if C1 shows a clean transfer, go
straight to **C4** (breakpoint at `0xfffffff00713845c`) because that is the only entry
point that is both pre-lock and fully powered.
