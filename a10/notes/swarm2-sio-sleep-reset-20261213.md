# Swarm lane 2 — SmartIO (SIO) power and execution across the A10 sleep/reset window

Date: 2026-12-13. Research only: no device, no phone, no source or ledger edits.
Target: iPhone9,3 / D101AP / T8010 (A10), iOS 14.1 **18A8395**, kernelcache
`build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`
(UUID `597E91FD-B237-853B-BAE5-E2E6DEBD2289`), shared Ghidra `:8784`;
SmartIO firmware `build/iphone7-logs/fw-d101/lib/firmware/apple/t8010-smartio.bin`
(557,152 B, SHA-256 `408adbb05e75469cbd9c4d94624fd116ae58be5f87cf40b5e495242a83140bcb`),
shared Ghidra `:8795`; exact 18A8395 D101 device tree
`build/kc/iphone7/dt/d101.json` (rendered for reading as `build/adt-dl-t8010/d101.txt`,
19H422; the `sio`, `sep`, `aop`, `pmgr`, `pmu`, `cpu0/1` nodes match between the two
renditions and with the checked-in Linux DTS derived from them).

Evidence tags: **[M]** device measurement already recorded in the repo; **[B]** read
in the exact binary (Ghidra or the checked-in source); **[D]** device tree / IORegistry;
**[S]** workspace source (Linux driver, m1n1); **[I]** inference, explicitly not
measured; **[U]** unknown.

## 0. Verdict

**No.** SmartIO cannot be the autonomous pre-KTRR actor. During the S2R window that
the warm-jump route needs, SmartIO is, with high confidence, both unpowered and not
executing; and even in the one variant where it *is* powered (a CPU0-only reset with
the SoC awake) it has no trigger and no writable target. The timing closes it.

Three independent legs, each sufficient on its own:

1. **Apple stops it before sleep and restarts it after wake.** The exact 18A8395
   `AppleSmartIO` kext handles `kIOPlatformSleepAction` by sending a synchronous
   control message — endpoint 0, **opcode 4**, parameter 0 — and then `IOSleep(10)`.
   Its `kIOPlatformActiveAction` handler clears the state and calls
   `AppleA7IOP::startCPU(firmware)` again. iOS's own model is that the IOP is not
   running after S2R. **[B]**
2. **Its core is on a normal, gateable PMGR domain.** The D101 ADT gives the `sio`
   node `power-gates = [90]` (PMGR `0x20e080168`), `clock-gates = [90 4]`,
   `ignore-gating = <nil>`, and **no** sleep-prep function. The AOP by contrast has
   `power-gates = <nil>` and lives in the always-on AOP PMGR window. The S2R state is
   a PMU-driven hibernate-class rail cut (`pmu go hib`, `function-suspend_helper =
   S2RT`); nothing in the SIO path keeps its core domain alive. **[D]+[B]+[S]**
3. **The window has one owner, and it is the AOP.** The pre-KTRR interval is
   AOP reconfiguration event 7 (`AOP_DDR_AWAKE_POST`), which writes both IORVBARs
   with the lock bit already set from AOP SRAM slots `0x210edeff0` / `0x210edf018`,
   and then releases CPU0 through the PMGR CPU-start registers. Measured at the
   earliest retained AOP dispatch, IORVBAR is already locked. SmartIO is not part of
   that engine and cannot be scheduled into a microsecond window it cannot observe.
   **[B]+[M]+[I]**

Overall probability that a SmartIO-based pre-KTRR write is viable: **1–2 %**.
Probability that the SIO core domain is unpowered during S2R: **~90 %**.
Probability that the SIO firmware is not executing in the pre-KTRR window given that
the domain is powered: **~95 %**. The residual is a hypothetical retained-RUN
auto-boot, addressed in §6 and by the decisive test in §9.

---

## 1. What SmartIO is on this SoC (exact facts)

### 1.1 Device tree (D101, exact)

`build/kc/iphone7/dt/d101.json` (`arm-io/sio`), rendered in
`build/adt-dl-t8010/d101.txt`; values below are the exact 18A8395 ones:

| Property | Value |
|---|---|
| `compatible` | `iop,t8010`, `iop,s8000` |
| `reg` | `0xae00000` size `0x10000` → **PA `0x20ae00000`–`0x20ae0ffff`** |
| shim (Linux DTS `reg-names = "shim"`) | `0x20a000000` size `0x2000` |
| `interrupts` | `[211 210 213 212]` (AIC; send-empty, send-not-empty, recv-empty, recv-not-empty) |
| `clock-gates` / `clock-ids` | `[90 4]` / `[278 279]` |
| `power-gates` | `[90]` → `0x80000 + 4*90 = 0x80168` = **PMGR `0x20e080168`**, the `sio_p` core-power domain (Linux DTS `ps_sio_p`); its parent is `ps_sio_busif` at `0x80160` (gate 88), and the Linux DTS marks the top `ps_sio` at `0x80170` (gate 92) `apple,always-on` ("Core device") |
| `ignore-gating` | `<nil>` (gating not suppressed) |
| `iop-version` | 1 |
| `role` | `"SIO"` |
| children | `iop-sio-nub` (`iop-nub,sio`) → `sio-dma` (`sio-dma-controller`) |
| **sleep-prep** | **absent** (compare `sep:` which has `function-sep_sleep_prep: 28:SSlp(0x7f)`) |

The A9 live IORegistry shows the same object graph instantiated:
`iop-sio-nub <AppleA7IOPNub>` → `sio-dma <AppleSmartIODMANub>`, with
`AppleSmartIO`, `AppleSmartIOControl`, `AppleSmartIOCommand`(×528),
`AppleSmartIODMA`(×16) instance counts in `IOKitDiagnostics`
(`build/firmware/private/IODeviceTree.txt`). The A10 kext is the same design
(`AppleSmartIO-230` source path in the 18A8395 `__cstring`). **[D]+[B]**

### 1.2 Wrapper and mailbox register map (exact, from the checked-in Linux driver)

`patches/audio/0007-soc-apple-add-SIO-core.patch`, `apple-sio-core.c`:

| Offset | Name | Meaning |
|---|---|---|
| `+0x0008/0x0010` | `REMAP_AP_LO/HI` | AP physical address of the firmware/region |
| `+0x0018/0x0020` | `REMAP_IOP_LO/HI` | IOP-side virtual address (driver writes 0) |
| `+0x0028/0x0030` | `REMAP_SIZE_LO/HI` | region size |
| `+0x0038` | `REMAP_ENABLE` | 1 = remap active |
| `+0x0044` | `CPU_CONTROL` | **bit 4 = `CPU_RUN`** |
| `+0x080c` | `TIME_CONTROL` | bit 1 = time-sync enable |
| `+0x0b84/0x0b88` | IRQ status (legacy/current) | mailbox interrupt status |
| `+0x0c00/0x0c04` | queue init/start B | |
| `+0x4000/0x4004` | queue init/start A | |
| `+0x4008/0x4010` | TX status / TX message | AP → SIO |
| `+0x4020/0x4038` | RX status / RX message | SIO → AP |
| `+0x0c030/0x0c038` | `TIME_LO/HI` | AP timebase handed to the IOP |

Message encoding (`linux/soc/apple/sio.h` consumer in the same series):
`endpoint[7:0]`, `tag[15:8]`, `opcode[23:16]`, `parameter[31:24]`, `data[63:32]`.
Firmware boot message: opcode `0x6d` (`READY`), parameter `0x03`
(`SMARTIO_PROTOCOL_VERSION` in the kext). Error opcode `0x6a`.

Start/stop sequence the driver uses **[S]**:

```text
start:  REMAP_IOP_LO/HI = 0; REMAP_SIZE = ALIGN(fw,4K); REMAP_AP = dma;
        REMAP_ENABLE = 1; QUEUE_INIT_A/B = 0x1111; QUEUE_START_A/B = 1, 0x1000;
        RX_STATUS |= MBOX_ENABLE; TIME_CONTROL &= ~2; TIME_LO/HI = cntvct;
        TIME_CONTROL |= 2; CPU_CONTROL |= CPU_RUN; wait READY 5 s
stop:   CPU_CONTROL &= ~CPU_RUN; read back; REMAP_ENABLE = 0
```

This is the same order iOS uses (`AppleSmartIO::start`: `_cpu->startCPU(_firmware)`,
after which the firmware's OS-active message publishes the DMA nub;
`getControl()->suspend()` on sleep).

### 1.3 Firmware model

AArch32 A7IOP image, base 0, 557,152 B. Reset vector at VA 0 is
`b 0x1040`; the other seven ARM vectors are `b .` (spin). `0x1040` sets VBAR,
configures caches/access, calls two image entry points and never returns.
`FUN_0000687c` (Thumb) is the cold/warm init gate: it checks the marker word at
`0xa238` (`"cold"` = `0x636f6c64` → run the init table at `0x9ec0..0x9eec`, then
set `"warm"` = `0x7761726d`). The firmware is a command/polling engine with a
host-programmed LPAE mapper (`FUN_00001738` builds 4 KiB L2/L3 tables at
`0xd000`/`0xe000`; `FUN_000018a6` maps a 36-bit PA; opcode 3 carries the page
number — this is lane 4's finding, not re-derived here). **[B]**

No periodic timer that could fire into the AP's reset window was found; the only
time input the AP gives it is `TIME_LO/HI` (`+0xc030/0xc038`), which is the AP's
architectural counter — and that counter is stopped/corrected across S2R
(`wake_abstime` + `cpu_timebase_init`). An absolute-deadline payload therefore
cannot identify the pre-KTRR window. **[B]+[I]**

---

## 2. Apple's shutdown/wake path, exact 18A8395 code

All addresses are unslid kernel VAs; the Ghidra project names only two of them,
the rest are `FUN_*` and are described by behaviour.

| Function | Address | Role |
|---|---|---|
| `AppleSmartIO::start` | `0xfffffff00675c1b4` | binds the `AppleA7IOP` nub (`this+0x4c8`), creates the firmware object (`this+0x4d0`), sets the doorbell action `0xfffffff00675c318`, calls `[cpu vtable+0x540] = AppleA7IOP::startCPU(firmware)` |
| OS-active message handler | `0xfffffff00675c570` | requires state 0, sets state 1, publishes the DMA nub on first boot |
| `AppleSmartIO_platform_action` | `0xfffffff00675c910` | the four platform-action keys (sleep / quiesce / active / default) |
| sleep branch | `0xfffffff00675c9a0…0xfffffff00675c9e4` | `getControl()` → `AppleSmartIOControl::suspend()` → `state = 0` → `IOSleep(10)` |
| active branch | `0xfffffff00675ca24…0xfffffff00675ca40` | `state = 0`; `x1 = this+0x4d0` (firmware); `x0 = this+0x4c8` (A7IOP); `call [cpu+0x540]` = `startCPU(firmware)` |
| `AppleSmartIOControl_suspend` | `0xfffffff00675ed28` | builds `AppleSmartIOCommand`, bytes `+0x70 = 0` (endpoint 0, tag 0), `+0x72 = 4` (**opcode 4**, parameter 0), calls `endpoint->sendMessage(cmd, 0, wait = 1)` |
| endpoint send | `[endpoint vtable+0xe8]` | synchronous mailbox round-trip (kext strings: `"Sending Sync Message…"`, `"Sync Message Resp… InFlight"`) |
| `AppleA7IOP::startCPU` | `[cpu vtable+0x540]` | class `AppleA7IOP` (`AppleA7IOP-147.0.1`); warning string `"AppleA7IOP(%s):WARNING: CPU already running"` |

Decompiled sleep branch (faithful to the disassembly):

```c
/* kIOPlatformSleepAction */
for (i = 0x1b; i < 0x99; i++)                 /* 126 endpoint slots at this+0x1b*8 */
    if (this->endpoint[i] && this->endpoint[i]->getState() != 0)
        panic("endpoint in use");
control = this->getControl();                 /* vtable +0x550 */
control->suspend();                          /* EP0 OP=4 PARAM=0, synchronous */
this->state = 0;                             /* this+0x4e0 */
IOSleep(10);
```

```c
/* kIOPlatformActiveAction */
for (i = 0x1b; i < 0x99; i++) { ... same idle check ... }
this->state = 0;
if (this->firmware) {                        /* this+0x4d0 */
    cpu = this->cpu;                         /* this+0x4c8, AppleA7IOP */
    cpu->startCPU(this->firmware);           /* vtable +0x540 */
}
```

Two details matter:

* The sleep message is **synchronous**: the IOP must be alive, decode OP 4 and
  reply before `suspend()` returns. So the IOP is running at T1, and only after
  that does the platform continue into CPU parking. It is not running because of
  anything that happens later.
* On wake the driver re-issues `startCPU(firmware)` and resets its state to 0, so
  the firmware is expected to boot again and re-send OS-active. That is only sound
  if the IOP is not running at that point.

---

## 3. The S2R timeline and the window

`W` below is the pre-KTRR window the warm-jump route needs: from the moment CPU0
leaves reset until the reset vector writes the KTRR lock.

| # | Actor | Action | Evidence |
|---|---|---|---|
| T0 | `IOPMrootDomain::sleepSystem` | sleep gate; IOKit `setPowerState(kIOSleepState)` cascade, children before parents | **[B]** A9 20H350 `0xfffffff0077e5a10` + IOKit semantics **[I]** |
| T1 | `AppleSmartIO` | endpoint idle check; **EP0 OP=4 sync message**; `state=0`; `IOSleep(10)` | **[B]** §2 |
| T2 | `AppleARMCPU` | secondaries `function-enable_core(0,0,0)`; boot CPU `IOCPURunPlatformQuiesceActions()` | **[B]** A9 `0xfffffff0059b6448`; A10 same class/shape |
| T3 | `_ml_arm_sleep` | waits for `cpu_sleep_token='SUSP'`; `wake_abstime`; `CPU_CFG.bit24=1`; `CYC_OVRD[25:24]=3`; every core `dsb/isb/wfi`, non-returning | **[B]** 18A8395 `0xfffffff007272c5c` → `0xfffffff00713ce5c`; A9 `0xfffffff0072d83d4` |
| T4 | PMU D2365 | `function-suspend_helper = S2RT`: trims GPIO wake mask, dumps EVENTS/IRQMASK/GPIOCFG, logs `pmu go hib`, calls the PMGR S2RT | **[B]** A9 `0xfffffff006bbb380`; **[D]** `pmu` node |
| T5 | `ApplePMGRFunctionStartS2RTimer` | writes the S2R timer registers — kext offsets `0x400c ← 2`, `0x4010 ← 1` (A9 20H350 equivalent: group `0x2a`, offsets `0xc`/`0x10`) — and logs `"ApplePMGR: Starting S2R timer"` | **[B]** 18A8395 `0xfffffff0069baf9c`; A9 doc |
| T6 | S2R sequencer (hardware) | S2R timer expires → AP island and **all non-AON power domains** off, main rails cut by the PMU, DRAM self-refresh; AOP + PMGR + SRAM + PMU remain | **[I]** from the AON structure: AOP has no PMGR gate, SIO has gate 90; `pmu go hib` is a hibernate-class cut |
| T7 | wake source | AOP channel (`AOP.PMU`, `AOP.CPUWakeupAP`, …) → AP island power-up | **[D]** `pmgr/ap-wake-sources` |
| T8 | AOP reconfiguration engine | **event 7 = `AOP_DDR_AWAKE_POST`**: writes CPU0/CPU1 IORVBAR from AOP SRAM `0x210edeff0` / `0x210edf018`, **lock bit already set**; AMCC lock replay | **[B]+[M]** ledger + `a10-aop-sleep-entry` |
| T9 | AOP / reconfig script | CPU0 release: PMGR `0x20e0d4004 ← 1<<0`, `0x20e0d4008 ← 1<<0` (m1n1 T8010 `CPU_START_OFF_S8000 = 0xd4000`) | **[S]** m1n1 `smp.c`; order **[I]** |
| **W** | CPU0 | reset vector at PA `0x8037b0000`: reads `lockdown_done`, `ctrr_begin`, `ctrr_end`, two `__pinst` words; `lockdown_done` is the only writable input; writes the KTRR lock; then the per-CPU handler | **[M]** ledger; lane 7/8 re-derivation |
| T10 | kernel | `common_start_cpu` → `arm_init_idle_cpu` → `cpu_idle_exit(TRUE)` | **[B]** A9 `0xfffffff00718b270/0xfffffff0072dae28` |
| T11 | `AppleSmartIO` | `kIOPlatformActiveAction`: `state=0`, `startCPU(firmware)`, firmware boots, OS-active, kext re-init | **[B]** §2 |

**Window ownership.** W sits between T9 and T10. At T8 the AOP has already
published the locked IORVBAR; the measured earliest retained PMP dispatch after a
real sleep read `0x033e8001` (lock = 1, `timing = already-locked`). The event-7
script and the CPU release are the same reconfiguration engine's work, and the
engine must write IORVBAR before releasing the core (otherwise the core would start
from a stale vector). Therefore no AP software and no peripheral is scheduled inside
W — only the AOP sequence that *is* the window. **[M]+[I]**

The SIO's role in this timeline is exactly two points: T1 (told to suspend) and
T11 (restarted). There is no SIO point between T6 and T10.

---

## 4. "Powered?" — the domain analysis

Facts:

1. SIO core power = PMGR gate 90, register `0x20e080168` (`sio_p`); its parent is
   the busif gate 88 at `0x20e080160`; the top `ps_sio` at `0x20e080170` is the
   Linux DTB's `apple,always-on` "Core device". `ignore-gating` is nil and there is
   no sleep-prep function, unlike SEP (`SSlp(0x7f)`) and the PMU's `S2RT`.
2. Because the *top* SIO domain is the one the DTB keeps always-on, the wrapper
   registers at `0x20ae00xxx` (including `CPU_CONTROL`, `REMAP`, IRQ status) are
   expected to remain readable even when the IOP core power (`sio_p`) is dropped —
   that is the design intent of the always-on marker and it is what makes the
   decisive test in §9 safe and meaningful. A retained `RUN` bit would be visible;
   the core it names would still be unpowered.
3. The AOP has `power-gates = <nil>` and its own PMGR window at `0x210200000`
   (`aop` at `+0x80000` marked always-on). It is the only IOP node in the D101 DT
   with no power gate at all.
4. There is **no central sleep list** on this SoC: normal runtime gating is
   per-driver `setPowerState` via `ApplePMGRFunctionPowerGate`. S2R is different:
   it is a PMU-driven hibernate-class transition (`pmu go hib`) armed by `S2RT`,
   with the PMGR sequencer cutting the non-AON domains. The PMGR kext has no
   device list for it; only `quiesceHW`/`quiesceACC` and the SEP prep run late, and
   neither gates SIO.
5. No power-management call (`PMinit`, `registerPowerDriver`, `setPowerState`, or a
   PMGR `function-power_gate` lookup) appears in the SIO code read for this pass —
   start, both platform-action branches, the OS-active handler and the control
   suspend. Its only sleep handling is the platform action, so it never drops a PMGR
   reference. Its silence is irrelevant anyway — the S2R sequencer does not consult
   driver references.

Conclusion: SIO's core domain is cut at T6 with the rest of the non-AON SoC. The
top wrapper domain may retain (which is why its registers stay readable), but the
core, its SRAM and its clock do not. **[D]+[B]+[S]+[I]**

Residual uncertainty (~10 %): the exact S2R keep-set is silicon state that we have
not read out. `ps-regs` in the ADT is a *validity* map of the per-gate power-state
register blocks (`{window, offset, mask}`: `0x80000`/`0x0e07`, `0x80100`/`0xfffff7ff`,
…), not a keep list, so it cannot settle this statically. The decisive test in §9
measures it directly.

---

## 5. "Executable?" — RUN, remap, mailbox and clocks

Even granting power, four independent things would have to be true for SmartIO to
execute inside W, and each is false or unmeasured:

| Requirement | Reality | Evidence |
|---|---|---|
| CPU released (`CPU_CONTROL.RUN=1`) | iOS clears state and *calls `startCPU`* on wake; the sleep path only sends a suspend message. If the core were meant to keep running, `startCPU` would hit `"CPU already running"` on every wake | **[B]** §2 |
| Clocks on | SIO lists PMGR clock gates 90 and 4; nothing in the ADT marks either sleep-retained, and the core clock is part of the gated domain | **[D]** |
| Firmware resident and running | Firmware is loaded into AP DRAM and mapped through `REMAP`; DRAM is retained, but the core state is reset by the domain cycle. On the retained-RUN hypothesis the core would boot from the remap at power-up — see §6 | **[S]+[I]** |
| A wake source inside W | The only inputs are the AIC mailboxes 211/210/212/213 (AP-driven doorbells) and the AP timebase. The AIC is not running until the kernel re-initializes it; the AP timebase is stopped and corrected across S2R | **[D]+[B]** |

Mailbox lifetime: the rings and command pools are AP DRAM allocations owned by the
kext (`AppleSmartIOCommand`, 528 instances on the A9 live system). They survive S2R
because DRAM is retained, and the kext does *not* reallocate them on wake — it only
calls `startCPU`. So a stale command left in a ring before sleep would still be
there when the firmware re-boots at T11. It is consumed by the restarted firmware,
which happens during IOKit's platform-active wake, long after the reset vector has
locked KTRR.

---

## 6. The one case where SmartIO is powered: CPU0-only reset

The ledger's proven "ordinary-idle reset catch" resets CPU0 while the SoC stays
awake. In that case SIO's domain is on, its clocks are on, and its firmware is
running. SmartIO *is* executable. It still loses:

1. **No trigger.** Nothing announces CPU0's reset to SIO. Doorbells come from the
   AP (which is the resetting core); the firmware has no timer tied to the CPU reset
   domain. The reset-catch window is tens of microseconds.
2. **No target.** During a core-only reset there is no AOP event 7; IORVBAR still
   holds the boot value with lock = 1 (it is locked at boot, and the P0 measurement
   after a real sleep also read lock = 1), so a write is refused. The reset vector's
   only writable input is `lockdown_done`, a core-local register no peripheral can
   reach.
3. **No authority for the alternative.** The only other useful act would be to write
   the reset vector page (PA `0x8037b0000`) or a KTRR input in DRAM. That page is
   inside the AMCC read-only range (`covered=yes`), and the GFX/Fender flights
   already measured that a non-CPU requester store to an AMCC-covered page is
   rejected (`MCCAFERRLOG[0]=0x04a14100`). SmartIO is at best the same class of
   requester, and lane 4's identity read is still the gate for even a CPU-private
   read.

So the core-only case does not reopen the route: the peripheral is alive but blind
and late, and its plausible targets are locked or AMCC-protected. **[M]+[I]**

### 6.1 The retained-RUN corner (the only untested variant)

If the wrapper retains `CPU_CONTROL.RUN=1`, `REMAP_ENABLE=1` and the firmware DRAM
image across the SIO core gate, then the core could boot as soon as the domain is
restored — possibly before the kernel reaches T11. That is the only variant where
"SmartIO executes inside W" is even physically possible. Against it:

* iOS's own wake calls `startCPU`; the A7IOP class treats an already-running CPU as
  a warning condition, so a systematic auto-boot would be visible in Apple's logs;
* the firmware's boot path ends waiting for mailbox commands, and no AP-side actor
  exists in W to send one;
* even if it ran, it would need a pre-armed, time-triggered payload that does not
  exist in the shipped firmware (no `TIME_*` deadline feature was found).

This corner is what the decisive test measures, and it is why the residual
probability is 1–2 % rather than zero.

---

## 7. Attack shapes considered and why each closes

| Shape | Why it closes |
|---|---|
| SIO firmware writes IORVBAR during W | IORVBAR is written (locked) by AOP event 7 before CPU0 is released; measured lock = 1 at the earliest retained dispatch |
| SIO firmware writes the reset-vector page / KTRR inputs | AMCC-covered (`covered=yes`); the measured non-CPU requester refusals were the GFX/Fender accelerators, and SmartIO's authority is still lane 4's open question — but even a passing identity read would not help, because the core-local `lockdown_done` is unreachable and the reset vector relocks before any AP-visible point |
| SIO holds or re-releases CPU0 at a chosen time | Release is the PMGR CPU-start write; releasing *is* what starts the vector, so the lock cannot be skipped. No SmartIO path to PMGR was found |
| SIO is pre-armed with a timebase deadline | The AP timebase is stopped and corrected across S2R; the window has no predictable absolute time |
| SIO keeps the AP awake / blocks sleep | The S2R cut is PMU/PMGR hardware; driver-level objections only block the sleep request, they do not create a window with KTRR clear |
| SIO signals the AP during W | AIC is off and re-initialized by the kernel after W; mailbox IRQs are AP-driven |
| SIO DMA into a ring the kernel reads at resume | The message would be consumed at T11, after KTRR is locked |

---

## 8. Relationship to the other open routes

This lane does not change the ledger's ranking:

* the AOP retained-callback route remains the only measured autonomous controller
  inside the window (25,609 classified callbacks across a real type-7 sleep);
* the SmartIO firmware-mapper discriminator (lane 4, ledger "Exact next work" 6)
  remains worth flying as a *requester-authority* question, not as a timing route;
* nothing here reopens the measured-closed EDITR, AMCC, post-lock private-fetch or
  late-IORVBAR routes.

---

## 9. Decisive test

**One flight, read-only, no new firmware, no writes to SIO.** It answers both legs
(power and execution) in the same window, using the already-proven AOP retained
callback that runs at the AOP deep-state entry and return.

Instrument the existing retained AOP hook (the mode-38 family used for the P0
measurements) to sample, at **both** callbacks, and log through retained AOP SRAM:

| Sample | Address | Pass (route closed) | Fail (route open) |
|---|---|---|---|
| SIO core gate state | `0x20e080168` (gate 90 `sio_p`; decode target/actual sub-state per the PMGR protocol: actual `(v>>4)&0xf`, target `(v>>16)&0xf`) | actual = 0 (off) at the deep-entry callback | actual ≠ 0 after the cut |
| SIO busif / top gate | `0x20e080160` (gate 88), `0x20e080170` (gate 92, DTB always-on) | recorded | — |
| SIO wrapper identity | `0x20ae00000` | stable | — |
| `CPU_CONTROL.RUN` | `0x20ae00044` bit 4 | 0 | 1 while the core gate is off (retained-RUN corner) |
| `REMAP_ENABLE` | `0x20ae00038` | 0 or 1, recorded | 1 with RUN=1 |
| mailbox/IRQ status | `0x20ae00b88`, `0x20ae04008`, `0x20ae04020` | recorded | — |

Procedure: existing mode 38 ARM → mode 50 `IOPMSleepSystem` → mode 39 CHECK → mode 40
ROLLBACK, with the sampler extended to the SIO/PMGR addresses. The hook is bounded
and tail-calls the original target on every invocation, exactly as in the P0 work.

* **Pass** = gate actual 0 at the deep-entry sample (before event 7 / CPU release)
  and RUN 0. Power is dead inside W; the route is `CLOSED [M]` and no further SIO
  work is warranted.
* **Fail** = gate actual ≠ 0 at the deep-entry sample. Then, and only then, run the
  follow-up execution test: read a retained DRAM counter that a pre-armed firmware
  loop increments (requires the lane-4 mapper work), sampled at both callbacks. A
  counter that advances while the AP is off is the only positive evidence of
  autonomous SmartIO execution inside W.

There is no cheaper decisive pre-test: Linux's s2idle is shallower than iOS S2R, so
a Linux measurement of the gate cannot substitute, and the AOP sampler is the same
mechanism that already produced the P0 receipts.

Cost: one extended sampler build and one flight; no SIO writes, no firmware changes,
no AMCC/protected-memory writes.

---

## 10. Probabilities

| Claim | Probability | Basis |
|---|---|---|
| SIO core domain off during S2R | **90 %** | gate 90 is a normal gated domain; AOP alone is ungated; PMU hibernate-class cut; no sleep-prep |
| SIO firmware not executing in W, given power | **95 %** | synchronous suspend at T1; `startCPU` on wake; state machine reset; AIC/timebase dead |
| SIO could be pre-armed to fire inside W | **< 1 %** | no deadline feature in firmware; AP timebase invalid across S2R; window is µs and unobservable |
| Any SmartIO-based pre-KTRR write works | **1–2 %** | product of the above plus target locks (IORVBAR lock, AMCC) |
| The decisive test resolves the power leg | **> 95 %** | same sampler that already read PMGR/AOP/CPU0 registers in the window |

---

## 11. Open items (explicitly not measured)

1. **S2R keep-set**: which PMGR gates the sequencer retains. Not readable from the
   kext; `ps-regs` is a validity map, not a keep list. Resolved by §9.
2. **SIO firmware OP-4 handler**: the exact instruction that parks the core was not
   located in this pass. The AP-side contract (synchronous reply, `startCPU` on
   wake) bounds its behaviour even without the exact firmware address.
3. **Wrapper retention**: whether `RUN`/`REMAP_ENABLE` survive the core gate. This is
   the retained-RUN corner; §9 measures it.
4. **A10 AOP event-7 full command list**: the ledger's mode-1 inventory parsed 643
   commands and found the two IORVBAR writes; it did not publish a per-command
   address list, so the presence of the PMGR CPU-start writes inside event 7 is
   inferred, not read.

## 12. Reproduction

```sh
# kernelcache, exact target
GHIDRA_MCP_URL=http://127.0.0.1:8784/mcp scripts/ghidra.py decompile_function_by_address \
    address=fffffff00675c910        # AppleSmartIO_platform_action
GHIDRA_MCP_URL=http://127.0.0.1:8784/mcp scripts/ghidra.py decompile_function_by_address \
    address=fffffff00675ed28        # AppleSmartIOControl::suspend
GHIDRA_MCP_URL=http://127.0.0.1:8784/mcp scripts/ghidra.py decompile_function_by_address \
    address=fffffff00675c1b4        # AppleSmartIO::start
GHIDRA_MCP_URL=http://127.0.0.1:8784/mcp scripts/ghidra.py decompile_function_by_address \
    address=fffffff0069baf9c        # ApplePMGRFunctionStartS2RTimer body

# SmartIO firmware
GHIDRA_MCP_URL=http://127.0.0.1:8795/mcp scripts/ghidra.py get_program_info
GHIDRA_MCP_URL=http://127.0.0.1:8795/mcp scripts/ghidra.py decompile_function_by_address \
    address=0000687c                # cold/warm init gate (Thumb)

# ADT / driver
grep -n "sio:" -A24 build/adt-dl-t8010/d101.txt
grep -n "power-gates\|clock-gates\|function-sep_sleep_prep\|function-suspend_helper" \
    build/adt-dl-t8010/d101.txt
grep -n "#define APPLE_SIO" patches/audio/0007-soc-apple-add-SIO-core.patch
```

Related: `docs/kpp/A10-WARM-JUMP-LEDGER.md`,
`docs/kpp/experiments/a10-aop-sleep-entry-20261210.md`,
`docs/power/ds-idle-sleep.md`,
`docs/power/ds-suspend-s2idle.md`,
`docs/iphone7/s2idle-display-re-20261209.md`,
`docs/kpp/research/lane6-fabric-l2-requester-20261213.md`.
