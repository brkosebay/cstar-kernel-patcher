# A10 PMP retained-resume route (D101 / iOS 14.1 18A8395)

Date: 2026-12-10  
Scope: offline RE and a bounded device-ready proof; no device action was taken.

## Result

The T8010 PMP is not merely left running around sleep. Its 18A8395 firmware has
an Apple-designed retained reset path that saves the complete ARM/MMU/FPU
context, records a retained resume pointer, enters low power, and indirect-
branches through that pointer from the **prefetch-abort vector** after retained
reset and before normal RTKit resume. This is a concrete sleep-boundary
execution primitive.

The first proof package therefore does only this:

1. leave the complete exception-vector window and its pointer-cell-address
   literal pristine;
2. replace only the resume-value seed that Apple's own pre-sleep context-save
   helper copies into Apple's existing resume pointer cell;
3. increment one sentinel in an otherwise zero executable linker-padding cave;
4. restore Apple's resume pointer cell to `0x01000968`, clean both modified
   cache lines to PoC, and tail-chain that exact original resume entry.

It does not touch AP MMIO, reset a CPU, change IORVBAR, disable KTRR, or persist
anything to boot firmware/NVRAM/syscfg.

CPU-private bus access remains unproven. That is a separate, read-only ladder
after the retained hook is demonstrated.

## Exact target and inventory

Target:

- iPhone 7 `iPhone9,3`, board `D101AP`
- SoC T8010 / A10
- iOS 14.1 build `18A8395`
- kernelcache SHA-256
  `ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419`

The D101 ADT at `build/adt-dl-t8010/d101.txt` gives:

| Engine | ADT facts | AP physical windows |
|---|---|---|
| PMP | `iop-pmp,s8000`, IOP v1, `user-power-managed=1`, firmware `t8010pmp`, SRAM index 1 | AKF `0x20e300000/0x20000`, SRAM `0x20e500000/0x20000`, control `0x20e400000/0x10000` |
| SIO | `iop,t8010`, power gate 90, clock gates 90/4 | control/mailbox `0x20ae00000/0x10000` |

PMP and PMP SRAM are separate PMGR devices (54 and 55). The separate SRAM gate,
the retained magic path, and the explicit context restore are consistent with
SRAM retention across a PMP core power collapse. Whether iOS's selected deepest
idle state actually takes that path on this phone is what the sentinel proves.

## Firmware extraction (repeatable, no IPSW rescan)

The kernelcache is already local. Extract PMP directly from its embedded
`com.apple.driver.AppleT8010PMPFirmware` kext:

```sh
scripts/kpp/a10-pmp-extract.sh
```

The script pins the kernelcache hash, invokes
`third_party/hoolock-remote-boot/vendor/hKernelFWExtractor/hKernelFWExtractor`,
and verifies the output. Expected artifact:

- `pmp-t8010.bin`
- size `0x1d000` (118,784)
- SHA-256
  `ea865a0500244b1ba5c3cde1dfc520cc1f494319e5b1a3e95aab37873341b68f`
- immutable/executable prefix `[0, 0x13000)` SHA-256
  `172e4a31f611516b5b45f7329a24d79a4e88d9147277013e327abe45e9b9fbcd`

SmartIO is also already recoverable without touching the IPSW:

```sh
PYTHONPATH=build/orchard-0.4/publish-final/orchard/src \
python3 build/orchard-0.4/publish-final/orchard/src/orchard/apple/smartio.py \
  build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3 \
  /tmp/t8010-smartio.bin
```

Expected SmartIO artifact:

- bundle `com.apple.driver.AppleT8010SmartIO`, section `__DATA,__firmware`
- kernel file offset 36,380,672
- size `0x88060` (557,152)
- SHA-256
  `12c9de73040d8f39ecc0156361536b80f57595549cd9c6b5e70085b85a6d4fdb`

The output path must not already exist; the extractor deliberately refuses to
silently replace an artifact.

## Firmware load, mutability, and authentication boundary

`build/orchard-linux-pr-gpio/drivers/soc/apple/pmp_t8015_v1.c` matches this
older AKF/PMP-v1 layout. It:

- requests an ordinary firmware blob;
- `memcpy_toio()` copies it directly into PMP SRAM;
- programs AKF AP/IOP base and size registers;
- maps that SRAM at the IOP reset vector (`0`);
- writes `1` to the PMP control register and wakes RTKit.

There is no image-signature exchange in that hardware boot sequence. On iOS,
the embedded firmware inherits the kernelcache's trust at normal boot, but the
PMP hardware consumes already-loaded SRAM bytes and does not re-authenticate
them on the retained reset path observed here. The proof modifies only that
volatile SRAM after Trigon has obtained physical access.

The firmware establishes its runtime VA at `0x01000000`. Its reset MMU setup
uses MAIR0 `0x4ff404ff`; AttrIdx 0 is normal write-back memory. Executable text
is mapped with the observed `0x...483` descriptor, while writable data pages
use `0x...403` plus upper execute-never bits. Consequently an arbitrary data
tail is not assumed executable. The proof cave is inside the verified
executable prefix.

## Retained sleep mechanism: exact evidence

The following addresses are IOP virtual addresses in the exact PMP image.
Their AP physical address is `0x20e500000 + (VA - 0x01000000)`.

### Context save

`pmp_platform_can_sleep_arm` at `0x01000848`:

- saves FPEXC/FPSCR and D0-D31;
- saves CPSR/SPSRs and every banked stack;
- saves R4-R12/LR and TPIDR;
- saves SCTLR, ACTLR, CPACR, TTBR0/1, TTBCR, MAIR0/1 and VBAR;
- increments sleep count at VA `0x01017380` (PA `0x20e517380`);
- writes resume pointer `0x01000968` to VA `0x01017390`
  (PA `0x20e517390`);
- writes retained magic `0xcafe4b0b` to VA `0x0101738c`
  (PA `0x20e51738c`).

### Reset marker and prefetch-abort dispatch

`pmp_reset_arm` at `0x01000060` reads the retained magic cell and distinguishes:

- `0xcafe4b0b`: retained resume, preserving saved state;
- `0xbaadf1ac`: invalid/in-progress state;
- cold initialization otherwise.

The exact reset sequence compares the loaded word first with `0xbaadf1ac`, then
with `0xcafe4b0b`. It executes `mov r0,#1` only on the second equality path;
all cold/non-retained paths either initialize the word and set `r0=0`, or stop
on the invalid marker. At `0x01000158`, `vmov s4,r0` therefore means:

- immediately after reset, `s4 == 1` iff reset observed retained magic
  `0xcafe4b0b`;
- immediately after cold/non-retained reset, `s4 == 0`.

The vector base installed at `0x01000288` is `0x010004e0`. Its exact eight-word
table is seven self-loops plus one branch: the entry at VBAR+`0x0c`
(`0x010004ec`) branches to `0x01000500`. VBAR+`0x0c` is the ARM prefetch-abort
slot. The FIQ slot is VBAR+`0x1c` (`0x010004fc`) and is a permanent self-loop.
Thus `0x01000500` is `pmp_prefetch_abort_resume_vector_arm`, not a FIQ handler,
and an ordinary awake FIQ cannot reach it.

At `0x0100050c` the prefetch-abort handler executes `vmov r0,s4`, compares it
with 1, and branches to the common cold path at `0x010002a8` if unequal. On the
retained path it loads a pointer-cell address from literal VA `0x01000534`,
loads the target from that cell, and executes `bxne r0` at `0x0100052c`.
Pristine literal value: `0x01017390`.

### Awake-guard audit and rejected vector hook

The `s4` test is a valid retained-reset discriminator only until Apple's resume
restores the saved FP state. `pmp_resume_arm` poisons the magic at
`0x01000970`, but later `vpop {d0-d31}` at `0x01000a34..0x01000a38` restores
the pre-sleep contents of `s4`. Static analysis cannot prove that ordinary
awake code will never leave the exact bit pattern `1` in `s4` when a prefetch
abort occurs. The stock firmware appears to rely on ordinary prefetch aborts
not occurring, but that is not a guard we should extend.

For that reason an earlier design that permanently redirected the vector's
pointer-cell-address literal while the PMP was awake was rejected. The shipped
proof never modifies the vector or VA `0x01000534`. It changes only the seed at
VA `0x01000a68`; Apple's own context-save helper copies that value into its
resume pointer cell immediately before the retained transition. The payload
restores that cell to Apple's original resume target before continuing.

Remaining caveat: there is no proved transactional boundary between the final
context-save stores and the power collapse. If a sleep attempt is aborted after
the helper has copied the probe target but before retained reset executes it,
Apple's pointer cell can temporarily contain the probe address while awake.
CHECK detects this state and ROLLBACK repairs it before clearing the payload,
but static RE cannot prove that this abort window is impossible. Accordingly
ARM remains an explicit, supervised experimental mode; it is not safe to
auto-arm at app launch. The read-only INVENTORY mode is unaffected.

### Original resume

`pmp_resume_arm` at `0x01000968`:

- immediately poisons the retained magic with `0xbaadf1ac`;
- loads the saved context pointer;
- increments wake count at VA `0x0101737c` (PA `0x20e51737c`);
- restores VBAR/MMU/cache/control state, all banked state and FP state;
- returns to the saved execution point.

This is why the proof tail-chains `0x01000968` exactly rather than trying to
reimplement any restore operation.

## Bounded proof layout

The linker-padding range at VA `0x01012800` is within the executable prefix.
Ghidra reports 0x80 zero bytes there and no xrefs to `0x01012800`; the offline
verifier requires 0x40 pristine zero bytes before arming.

| Item | IOP VA | AP PA |
|---|---:|---:|
| payload start | `0x01012800` | `0x20e512800` |
| sentinel | `0x01012838` | `0x20e512838` |
| pre-sleep resume-value seed | `0x01000a68` | `0x20e500a68` |
| pristine vector pointer-cell-address literal | `0x01000534` | `0x20e500534` |
| Apple original pointer cell | `0x01017390` | `0x20e517390` |
| Apple original resume | `0x01000968` | `0x20e500968` |

The only commit write changes the pre-sleep resume-value seed from `0x01000968`
to `0x01012800`. It is installed only after the 60-byte payload reads back
exactly. On execution the stub first publishes the sentinel, then restores and
publishes Apple's pointer cell before tail-chaining. Rollback restores and
verifies the seed first, repairs the pointer cell only if it still contains the
probe target, waits 20 ms so a previously entered stub can finish, re-verifies
disarm, then clears the cave. The verifier proves that these code/seed changes
roll back to the original firmware byte-for-byte.

Build and verify offline:

```sh
scripts/kpp/a10-pmp-build.sh \
  build/kpp/a10-pmp-retained/fw/apple/pmp-t8010.bin
```

Expected payload:

- size 60 bytes
- SHA-256
  `0df9bb7b62822ab8e00bb97464151278c82fcf641964def3a50efb80eaffcf8d`
- linker VA `0x01012800`

`scripts/kpp/a10-pmp-verify.py` checks the assembler bytes, full image hash,
immutable-prefix hash, vector window, context-save instructions/literals,
resume prologue, cave, and exact rollback.

## Cache-coherency boundary (important)

This is deliberately not claimed as already solved by static analysis.

- Trigon's AP mapping writes are followed by `sys_dcache_flush`, DSB and ISB.
- The PMP pre-sleep helper cleans its private data cache by set/way, but static
  RE does **not** prove that an AP-modified, already-cached seed literal or cave
  line is invalidated/refetched.
- The proof intentionally patches the pre-sleep seed at `0x01000a68`. If the
  PMP private cache hides that AP write, Apple's helper copies the original
  `0x01000968` and the experiment safely becomes a no-op.
- The vector and its pointer-cell-address literal remain pristine. The cave is
  reachable only if the helper observed the changed seed and installed it in
  Apple's existing cell.
- If the helper observes the new seed but instruction fetch later sees stale
  cave bytes, the result may fault/hang; AP-side cache maintenance plus a
  retained-reset cache collapse make this less likely, but do not prove it.
- The stub performs DCCMVAC on the sentinel and Apple's pointer cell, followed
  by DSB, before chaining. A successful execution should therefore publish
  both writes to the AP-visible SRAM.

Thus the first live run is also the cache-retention experiment. The sentinel,
not an assumption, is the discriminator.

## Trigon integration and paid-development-signed execution

The device-side implementation is intentionally isolated in:

- `scripts/kpp/a10-pmp-trigon-probe.c`
- `scripts/kpp/a10-pmp-trigon-probe.h`

It compiles for arm64/iOS 14 and reuses Trigon's existing `map_data`,
`gMappingBase`, and physical primitives. It needs no jailbreak daemon or SSH.
The paid developer signature only gets the app onto the device; Trigon's own
18A8395 bug establishes the physical mapping.

Root integration should invoke it inside `trigon()` after the A10 handoff has
set `gPhysBase`, `gPhysSize`, and `gMappingBase`, while `gPrimitives` is still
installed. Modes are:

- `INVENTORY`: read-only build/model/code/cave/state validation;
- `ARM`: exact-image-gated payload and one-literal install;
- `CHECK`: read-only sentinel/state report after wake/relaunch;
- `ROLLBACK`: disarm-first exact rollback.

`A10_PMP_PROBE_FATAL_REBOOT_REQUIRED` (`100`) is not a retryable result. The
integrating UI must disable further PMP ARM/ROLLBACK actions, preserve and show
the log, and require a reboot through the known-good iOS boot path. Use
`a10_pmp_probe_result_requires_reboot()` rather than folding all nonzero
results into one generic error. In particular, an ambiguous ARM commit first
attempts to restore the original seed/cell, waits for quiescence, and clears the
payload only after disarm verifies. Unknown rollback state or an unverifiable
disarm returns the fatal result and deliberately leaves the payload intact.
The integrated exploit layer latches that state for the lifetime of the app,
and the host runner writes `REBOOT-REQUIRED.txt` before returning. Subsequent
launches are refused until the operator confirms a known-good reboot with the
runner's `clear-reboot-latch` action.

The exact first live action is **Inventory only**:

```c
a10_pmp_probe_run(A10_PMP_PROBE_INVENTORY,
                  "/var/mobile/Media/a10-pmp-inventory.log");
```

Do not make ARM the first action and do not auto-arm at app launch. Inventory
must report build `18A8395`, model `D101AP`, exact vector, context-save, and
resume windows, and either pristine cave state or a fully recognized prior
armed state.

## Safe live ladder

1. **Inventory/read-only.** Run the exact call above. Save the report. Record
   Apple sleep/wake counters, pre-sleep seed, and pointer cell. No writes.
2. **Arm while fully awake.** Install the 60-byte stub and change only the
   pre-sleep seed. Read back every word. Do not sleep if any byte differs. A
   fatal result means stop all PMP actions and reboot; do not press ARM again.
3. **Shallow screen-off.** Wake normally, re-run Trigon, select CHECK. Sentinel
   `0` is allowed; iOS must remain stable.
4. **One deep-sleep interval.** CHECK again. Sentinel `1` with a normal iOS
   resume proves the retained hook and exact chain. A large/unexpected count or
   panic stops the lane.
5. **Rollback immediately.** Restore the seed, repair a still-pending probe
   pointer if present, quiesce, clear cave, and verify the pristine prefix hash.
   Reboot if rollback cannot verify.
6. **Repeatability.** Only after one clean arm/sleep/check/rollback cycle, run
   three cycles. Do not add MMIO yet.

No step writes syscfg, NVRAM, NAND boot firmware, or APFS.

## Foreign MMIO: next read-only phase, not in this payload

Update: the restored-context sentinel and an offline-only, direct-LPAE AOP
identity payload are now built and verified in
`a10-pmp-postwake-mmio-20261210.md`. The 60-byte payload documented here is
unchanged and remains the first live gate.

The PMP uses ARMv7 LPAE and its static objects contain 64-bit AP physical
addresses such as `0x20e200000`, `0x20e300000`, `0x20e404000`, and
`0x20e100000`. Its MMU mapper accepts high/low physical address parts. There is
no `dart-pmp` node on D101. Architecturally the PMP can describe a mapping to a
36-bit PA; the remaining question is the SoC fabric/firewall.

The stock image contains no mapping for CPU implementation PA `0x202050000`.
Do not infer access from address width alone.

After the sentinel proof, a separate stub should:

1. locate and clone the complete attributes of a live PMP device mapping;
   never use guessed normal-memory descriptor `0x403`;
2. map one new page at an otherwise invalid VA;
3. first perform only a 32-bit read of AOP wrapper identity PA
   `0x210800008`;
4. require the observed D101 value `0x10e00000` and check that
   `0x200000000 + value == 0x210e00000`, matching the live AOP inventory;
5. only then try a 32-bit CPU debug-status read (CPU0 debug page
   `0x202210000`, EDSCR offset `0x88`);
6. write results only to the retained PMP result words and chain Apple resume.

IORVBAR comes later. On ARM32 an apparent 64-bit C load may lower to LDRD or
two word reads; no result should be described as a single 64-bit bus
transaction without instruction-level proof.

Only a successful harmless wrapper read raises the probability that PMP can
participate in the existing debug-core restart chain.

## SmartIO/SIO conclusion

SIO has excellent awake-time mapping surfaces but no comparable retained wake
continuation in the exact firmware.

### Boot and shared-memory surface

`build/orchard-linux-pr-gpio/drivers/soc/apple/apple-sio-core.c` shows the T8010
v2 layout:

- firmware is copied into coherent AP DRAM;
- AKF remaps it at IOP VA 0;
- CPU RUN is bit 4 at control offset `0x44`;
- mailbox base is `0x4000`;
- the AP publishes several coherent buffers and descriptor regions by sending
  physical page numbers to firmware.

Exact SIO firmware functions `0x000025c6`, `0x0000265a`, and `0x000018a6`
accept low/high physical address parts and construct page mappings. That is a
real host-controlled arbitrary-PA mapping surface while SIO is alive, subject
to the SIO bus firewall.

### Exact iOS 14.1 sleep lifecycle

In the 18A8395 kernelcache:

- `FUN_fffffff00675c910` handles `gIOPlatformSleepActionKey`;
- it calls `FUN_fffffff00675ed28`, identified by the embedded source assertion
  as `AppleSmartIOControl::suspend()`;
- that method constructs a control-endpoint message whose opcode byte is `4`,
  sends it synchronously, then the platform handler sleeps 10 ms;
- the active action separately calls the control object's start/resume vfunc.

In exact 18A8395 SIO firmware, `FUN_00007b9a` dispatches opcode `4` by:

- setting a stop flag;
- cleaning the configured range by 64-byte cache lines;
- executing `FUN_00003d50` forever, which disables cache, WFI, then re-enables
  it on every interrupt and loops.

There is no SIO retained resume pointer, context-save magic, sleep/wake counter,
or return from that host-request path. ADT also gives SIO power gate 90. The
measured warm-handoff observation in
`docs/kpp/M1N1-ORCHARD-WARM-ENTRY.md`—Linux sometimes finds SmartIO still
running—describes a warm handoff where iOS did not complete this deep-sleep
suspend sequence; it is not evidence that SIO runs before AP resume.

Therefore:

- SIO is a reasonable **awake** DRAM/MMIO probe engine;
- a patched WFI loop might observe an interrupt only if SIO remains powered;
- if iOS power-gates and later cold-starts SIO, AP code is already executing,
  so it is too late to originate the warm jump;
- SIO is not closed forever, but it is lower priority than PMP by a wide margin.

## Probability assessment

These are engineering probabilities, not exploit claims:

| Claim | Probability | Why |
|---|---:|---|
| Deep sleep reaches PMP retained prefetch-abort path at least sometimes | 85-95% | explicit Apple context/magic/vector machinery plus retained counters and ADT power management |
| Bounded sentinel stub executes and safely chains normal iOS resume | 65-80% | exact context-save seed, vector, and executable cave are known; private-cache observation and the sleep-abort window remain unproven |
| PMP can read the AOP wrapper identity through a cloned device descriptor | 40-60% | LPAE/high PA works; fabric permission is unknown |
| PMP can read CPU debug/implementation MMIO | 20-40% | CPU-private firewall may differ from ordinary peripheral fabric |
| PMP plus the already-observed CPU debug restart can reach a tiny AP DRAM stub | 25-45% now | contingent on the prior row and reset-vector timing |
| Same chain can enter m1n1 reliably after engineering | 20-40% now | payload retention, AP coherency and peripheral teardown still remain |
| SIO originates a pre-AP deep-sleep hook | 5-15% | iOS explicitly sends terminal suspend opcode 4; likely host-controlled restart |
| SIO provides a useful awake arbitrary-PA read experiment | 30-50% | firmware mapper is real; target bus permissions remain unknown |

The fastest probability-changing experiment is the PMP sentinel. The fastest
bus-permission discriminator after that is the AOP wrapper identity read—not
IORVBAR and not a write.

