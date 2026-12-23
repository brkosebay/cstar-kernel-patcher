# Swarm 3 lane 05 — T8010 reset domains, retained state and early actors

Date: 2026-12-23. Research only: no phone/USB/SSH, no source changes, no
builds, no new services, no nested agents. Target: iPhone9,3 / D101AP / T8010
(A10), iOS 14.1 18A8395.

Marks: **[B]** exact 18A8395 binary read in shared Ghidra; **[M]** existing
device receipt in this repository; **[S]** local source or supporting document
(version stated where different); **[I]** inference; **[U]** unknown/not
established.

Artifacts verified before use:

- Kernelcache `build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`,
  SHA-256 `ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419`,
  Ghidra `:8784`, image base `0xfffffff00564c000`.
- iBoot `build/firmware/iphone7/iboot-18A8395/18A8395__iPhone9,3/Firmware/all_flash/iBoot.d10.RELEASE.im4p.dec`,
  SHA-256 `cffb13287da7c89acfed841e0354176ddb7ef606a1aa555e3908840200f9f471`,
  Ghidra `:8777`, raw image base `0`.
- Supporting: `third_party/xnu-8796.141.3` (newer source, not the exact
  binary); `build/third_party/orchard-m1n1/src/{smp.c,utils.c,chickens.c,wdt.c}`;
  `build/orchard-release/warm-pmgr-source/drivers/pmdomain/apple/pmgr-pwrstate.c`;
  `build/orchard-linux-sparse/{arch/arm64/boot/dts/apple/t8010*,drivers/soc/apple/aop.c}`;
  D101 DT renders `build/kc/iphone7/dt/d101.json` and `build/adt-dl-t8010/d101.txt`
  (static/IPSW-derived; live chosen values may differ); PongoOS
  `build/palera1n-PongoOS-official/src/{boot/patches.S,drivers/recfg/recfg_soc.c}`;
  `docs/iphone7/aop-boot-re.md` and `docs/periph/ds-aop-running-image.md`
  (19H422 / A9 sibling provenance where used).

## Result

**No complete new untethered chain through Linux MMU-on is established in
this lane. One genuinely distinct candidate remains open and is promoted only
as a test specification: an AOP-resident actor surviving an AP-only warm /
watchdog reset long enough to patch the freshly loaded kernel before XNU
programs AMCC lockdown.** Everything else either keeps the relevant locks
set, re-locks them in the boot chain before any attacker AP code runs, or has
no controllable actor surviving early enough. The measured closed IORVBAR
races (state-L/CWRR) and sleep rules are not renamed or reopened.

## Reset / retention matrix

| Reset class | Trigger / control (evidence) | Who runs first | DRAM / code survive? | IORVBAR lock (`0x202050000`/`0x202150000`) | AMCC lock/range (`0x2000007ec`, `0x200000794`) | Reconfiguration lock/SRAM (`0x21000011c/120`, table `0x210000100`, table PA `0x210ed8000+`) | Controllable actor early enough? |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **PMGR core stop/start** | PMGR `0x20e000000 + 0xd4000`: stop `+0x0 = 1<<(4*cluster+core)`; start `+0x4 = 1<<(4*cluster+core)` then `+0x8+4*cluster = 1<<core` **[S]** `smp.c:18,338,341,375`; XNU `function-enable_core` → `ApplePMGRFunctionEnableCPUCore::callFunction` (`0xfffffff00678478c`) calls PMGR vtable `+0x610` **[B]** | Stopped core re-enters at IORVBAR (no iBoot); reset vector `0xfffffff007138400..0x468` locks KTRR then validates one of two handlers **[B]**; CPU1/XNU stays alive | DRAM retained (SoC awake); ordinary DRAM code/data retained; core register state lost | **Not reset; lock stays 1.** State-L reset hold (`EDPRSR=0x211`) full 64-bit read `0x102000803268001` before/during/after; lock bits 1/1/1 **[M]** mode 60. Direct PMGR stop/start IORVBAR sample not separately measured **[U]**, same per-core reset class | Controller/SoC not reset; lock not cleared by core reset **[I]**; no writer except boot/sleep code | AOP domain untouched; one-way lock stays 1 **[I]**; no core-start writer of reconfig SRAM | CPU1/AOP survive, but no lock is cleared; reset-vector KTRR re-lock remains; debug EDITR closed (state L / CWRR) **[M]** |
| **CWRR** | `EDPRCR.CWRR` = bit 1 at `ED+0x310`; mode 64 wrote it after state-L hold and armed UTT bit 29 **[M]** | Core enters reset-catch (`EDSCR 0x1053d27`); released core runs reset vector at IORVBAR; no iBoot; CPU1 alive | DRAM retained; CPU1 code/data retained; target core state lost | **Not reset; lock stays 1.** Full 64-bit IORVBAR `0x1020008048cc001` before/during/after; lock bits 1/1/1 **[M]** mode 64 | Controller/SoC not reset; stays locked **[M]/[I]** | AOP domain untouched; lock stays 1 **[I]** | CPU1/AP alive, but no unlocked IORVBAR; EDITR from AP/CPU1 or SmartIO rejected at L2C PIO (`addr map hole/size mis-match`) **[M]** modes 65/66; reset vector relocks KTRR |
| **Cluster reset / power collapse** | T8010 exposes one logical cluster (CPU0/CPU1) with cluster perf block `0x202f20000` / cluster debug `0x202f50000`; PMGR `CPM` at `0x20e080040` is `apple,always-on` **[D]**; local D101 ADT render has no `soc-clusters` node **[D/U]**; deep cluster power-down uses `CPU_CFG.bit24` + `CYC_OVRD` WFI mode 3 only on system sleep, not ordinary idle **[S]** `ds-idle-sleep.md`; A9 last-core/first-core cluster handoff **sibling** study **[S]** | On a real cluster/CPU-complex power-up, the always-on AOP reconfiguration engine and PMU restore power/vectors before core release; cores enter Apple reset vector | DRAM retained while AON alive; CPU core state lost; cluster-local ACC/perf register loss documented on A9 sibling **[S]**, exact T8010 unknown **[U]** | Per-core IORVBAR survived per-core reset **[M]**; for S2R-class CPU-complex cut, event 7 writes the locked vector before core release **[B]/[M]**. No measurement of a T8010 cluster-only collapse clearing the lock **[U]** | AMCC is not cluster-local; no cluster reset writer; retained across S2R **[M]** | AOP always-on; lock/table not reset by cluster logic **[I]** | No AP code runs while the cluster is off; on the one measured cut that powers the CPU complex (S2R), AOP event 7 writes a locked IORVBAR before release **[B]/[M]**. A shallower cluster-only collapse has no measured lock-clear or reconfiguration event; no measured AOP write admission to IORVBAR. Not promoted |
| **SoC warm reset** (PMU/reboot path) | SoC reset then SecureROM → LLB → iBoot → XNU. Exact iBoot/LLB not both present: BootROM/LLB not in workspace **[U]**; exact iBoot stage applies here | **BootROM/LLB/iBoot first.** Exact iBoot `FUN_0001770c` case 3: TZ0 setup (`0x18680`), AMCC `ctrr-a` limits (`0x52e0c`), `0x200000794 |= 1` verify (`0x18980` at `0x177a4`), IORVBAR write+verify (`0x6f60`: kernel entry page `|1` to `0x202050000`/`0x202150000`), reconfig table (`0xb010`), sequences (`0x18b50`), range/set lock (`0xb320`) **[B]**; XNU `rorgn_lockdown` (`0xfffffff007271db8`) writes AMCC lock then KTRR lock **[B]** | **No assumed DRAM retention.** DRAM contents after T8010 warm reset are **[U]**; no reliance allowed. Old DRAM code is not executed by the boot chain; boot chain loads verified kernel | Hardware reset value **[U]**, but iBoot overwrites both with locked kernel entry page before XNU **[B]** | TZ0 lock pre-check in iBoot's lock-applier implies its reset domain is cleared on a path that runs case 3 **[B/I via lane 01]**; AMCC ranges written by iBoot; `0x2000007ec` written to 1 by XNU `rorgn_lockdown` before OS **[B]**; `0x200000794` set/verified by iBoot **[B]** | iBoot rebuilds and locks table/range before XNU (`0x21000011c=0x37fb3600`, `0x210000120=1`) **[B]** `0x177d0/e0`, `0xb010/18b50/b320` | No attacker AP code runs before boot chain re-locks; only possible retained actor is AOP (candidate below) |
| **Watchdog** | WD1 block `0x2102b0000` (ADT reg[0]); WD1 `CTL +0x1c` bit 2 reset; iOS arms/takes over WD1; expiry causes reboot into iOS **[S]** `s2idle-display-re-20261209.md` (19H422) + repo Linux panic/watchdog receipts **[M]**; exact PMU D2333 reset propagation not in local artifacts **[U]** | **BootROM/LLB/iBoot re-run** (observable reboot into iOS); it is *not* an XNU reset-vector/S2R wake. Lane 12's "warm reset does not run iBoot" statement applies to core reset/S2R wake only, not a full watchdog/SoC reset | **No assumed DRAM retention** (T8010 watchdog DRAM retention **[U]**); old DRAM code not executed by verified boot chain | Rewritten locked by iBoot on reboot **[B]**, same as warm-reset row | Rebuilt/locked by iBoot/XNU as warm-reset row; TZ0/AMCC state after watchdog reset not directly read **[U]** | Rebuilt/locked by iBoot before XNU **[B]** | BootROM/iBoot/XNU own the AP. **AOP survival across AP-only reset is the candidate:** always-on domain / no iBoot AOP reset; T8010 survival unmeasured |
| **True sleep (S2R)** | XNU `_ml_arm_sleep` (`0xfffffff007272c5c`) waits `SUSP`, clears EDPRCR bit 0, calls `0xfffffff00713ce5c(1)`: writes ACC_CFG deep-sleep bit and `CYC_OVRD` WFI mode 3 (`0x3000000`), then loops `dsb; isb; wfi` forever **[B]**; PMU `function-suspend_helper S2RT`; non-AON rails cut; DRAM self-refresh; AOP/PMGR/SRAM/PMU retained **[S/I]** | **AOP reconfiguration engine event 7 (`AOP_DDR_AWAKE_POST`)** runs first on wake: PMGR/DDR wake and IORVBAR writes with lock bit already set + readback compare, then core release; then Apple reset vector locks KTRR and validates handler. No SecureROM/iBoot on A10 S2R (newer XNU source comment **[S]**; exact kernel nonreturning WFI **[B]**; event-7 builder exact iBoot `FUN_00018dd8` **[B]**) | **DRAM/code survive** (iOS resumes same boot; [M]); AOP/PMU SRAM retained; CPU register state lost | **Locked before AP can run.** Event 7 writes kernel reset vector `PA | 1` for both CPUs (`0x210edeff0`/`0x210edf018` live values `0x8037b0001` **[M]**); earliest retained P0/PMP dispatch after sleep read `0x033e8001` lock=1 **[M]**; AOP/PMP callbacks sampled locked **[M]** | `0x2000007ec` = 1 before `IOPMSleepSystem` and 1 after wake **[M]**, event-7 stream has no write to `0x2000007ec` **[M]**; `0x200000794` not sampled across S2R **[U]**, same controller / no reset evidence | AOP always-on retains table/locks; `LOCK_SET`/`LOCK_RANGE` sticky **[M]**; event-7 locked SRAM untouchable **[M]**; iBoot does not rebuild on S2R | AOP/PMP execute across sleep **[M]**, but observed callbacks are after event-7 IORVBAR lock; no cleared lock is usable by them. AMCC pre-AP transient not excluded but no actor/evidence |
| **Full cold boot** | Power-on/battery rail cycle; all domains start off, DRAM training/reinit, BootROM → LLB → iBoot → XNU; AOP firmware loaded by XNU `AppleSPUFirmwareService` (`FUN_fffffff005f2569c`, firmware-name/force-fw-loading path) **[B]**; iBoot does not load AOP **(19H422 scan + exact reconfig code only)** **[B/S]** | BootROM/LLB/iBoot first; same locked bootprep as SoC warm reset; AOP firmware/remap started later by XNU | **DRAM lost/reset; no retention assumed.** All old code gone | Reset then iBoot writes locked value **[B]** | Reset then iBoot/XNU write range/lock **[B]** | Reset then iBoot rebuilds/locks **[B]**; AOP SRAM not attacker-retained if rail truly cycled | None from pre-boot attacker state |

### Lock ownership / ordering summary (exact evidence)

- **IORVBAR** (`0x202050000` CPU0, `0x202150000` CPU1): iBoot bootprep `FUN_00006f60`
  writes `(entry & ~0x7ff) | 1` and verifies readback; exact iBoot table at
  `0x69cb0` holds the two addresses, `0x18980` sets bit 0 at `0x200000794`.
  **Only iBoot (boot) and reconfiguration event 7 (S2R wake) write it**;
  kernel never writes it. Per-core reset and CWRR do not clear its lock
  **[M]**; S2R relocks it before release **[M]**.
- **AMCC `ctrr-a`** (`0x2000007e4/7e8` limits, `0x2000007ec` lock): exact iBoot
  case 3 writes limits and verifies; exact XNU `rorgn_lockdown`
  (`0xfffffff007271db8`) writes lock value 1 then KTRR lock system registers
  (`S3_4_C15_C2_3/4/2`) and TLBI; no kernel writer on wake **[B/lane 01]**.
  `0x200000794` bit 0 is separately set/verified by exact iBoot `0x177a4` and
  not by event 7; `0x7ec` is not written by event 7; both are re-established
  before XNU on any iBoot boot.
- **Reconfiguration** (`0x210000100` table pointer, `0x21000011c` range
  `0x37fb3600`, `0x210000120` set 1): exact iBoot `FUN_0000b010` /
  `FUN_00018b50` / `FUN_0000b320` build and lock before XNU on boot type 3/5;
  event 7's builder `FUN_00018dd8` writes both IORVBARs and readback-compares
  them; `LOCK_SET`/`LOCK_RANGE` are sticky after iBoot **[M]**. AOP/PMGR/SRAM
  remain in the always-on domain across S2R; iBoot does not run on S2R.
- **Reset vector / KTRR** (`0xfffffff007138400..0xfffffff007138468`): only
  writable pre-lock input is `lockdown_done`; zero loops, one proceeds to lock
  KTRR lower/upper/lock then loads a validated handler **[B]**. No reset class
  removes this ordering for a core that resets through Apple's vector.

## Contradictions and corrections

- **Lane 12's "warm reset does not run iBoot"** is true for a core reset /
  CWRR / S2R wake (the PMGR/AOP or the core itself restarts at IORVBAR), but
  **not** for a full SoC warm reset, panic reboot, or WD1 watchdog reset:
  those re-enter BootROM → LLB → iBoot (observable as the phone rebooting to
  iOS), and iBoot's case-3 bootprep re-establishes IORVBAR, AMCC ranges/lock
  and reconfiguration lock before XNU. Do not merge the two reset classes.
- **Old report address drift:** the older `0x5ba4`/`0x17a64` quotes were
  from the 19H422 iBoot analyzed in section 8 of the November study, not this
  exact 18A8395 image. Exact 18A8395 iBoot at `:8777` has the traced bootprep
  at `FUN_0001770c`/`0x1770c` and IORVBAR writer `FUN_00006f60` (`0x6f60`);
  the disassembly above is authoritative for the target.
- **A10 AOP survival is not measured in this lane.** The strong observation
  "AOP instance survives AP resets/DFU entries" is an A9/j71t measurement
  (`docs/periph/ds-aop-running-image.md`, `ds-aop-takeover.md`) plus the
  always-on D101 `aop` node/PMGR facts; its transfer to T8010 watchdog/warm
  reset is **[I]** until measured.

## Candidate 1 (only promoted, conditional) — AOP-resident boot-time patch across AP-only watchdog/warm reset

**New missing edge.** The always-on AOP core and attacker code/SRAM survive
an AP-only reset (watchdog/WD1 or SoC warm reset), and execute during the
fresh BootROM/LLB/iBoot/XNU boot before XNU's `rorgn_lockdown` programs AMCC
lock `0x2000007ec` and before `machine_lockdown` locks KTRR.

**Available primitives (measured/static).**

1. Compromised iOS via Trigon/libkrw can stage ordinary DRAM and use the
   proven bounded AOP code-execution hook/PTEs (AOP mode 2/8 **[M]**) and
   AOP ordinary-DRAM write (mode 41 **[M]**); AOP SRAM firmware region
   `0x210e00000..0x210ed8000` is outside iBoot's reconfig lock range
   `[0x210ed8000,0x210edff00)` **[B/M]**, so a persistent payload in AOP
   SRAM/its page tables is not blocked by that lock.
2. The AOP is always-on on D101 (`aop` node `power-gates = <nil>` **[D]**;
   PMGR mini `ps_aop` `apple,always-on` **[D/S]**). Exact iBoot builds
   reconfiguration scripts/table and writes config locks only; it does not
   load, start or stop the AOP (exact reconfig code **[B]**, 19H422
   whole-image scan **[B/S]**); XNU's `AppleSPUFirmwareService`
   (`FUN_fffffff005f2569c`) is the component that loads/starts AOP firmware
   later, after the kernel is running **[B/S]**.
3. On a warm/watchdog reboot, iBoot case 3 runs `FUN_0001770c(3)`:
   IORVBAR and reconfig lock are locked, but **AMCC `0x2000007ec` is not
   written by iBoot**; exact XNU `rorgn_lockdown` (`0xfffffff007271db8`)
   writes AMCC lock later during early kernel boot **[B/lane 01]**. The
   kernel entry (`0xfffffff0071384e8` → `0xfffffff00713c074`) and reset vector
   page (`0xfffffff007138000+0x400`) are ordinary DRAM loaded by iBoot.

**Chain to m1n1 + Linux MMU-on (if missing edge holds).**

1. From compromised iOS, install an AOP-resident payload (persistent across
   AP reset; either continuing code in AOP SRAM/on-chip, or an auto-boot
   `0x210000600`/SRAM image that restarts if the AOP core is reset) and
   trigger a WD1/SoC warm reset without a host.
2. During the fresh boot, while DRAM has just been initialized and iBoot has
   loaded the kernel but before XNU's `0xfffffff007271db8` writes
   `0x2000007ec = 1`, the AOP payload locates the freshly loaded kernel image
   in DRAM (boot args/DT scan or known entry signature; no old DRAM contents
   required) and patches either the kernel entry (`_start` page) or the
   KTRR reset-vector page to branch to a staged m1n1 entry. Patching the
   entry before XNU's `machine_lockdown` leaves KTRR and AMCC lock unset;
   patching the reset vector leaves them bypassed on the next core reset.
3. m1n1 enters at EL1 with MMU off, KTRR/AMCC not locked, takes CPU1 via its
   own SMP/CPU-start path and boots Linux with MMU on. Because the lock
   write was bypassed (not defeated), Linux's MMU-on execution is not denied
   by KTRR.

**Why existing negatives do not already falsify it.** The closed IORVBAR
state-L/CWRR measurements, mode-50 S2R AMCC/locked-IORVBAR results, EDITR
rejections, Fender AMCC mode-54 rejection and event-7 lock stickiness all
describe a **same-boot AP-resident actor** or a **late S2R callback after
event 7**. They do not measure an AOP actor executing during a newly
started boot before XNU's first lockdown. This is not the state-L/CWRR race
nor a same-value write claim; it relies on the boot chain's AMCC lock being
not yet programmed plus an always-on actor.

**Strongest objection / falsifiers.**

- **If a T8010 watchdog or SoC warm reset resets the AOP core/SRAM/remap
  (or clears RUN and auto-boot without resuming SRAM), the actor does not
  survive.** A9 sibling evidence shows survival across AP resets/DFU
  entries, not a T8010 watchdog reset; a clean T8010 Linux boot found the
  AOP not running, so survival is not universal.
- **If AMCC `0x2000007ec` (or the AMCC write filter) is not cleared by the
  reset class**, AOP writes to the protected kernel/reset-vector range fail
  (analogous to mode 54), and the DRAM-patch route dies. TZ0 reset-domain
  pre-check is indirect; no direct `0x7ec` post-reset read exists.
- **If iBoot or BootROM stops/halts AOP, or XNU stops/reloads it before the
  patch window**, no early code runs. If AOP cannot execute continuously
  through reset/boot without services/timer, the payload dies.
- **If old DRAM cannot be assumed retained, m1n1 bytes still need a
  post-reset source.** Free AOP SRAM after the 0xA3780 main image in the
  0xD8000 region is about 0x34880 (215 KB), while gzip of local m1n1 is
  ~254 KB; a compression/staging split or an extra loader step is required
  unless DRAM retention is separately proven. This is an implementation
  blocker, not a proof of impossibility.
- **If the kernel's entry page/base cannot be located or written in the
  short pre-lock window** (cache coherency, iBoot timing, AOP mapping), the
  patch misses; no guarantee from mode 41's awake-iOS timing.

**Smallest decisive test specification (no code/device action).**

1. On a disposable tethered boot, install a benign AOP-resident counter/
   marker (existing reversible AOP hook geometry) that records a value in
   AOP SRAM and increments only while AOP executes. Trigger one controlled
   AP-only watchdog/SoC warm reset; before XNU loads/starts AOP, read AOP
   `CPU_CONTROL/auto-boot`, AOP SRAM marker and a boot-generation counter
   through a read-only early-boot probe.
2. Pass = AOP code/marker is retained and the counter advanced across the
   reset boundary during early boot; fail = AOP/SRAM cleared, core stopped, or
   marker never advances. In the same early-boot window, read AMCC
   `0x2000007ec` and `0x200000794` before XNU's `rorgn_lockdown`; pass for the
   second leg = `0x7ec=0` (or other evidence the write filter is open).
3. Only if both pass, have AOP write a harmless sentinel into zero padding
   of the freshly iBoot-loaded kernel image and verify it from an independent
   AP path before XNU `0xfffffff007271db8` runs. Any failure stops the route;
   do not turn this into a device flight without an owner-approved recovery.

**Implementation unknowns.** T8010 AOP core/SRAM/auto-boot persistence across
WD1/SoC reset; reset value of AMCC `0x7ec`/write filter on that reset;
whether AOP can run a persistent periodic/polling payload during iBoot;
whether AOP write admission reaches DRAM in the boot-time window; AOP SRAM
free space vs compressed m1n1 staging; locating freshly loaded kernel entry
and coherency; CPU1 handling and boot_args handoff to m1n1.

## Rejected / unpromoted reset-domain ideas

- **State-L/CWRR IORVBAR window:** measured closed (IORVBAR lock=1 during
  both, EDITR rejected) **[M]**; do not recast as a new domain.
- **S2R unlocked window / AMCC transient:** measured `0x7ec=1->1` and event-7
  IORVBAR already locked at earliest retained dispatch **[M]**; no early
  autonomous actor with a writable target is evidenced.
- **Cluster power collapse + AOP rewrite of IORVBAR:** no evidence that a
  T8010 cluster-only collapse clears the IORVBAR lock; no measured AOP write
  admission to IORVBAR; event-7 ordering locks it before release on a real
  S2R-class cut. Not promoted.
- **PMGR AOP-domain reset to clear reconfiguration lock (AP stays alive):**
  PMGR mini domains exist (`ps_aop*`, `0x210200000+0x80000` range) and the
  driver exposes bit-31 reset, but there is no evidence these reset the
  `0x21000011c/120` lock registers, and resetting AOP would stop the only
  wake/reconfiguration engine; speculative, not promoted.
- **Retained DRAM code on ordinary reboot/watchdog:** expressly not assumed;
  no execution path before verified boot chain; boot chain re-locks before
  any AP code.
- **Full cold boot / iBoot target-5 diag path:** boot-chain only, requires
  NVRAM/host/diag image and is outside the untethered iOS continuation;
  already covered by lane 12.

## Short result for orchestrator

Reset-domain audit finds **0 complete routes** and **1 conditional
candidate** distinct from the closed same-boot races: AOP code/SRAM surviving
an AP-only watchdog/warm reset and patching the freshly loaded kernel before
XNU writes AMCC lock `0x2000007ec` and KTRR lock, yielding m1n1/Linux with
MMU on. Its decisive unknown is T8010-specific AOP persistence/execution
across that reset class and whether the AMCC write filter is open in the
boot window (plus m1n1 staging without assumed DRAM retention). All other
reset classes either preserve the locks (core stop/start, CWRR, cluster,
S2R) or re-run the verified iBoot/XNU boot chain and lock before any
controllable AP actor runs.
