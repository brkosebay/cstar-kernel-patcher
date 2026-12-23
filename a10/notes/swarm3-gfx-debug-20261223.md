# Lane 09 — Actual A10/G9P GPU and debug hardware; Quark applicability

Date: 2026-12-23. Target: iPhone9,3 / D101AP / Apple T8010 (A10), iOS 14.1
18A8395. Research only: no phone, probe, source edit, build, commit, service
launch, or new Ghidra process. Exact kernelcache:
`build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`
SHA-256 `ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419`
(read-only analysis on shared Ghidra `:8784`; identity verified).

Marks: **[M]** existing device measurement/ledger; **[S]** static from exact
local source/DT/binary for this target; **[B]** supporting binary/source from a
different build/SoC (not exact A10 proof); **[P]** public report/writeup;
**[I]** inference; **[U]** unknown.

## Verdict

**0 candidates. Grounded negative for Quark/A12-A13-style GPU debug as a new
A10 capability, and for any hypothetical A10 GPU debug window as an authority
beyond the already-controlled ARM32 GFX firmware ("Fender" in the KPP
reports).**

The conclusion is not "a device tree node is absent, therefore no hardware
exists." It rests on four independent points:

1. The exact A10 GPU subsystem is a PowerVR-derived RGX G9P block (`0x201000000`)
   plus the Fender control/window block (`0x201d00000`) and an AppleA7IOP V2
   coprocessor `gfx-kf` (`0x201d20000`) running 32-bit ARM firmware. It is not
   the A12/A13 AGX block Quark targets. **[S][B]**
2. Quark's register addresses (`0x206000000`, `0x206010000`, `0x206040000`) do
   not identify GPU debug on T8010: exact D101 DT assigns
   `0x206000000..0x206000fff` to a PMGR bridge-6 page, and the other two are
   unmapped gap addresses before `disp0` at `0x206200000`. **[S]**
3. The exact 18A8395 `AGXG9P` driver maps no GPU CoreSight/DBGWRAP window, and
   the exact kernelcache has no GPU CoreSight/DBGWRAP/hardware-EDITR literal
   (its AGX "debug" strings are software trace/debug-buffer interfaces) and no
   META processor path. **[S]**
4. Even granting a hypothetical undocumented GPU debug interface on A10: a
   debug-state store issued by the GPU still uses the same GFX physical master
   port. That port already has an attacker-controlled arbitrary ordinary-DRAM
   store (mode 53 **[M]**), is rejected by AMCC on the protected range (mode 54
   **[M]**), and is rejected by the L2 decode at the CPU0 debug aperture (mode 55
   **[M]**). Debug mode does not change the physical port or create the IODAP
   agent. The missing KTRR/AMCC edge therefore remains unchanged. **[M][S]**

No new device flight is recommended by this lane.

## 1. Actual A10/G9P processor and engine inventory

Exact D101 DT/ADT: `build/kc/iphone7/dt/d101.json` (SHA-256 `c8316317…f8b2`)
and `build/adt-dl-t8010/d101.txt` (SHA-256 `72a18ce6…2568`). Both are relative
to the `arm-io` aperture base `0x200000000`; absolute addresses below include
that base.

| Block | Address / resources | Identity and evidence |
|---|---|---|
| AP CPUs | 2 logical/4 physical `apple,hurricane-zephyr`; per-CPU DT `coresight-reg` `0x202010000`/`0x202110000` (0x40000) **[S]** | AArch64 AP cores; separate from the GPU. Working debug block measured at `0x202210000` and halt block `0x202240000`; existing lane-3/4 work, not this lane **[M]** |
| `sgx` / RGX G9P | `0x201000000`, ADT size `0x100000`; iOS driver maps `0x20000` **[S]** | PowerVR Rogue-derived fixed-function GPU (`RGX_CR_*`) with Apple G9P shader ISA; not an ARM core **[S][B]** |
| Fender block | `0x201d00000`, ADT size `0x20000`, live iOS mapping `0x5000` **[S]** | Power state/window/run control (`+0x1000` power state, `+0x200c` window, `+0x2048` run). It is an MMIO block, not a processor **[S]** |
| `gfx-kf` | `0x201d20000`, size `0x10000` **[S]** | AppleA7IOP V2 coprocessor, role `GFX`, `iop-gfx,t8010`; RTKit mailbox at `0x201d24000` (IRQ 189-192); same A7IOP family as AOP/PMP/SIO/SEP **[S]** |
| GFX firmware | loaded into coherent DRAM window programmed at Fender `+0x200c` and IOP `+0x8`; IOP enable `+0x38`; Fender run `+0x2048` bit 0 **[S]** | 32-bit ARM/Thumb-2 image (`gfx-t8010.bin`) run on `gfx-kf`; ARM32 execution and LPAE firmware MMU established by GPU RE **[B]** and exact image extraction **[S]** |

### 1.1 Driver path: no META, no generic IMG firmware

`build/orchard-linux-sparse/drivers/gpu/drm/imagination/pvr_apple_t8010.c`
(SHA-256 `bd6c8649…f89a`) documents the actual A10:

- firmware runs on `gfx-kf`, an AppleA7IOP V2 coprocessor speaking RTKit
  (`pvr_apple_t8010.c:1-16`);
- Fender window has two copies, Fender 4-byte stride and IOP 8-byte stride
  (`:137-152`); window/run/power registers at `:40-50`;
- firmware image loaded and zero-restored for every boot
  (`pvr_apple_t8010_init()` `:154-209`, `restore_image()` `:315-324`);
- boot starts RTKit and endpoints, then powers RGX through Fender
  (`:211-248`), and stack is stopped/powered down through state 0 on stop
  (`:285-313`);
- chip descriptor `.fw_name = "apple/gfx-t8010.bin"`, engines are compute,
  geometry, fragment (`pvr_apple_chip.h:56-61`).

`pvr_device.c` (SHA-256 `c496bc64…ae0d`) confirms the generic firmware/processor
branch is bypassed: `pvr_device_gpu_init()` calls
`pvr_device_gpu_init_apple()` and returns before `pvr_request_firmware()`,
`pvr_fw_validate_init_device_info()`, and the `PVR_HAS_FEATURE(meta)` ->
`PVR_FW_PROCESSOR_TYPE_META` selection (`pvr_device.c:668-694,724-756`).
`pvr_apple_device_info_init()` sets static device features and never sets a
META/MIPS/RISC-V processor type (`pvr_apple.c:2494-2517`).

**Why the earlier META idea is wrong:** `pvr_apple_s8003.c:1-30` is explicitly
the A9/G5P path where the image is a META LDR on the GPU's META processor; that
source and generic Rogue/META headers are not A10 hardware proof. The A9 file's
existence establishes A9 behavior, not an A10 META requester. **[S][B]**

The `sgx` DT property `meta-sw-interrupt` is not a META CPU either. On exact
18A8395 kernelcache, `AGXAccelerator::configureDevice` (Ghidra `:8784`,
`FUN_fffffff0060c3e4c`, referenced from strings
`AGXAccelerator::configureDevice` at `0xfffffff00575a9eb` and `FenderRegs` at
`0xfffffff00575aa25`) builds the firmware I/O table: `FenderRegs` (size
`0x5000`), `AICTimerRegs` (`0x20e101000`), `AICSWIntRegs` from
`meta-sw-interrupt` (the AIC software interrupt/IRQ 193), `RGXRegs` (size
`0x20000`), and no GPU debug entry. **[S]**

### 1.2 Exact 18A8395 firmware artifacts and provenance

- Exact kernelcache firmware extraction:
  `build/kpp/a10-gfx/extracted/gfx-t8010-18A8395.bin`,
  size `0x57309` (357,129 B), SHA-256
  `de254dcf6bf0974bb7cab6122313d1789014c47ea510fa67525f5e756c583590`.
  It is the `__TEXT,__const` carrier at kernelcache file offset `+0xb20dfc`,
  VA `0xfffffff0058dcdfc`; manifest:
  `build/kpp/a10-gfx/manifest.json` (SHA-256 `346bd042…05fd0`). **[S]**
- Exact 18A8395 `AGXFirmwareKextG9PRTBuddy::getRuntimeBinSize` at
  `0xfffffff0066d62c0` returns `0x87000` (552,960 B). **[S]** (from extraction
  script/documented exact RE; not used offsets from iOS 15's `0x8f000`.)
- Live full-window dump: `build/kpp/a10-gfx/live-analysis/gfx-t8010-18A8395-live.bin`
  (557,056 B = `0x88000`), SHA-256 `a201b5e6…8a2`, from the target session.
  It is a retained live dump, not the pristine carrier. **[S]**
- The development Linux firmware currently present in the D101 tree is
  `build/iphone7-logs/fw-d101/lib/firmware/apple/gfx-t8010.bin`, SHA-256
  `10447945…3c59`, extracted from iPadOS 17.7.11 21H461. It is a *different
  firmware build* from the exact 18A8395 target image; Linux driver source
  describes the same hardware model, not 18A8395-specific firmware offsets. **[S]**
- Detailed disassembly of the 21H461/19H422 GFX firmware verifies ARM32
  A32/Thumb-2 code and an ARMv7 LPAE firmware MMU (`FENDER.md` §3, §9.2);
  exact 18A8395 wrapper is ELF32 ARM. Exact 18A8395 was not disassembled in
  this lane (no new headless process allowed); missing exact-offset data stays
  unknown. **[B/S]**

### 1.3 Independent engines, but no independent GPU CPU debug agent

The GFX subsystem has multiple hardware engines (compute/CDM, geometry/TA,
fragment/3D) and firmware tasks, and Linux exposes them as separate stamps
(`APPLE_ENGINE_COMPUTE/GEOM/FRAG`). This is engine concurrency inside one GFX
subsystem, not a second ARM debug processor. The only ARM execution unit in the
GPU subsystem is the `gfx-kf` A7IOP V2 running the ARM32 GFX firmware. The RGX
shader/fixed-function engines execute the G9P ISA, not AArch64. **[S][B]**

PMGR exposes one GFX device domain (id 124) with aliases GFX-SGX/GFX-KF and
clock gates 148/150; the GPU domain is powered through `ps_gfx`. Two GFX fabric
bridges exist in PMGR (`0x201f00000`, `0x201f80000`, bridges 8/9), but those are
PMGR bridge configuration pages, not CoreSight/EDITR windows. The exact
`gfx-kf` node is `power-managed` and the driver stops/powers off the GPU on
suspend; its firmware image is restored from the pristine copy at each restart
(`pvr_apple_t8010_stop()`/`restore_image()` `:285-324`, `pvr_apple_suspend()`
in `pvr_apple.c`). It is not an always-on retained controller. **[S][M]**

## 2. Actual A10 debug surfaces and the Quark register comparison

### 2.1 What T8010 does expose

- **AP CPU debug/CoreSight** is on the CPU nodes only: exact DT has
  `coresight-reg` for `cpu0` (base `0x202010000`, 0x40000) and `cpu1`
  (`0x202110000`, 0x40000), plus `cpu-debug-interface` and cluster debug.
  Existing measurements place the working block at `0x202210000`/
  `0x202240000`, and all existing AP EDITR/L/CWRR/SmartIO results are already
  in the ledger (`A10-WARM-JUMP-LEDGER.md`). This is separate from the GPU. **[S][M]**
- **GPU debug:** no `coresight-reg`, debug base, DBGWRAP, EDITR, or CoreSight
  property on `sgx` or `gfx-kf` in exact D101 DT/ADT. Exact 18A8395
  kernelcache string searches found only CPU CoreSight strings
  (`"unable to ml_io_map coresight regions"`, `"coresight-reg"`), no GPU
  CoreSight/DBGWRAP/EDSCR literal, and no hardware-EDITR literal (only the
  incidental substring in `fNumMcastCreditReturn`). The exact `AGXG9P` class
  names `AppleA7IOPV2GFX`, `AGXArmFirmware`, and `AGXArmFirmwareKingfisherV2`
  exist. AGX "debug" strings found are software trace/debug-buffer names
  (`AGXDebugBufferShmem`, `agxs_debug.cpp`, `AGXTraceCodeVersion`), not
  CoreSight/DBGWRAP/EDITR hardware. `AppleA7IOP` strings mention only a
  `dart-map-firmware-debug-only` firmware mapping option, not CoreSight/CPU
  debug. **[S]**
- **GPU software debug** in the Linux driver is in-firmware trace flags
  (`pvr_apple_fw_debug` module parameter, SKU event/cancel ring, hang report in
  `pvr_apple_t8010.c:71-81,449-461`). This is firmware instrumentation, not
  hardware debug/instruction transfer and not a protection bypass. **[S]**

### 2.2 Quark addresses do not identify A10 GPU debug

Quark's own source (alfiecg24/Quark `src/coresight.c`, `src/dbgwrap.c`,
`src/debug.h`) maps:

| Quark A12/A13 window | T8010 exact mapping |
|---|---|
| `0x206000000` (`gfxBase`) | PMGR `reg[]` bridge 6 page (`0x206000000..0x206000fff`, RTMUX bridge) — PMGR, not GPU **[S]** |
| `0x206010000` CoreSight | Not assigned by any D101 DT node; between PMGR bridge 6 and `disp0` `0x206200000` **[S]** |
| `0x206040000` DBGWRAP | Not assigned by any D101 DT node **[S]** |

The A10 GPU addresses are `0x201000000`, `0x201d00000`, and `0x201d20000`.
Quark's `SCTLR_EL1`/AArch64 instruction encodings (`MSR/MRS DBGDTR_EL0` etc.)
target an AArch64 GFX core on A12/A13; A10's `gfx-kf` firmware is 32-bit ARM
with LPAE. Quark's register layout and instruction transfer sequence are not a
drop-in A10 recipe. **[S/P]**

### 2.3 What Quark actually does (primary public source)

From the 2026-12-16 article and its source repository:

- A12/A13 only (author reports A14 enters debug state but will not execute
  instructions; A15+ no longer exposes CoreSight and panics; iOS 16.6 put the
  AGX DBGWRAP MMIO range behind `pmap-io-ranges`). **[P]**
- Map AGX debug MMIO, halt the AGX core via DBGWRAP, unlock CoreSight
  (`EDLAR`/`EDLSR`, `0xfb0`/`0xfb4`), clear `OSLAR` (`0x300`), then use
  `EDITR`/`EDSCR` and the `DBGDTR_EL0` split registers (`EDDTRRX`/`EDDTRTX`,
  `0x80`/`0x8c`) to execute `MRS`/`MSR` and read/clear `SCTLR_EL1` bit 0
  (MMU off). With `EDSCR.MA=1`, writes to `EDDTRRX` make the halted core
  perform 32-bit stores to `[x0]` with MMU off; then restore/unhalt via
  `DBGWRAP_DBGRESTART`. **[P]**
- Why it wins on A12/A13: the GPU has no DART, and its uPPL protection is
  software. While uPPL is not running, a GPU-originated store can reach
  protected page tables in ordinary DRAM. This is a PPL bypass, not a hardware
  protected-range bypass. **[P]**

### 2.4 Why the same methodology cannot add authority on A10

1. **No A12/A13 uPPL premise.** A10 has no PPL/SPTM; its protected executable
   range is enforced by AMCC/KTRR hardware in the memory-controller path. The
   controlled A10 Fender store to the locked range was rejected by AMCC with
   exact target address match (`MCCAFERRLOG[0]=0x04a14100`, mode 54 **[M]**).
   A GPU debug store is still a GPU store and hits the same AMCC check.
2. **The A10 GPU already has stronger code/data control than Quark's
   instruction injection.** Mode 51 proved a data-only store in the ARM32 GFX
   firmware; mode 53 proved a controlled 36-bit physical address write to
   chosen ordinary DRAM by poisoning the firmware's PTE and literal (no debug
   state or MMU disable needed). This gives arbitrary DRAM writes and firmware
   execution already. A hypothetical debug halt/EDITR/MA path could only
   control the same `gfx-kf` core and the same GFX requester port. **[M]**
3. **The physical requester is the gate.** Mode 55's corrected 4-byte Device
   write to CPU0 EDITR emitted the exact PIO transaction to `0x202210084` and
   was rejected by L2C as `addr map hole/size mis-match`; the requester/port
   gate is descriptor-independent and has no software DAPF/remap on T8010
   (lane 6; `a10-ktrr-locked-20261126.md` / ledger). A debug-mode core does not
   become the IODAP (agent `0x88`) and does not change physical master port.
   SmartIO (a different A7IOP port with proven CPU-private read admission) was
   also rejected for both CPU0 EDITR writes and IORVBAR writes (mode 66 and
   related flights **[M]**); requester substitution therefore does not create
   a debug or IORVBAR write admission.
4. **KTRR still blocks the fetch even with an arbitrary ordinary-DRAM write.**
   Mode 63 measured CPU executable range wholly inside the AMCC read-only range
   (no writable executable boundary page); the reset vector is AMCC-covered;
   private-DRAM EL1 fetch after relock faults with `ESR=0x8600000f` even with
   executable leaf and cleared parent PXN; the reset vector locks before the
   writable continuation. Mode 54 closes the protected destination for the
   GFX port. None of these is changed by GPU debug, MMU-off, or a new
   instruction injection into `gfx-kf`.
5. **Power/lifecycle.** `gfx-kf` is powered in the GFX domain, stopped and
   image-restored on suspend/boot, and is not an always-on controller. It
   cannot run an AP CPU0 pre-lock redirect, and no GPU path reaches
   `m1n1`/Linux execution. **[S][M]**

## 3. Why linux MMU-on continuation is not reached (or helped)

A complete chain would have to produce an AP CPU0 pre-KTRR redirect or change
AMCC/CTRR protection, and then support m1n1 entering Linux with the MMU
enabled. The GPU/xdebug route supplies neither:

- It cannot modify AMCC range/lock registers (existing evidence has them
  read-only/ignoring writes after iBoot; no writable AMCC register reported
  here), and it cannot write AMCC-protected DRAM (mode 54 **[M]**).
- It cannot redirect CPU0: no GPU debug interface into CPU0's architecture
  debug or reset-address state is evidenced; GPU debug/MA only acts on the
  `gfx-kf` core. Fender's own CPU0 EDITR PIO was rejected at L2 (mode 55).
- Even a hypothetical protected write would still need a pre-lock control
  transfer or writable executable range; mode 63 and the reset-vector analysis
  close the writable boundary page and reset-vector-inside-AMCC loopholes.
- MMU-off m1n1 entry with KTRR still locked is not a Linux MMU-on solution
  (review §"MMU-off entry is not yet a Linux boot capability"); no GPU debug
  mechanism erases the lock or makes Linux's MMU-on mappings executable
  outside the locked range.

Thus there is no complete candidate chain to present; adding a GPU debug variant
would be another arbitrary store/instruction-transfer attempt against the same
measured port gates.

## 4. Bounded negative, contradictions, and unknowns

- **Bounded negative, not silicon absence proof.** Exact DT/ADT, the exact
  14.1 `AGXG9P`/`AppleA7IOP` code, and existing GPU RE provide no evidence of
  an A10 GPU CoreSight/DBGWRAP/EDITR aperture. T8010 could still contain an
  undocumented A7IOP V2/GPU debug facility not described by Apple's software;
  that remains **[U]**. It is not a candidate because there is no address/access
  sequence, no target evidence, and no authority path past AMCC/port gates.
- **Generic Rogue headers are not target evidence.** `pvr_rogue_cr_defs.h`
  contains generic Rogue debug/status names (`ROGUE_CR_MIPS_DEBUG_CONFIG`,
  `ROGUE_CR_OCP_DEBUG_CONFIG`, `ROGUE_CR_FWCORE_DMI_HALTSUM0`, etc.). They are
  GPU pipeline/firmware debug controls in a generic driver header, not CoreSight
  CPU debug windows on A10, and not proof of a live/usable security mechanism.
  Likewise the string `"this code should only be run on META GPUs"` in the
  common AGX kext family is not evidence of an A10 META CPU: the actual A10
  path is `pvr_device_gpu_init_apple()` + `pvr_apple_device_info_init()` and
  the RTKit A7IOP2 GFX firmware.
- **Exact-build provenance limitation.** The exact 18A8395 firmware image is
  identified by SHA-256/runtime size, and the exact 14.1 kernelcache was
  queried on the shared Ghidra. The full ARMv7/LPAE firmware disassembly in
  existing notes is from newer 19H422/21H461 builds, and the development Linux
  firmware blob is 21H461 (`10447945…3c59`). No 18A8395-specific instruction
  offsets are claimed here. **[B/S][U]**
- **Fender terminology.** Linux's Fender MMIO block (`0x201d00000`) is not a
  processor. KPP's "Fender store/requester" refers to the context-save store
  executed by the ARM32 `gfx-kf` firmware whose window is programmed through
  Fender/IOP registers. Keep these separate in any later report.
- **Measured attribution nuance.** L2C's error decoder prints requester index
  1 as `snoop` for external masters (it cannot name GFX); mode 55's attribution
  to Fender comes from controlled-flight provenance. Mode 54's AMCC attribution
  is stronger: the AMCC log address (`0x04a14100`) matches the intended target
  PA (`0x804a14100`). No claim is made that every possible GPU sub-engine has
  been individually measured against AMCC; the inherited GFX external-port
  model is used, and a hypothetical distinct RGX engine port would still be
  only "another GPU store" unless new evidence shows a different AMCC/agent
  mechanism.
- **Public Quark report scope.** The A12/A13-only behavior, A14/A15 differences,
  and iOS 16.6 `pmap-io-ranges` mitigation are the article author's reported
  observations. They are not A10 measurements and do not transfer by name.
- **No exhaustive-impossibility claim.** This report does not claim every
  silicon feature is known; it closes only the concrete Quark/A12-A13 GPU debug
  route and its A10 GPU requester variants.

## 5. Test specifications

**None authorized for this lane (0 candidates).** No device probe or flight is
recommended. If future primary evidence (exact iBoot/firmware/ADT/kext or
documented hardware register map) identifies a concrete A10 GPU debug aperture,
the first test specification must still pre-gate on:

1. exact target-build evidence for the aperture base, unlock sequence and read
   path (not an A12/A13 address or generic header);
2. a reason its writes are issued by a different physical master port (or
   IODAP agent) than the GFX port already measured in modes 54/55;
3. a complete chain to an AP CPU0 pre-KTRR redirect and Linux MMU-on execution,
   not merely another ordinary-DRAM store or GFX-core instruction transfer.

Without all three, another device test would repeat already-closed negative
mechanisms.

## Result for orchestrator

Lane 09 returns **0 candidates**. Exact T8010 D101 evidence shows GPU is RGX
G9P + Fender MMIO + `gfx-kf` AppleA7IOP V2 running 32-bit ARM RTKit firmware
(not A12/A13 AGX AArch64; no META path). Quark's A12/A13 CoreSight/DBGWRAP
addresses are PMGR bridge-6/unmapped addresses on T8010, and exact 14.1
DT/kernelcache/kext show no GPU debug window. Independently, GFX already has
arbitrary ordinary-DRAM store control (mode 53) and is rejected at AMCC
(mode 54) and CPU0 debug PIO (mode 55); an A10 GPU debug mechanism would not
change the physical requester port or solve KTRR/Linux MMU-on. Bounded negative
only: undocumented silicon debug hardware remains unknown, not evidence.
