# T8010 GFX foreign-requester lane — D101 iOS 14.1

Date: 2026-12-10. Target: iPhone 7 (`iPhone9,3`, `D101AP`), T8010/A10,
iOS 14.1 `18A8395`.

## Result

The exact iOS 14.1 GFX firmware is available locally and now has a pinned,
repeatable extractor plus three Thumb-2 probe callbacks. The first live stage
is a genuinely read-only Trigon inventory that can run from the paid
development-signed app without a pre-existing jailbreak. It reads no RGX
register and performs no physical write.

The DRAM-heartbeat and foreign-MMIO payloads are built and statically checked,
but deployment is deliberately hard-gated. The exact 18A8395 periodic hook,
unused runtime/BSS range, and live init-descriptor location have not yet been
proved. The harness returns `ENOTSUP` before any write. Borrowing those offsets
from iOS 15 would make a whole-SoC lock plausible.

## Exact local artifacts

The resident source is:

```text
build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3
size    0x2654000 (40,189,952)
sha256  ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419
```

The restore IPSW at
`~/Documents/iphone7-shsh/ipsw/iPhone_4.7_P3_14.1_18A8395_Restore.ipsw`
is currently a macOS `dataless` placeholder (logical size 4,810,706,787,
physical size zero). The extractor detects and refuses that state; it cannot
silently treat a short/empty read as a valid IPSW. No whole-file digest is
claimed while the file is dataless. After it is downloaded, the extractor
records its SHA-256, verifies the exact `18A8395`/`d101ap`/T8010 BuildManifest,
and then requires the extracted decompressed kernelcache to match the pinned
size and SHA-256 above. The kernelcache is the authoritative content gate.

The exact old-prelinked layout is:

| Component | Load VA / carrier location | Evidence |
|---|---:|---|
| `com.apple.AGXG9P` | load `0xfffffff005758240` | exact prelink dictionary |
| `com.apple.AGXFirmwareKextRTBuddy` | load `0xfffffff0058dbe00` | exact prelink dictionary |
| `com.apple.AGXFirmwareKextG9PRTBuddy` | load `0xfffffff0058dc580` | exact prelink dictionary |
| GFX firmware | carrier `__TEXT,__const` VA `0xfffffff0058dcdfc`, kernelcache file `+0xb20dfc` | Mach-O section ownership, not a string scan |

Extracted firmware:

```text
gfx-t8010-18A8395.bin
size    0x57309 (357,129)
sha256  de254dcf6bf0974bb7cab6122313d1789014c47ea510fa67525f5e756c583590
RTKit   RTKit_iOS-1558.11.1.release @ +0x2ad31
init error string                     @ +0x2b5c8
power-up string                       @ +0x2b821
agfPowerHandlePowerUp                 @ +0x2af78
```

`scripts/kpp/a10-gfx-extract.py` also repacks the exact G9P, RTBuddy,
G9PRTBuddy and IOGPUFamily kexts for analysis and emits an ELF32/ARM wrapper.
The wrapper maps the raw firmware at address zero and gives it the exact iOS
14.1 runtime size.

## Exact driver evidence (Ghidra)

The exact kernelcache is served by the shared Ghidra analysis on `:8787`; its
Ghidra SHA-256 is the kernelcache hash above. No Hopper/REA result was used.

The 18A8395 G9PRTBuddy `getRuntimeBinSize` implementation starts at
`0xfffffff0066d62c0`. The diagnostic string
`virtual size_t AGXFirmwareKextG9PRTBuddy::getRuntimeBinSize()` at
`0xfffffff0058dcc73` is referenced at `0xfffffff0066d633c`, inside that body.
The entry sequence reads `this+0x88`, requires AGXGPURev 3, then constructs
`0x87000` (`mov w0,#0x7000`; `movk w0,#8,lsl #16`). This is an important
version split: the iOS 15 carrier returns `0x8f000`; that value is wrong for
this target.

The exact iOS power callback begins at `0xfffffff0066d4b3c` and is saved in
the Ghidra project as
`AGXFirmwareKextRTBuddy_powerStateChangeGated`. Its identifying source string
is at `0xfffffff0058dc4f4`, with the in-function reference at
`0xfffffff0066d4d20`. The decompile calls the provider's power methods and
takes distinct on/off transitions. Separately, the RTBuddy configuration body
at `0xfffffff005ef7d7c` consumes the `power-managed`, `user-power-managed`,
`no-shutdown`, and `sleep-on-hibernate` policy properties. This proves that
stock iOS has an explicit path to gate GFX; it does not by itself prove what
remains powered in every warm-reset variant.

### Exact D101 controls versus the newer Trigon cache injector

The exact `DeviceTree.d101ap.im4p` has SHA-256
`a19a39c10c809649f6cf0b8431d21d2da9531ea7840adf6efd8a483d8423c156`.
Under the `0x200000000` `arm-io` aperture it describes:

| Node | Exact registers | Gates |
|---|---|---|
| `sgx`, `gpu,t8010` | RGX `0x201000000..0x2010fffff`; Fender `0x201d00000..0x201d1ffff` | power/clock 148 and 150; clock ID 265 |
| `gfx-kf`, `iop-gfx,t8010` | IOP `0x201d20000..0x201d2ffff`; shared Fender range above | power/clock 149; clock ID 265 |

The PMGR table names GFX domain 124 (map 4, index 5), child aliases
GFX-SGX 148 and GFX-KF 149, and GFX-BUSY 150. `ps-regs[4]` starts at
PMGR offset `0x80300`, so the domain-124 slot is
`0x20e000000 + 0x80300 + 5*8 = 0x20e080328`. These are exact topology and
power-control facts, not permission to write that register in the first
flight.

The reconstructed A10 driver agrees with this topology and supplies the
meaning of the coprocessor-local controls: firmware-window fields at Fender
`+0x200c` (4-byte stride) and IOP `+0x8` (8-byte stride), IOP window enable at
`+0x38`, Fender run bit 0 at `+0x2048`, and Fender power state at `+0x1000`
(`0x10 | state`, status mask `0x1f`). It boots `gfx-kf` as an AppleA7IOP V2
RTKit peer and says the firmware maps host memory through its own MMU. This
driver is corroborating reconstruction, not an exact stock-iOS register-write
trace.

There is no established A10 equivalent of Trigon's newer debug/cache-injector
register set. `Exploit/info.c` populates `gDeviceInfo.agx` only for A12 and
newer; A10 and A11 get no AGX PMGR address, PA mask, or hash index. Meanwhile
`Exploit/agx.c` hard-codes the newer block at `0x206140008` (L2C error),
`0x206140108` (L2C RAM config), `0x206150020/0x206150040` (ASC debug), and
`0x206040000` (debug wrapper). Reusing those addresses on A10 would be an
unsupported MMIO write, not a port.

That newer primitive injects one 64-byte cache line tagged with a physical
page number and then waits for cache eviction. It is useful for DRAM/cacheable
physical lines; it neither issues nor observes a requester-originated Device
MMIO load. Pointing it at IORVBAR or another peripheral would therefore not
prove that GFX can reach that peripheral and could trigger undefined
cache/device behavior. The payload lane here is deliberately different: if
the exact 18A8395 init parser accepts a Device descriptor, the running GFX
firmware executes an actual `ldr` as a foreign bus requester. Until that
mapping is proved, only AP-side inventory exists.

The newer firmware analysis on Ghidra `:8772` establishes the structure of the
RTKit init path, but it is not an offset source for 18A8395. In that build,
`FUN_00016c88` receives endpoint `0x20`, checks the `0x81` init tag, registers
a 4 KiB init page, then walks 16-byte descriptors of the form:

```text
+0x00 firmware VA
+0x04 physical PFN low
+0x08 physical PFN high/zero
+0x0c u16 page count
+0x0e u16 flags
```

The path has firmware-VA range checks but no observed physical-address
allowlist, so a foreign device page is architecturally plausible. That is
supporting evidence only. The exact 18A8395 parser/hook addresses remain a
gate.

There is no saved, exact 18A8395 runtime init page in the workspace. The large
`tools/ios-gpu-probe` corpus is A9/iOS 16.7.10, and the reconstructed A10 Linux
init layout came from the later iOS 15 firmware. Both are useful comparisons,
not safe binary patch inputs for this phone.

## What the Trigon scaffold proves

Developer signing only installs and launches the app; Trigon's CVE-2023-32434
path supplies the physical mapping primitive. Therefore this stage does not
depend on palera1n, a jailbreak daemon, SSH, or checkm8 after installation.
The app must call `a10_gfx_probe_inventory(aop_identity, ...)` while `gExploitEntry` and
Trigon's primitive table are still live.

The inventory is fail-closed on:

1. `hw.machine == iPhone9,3`, `hw.model == D101AP`,
   `kern.osversion == 18A8395`, Trigon A10, 16 KiB pages.
2. The already-proved harmless AOP wrapper word at physical
   `0x210800008`. The caller must pass the independently obtained AOP inventory
   baseline, and the AP read must equal it; the exact observed
   D101 value is `0x10e00000`, which publishes the `0x210e00000` aperture.
3. Apple's read set for the Fender firmware window:
   `0x201d0200c..0x201d02020`. IOVA must be zero, the reserved word zero,
   the physical base 16 KiB aligned, and the exact runtime length `0x87000`.
4. The live firmware's `Release` header and two immutable exact-version string
   anchors.

It does not read RGX, CPU IORVBAR, AIC timer/status, read-to-clear state, or
any unknown register. It does not import `physwrite*`.

## Staged ladder

### Stage 0 — read-only AP inventory (ready after app integration)

Run the Trigon exploit far enough to retain its temporary physical mapping,
call the inventory, save the report, then tear the mapping down normally. A
Metal object may be held by the app so iOS keeps GFX initialized, but the
inventory still refuses any live firmware mismatch.

Pass means the exact active window and the harmless AOP identity baseline are
known. It does **not** show that GFX can address the AOP page.

### Stage 1 — GFX DRAM heartbeat (payload built, deployment blocked)

`a10-gfx-dram-heartbeat.bin` only writes its 32-byte result structure through
`r0`; it never dereferences `r1`. The intended first hook flight is:

1. Prove an unused `>=0x100`-byte runtime range in exact 18A8395, including
   sleep/idle and at least one Metal submission.
2. Prove a periodic, non-IRQ, non-lock-held callback and its two original
   Thumb-2 words.
3. Copy the callback/result into firmware-window DRAM only, clean the AP cache,
   patch the exact callback, and observe two increments.
4. Restore the original hook words and zero the injected range before the app
   releases Metal or Trigon's mapping.

No Fender, IOP, mailbox, PMGR or RGX write belongs in this stage.

### Stage 2 — one GFX foreign read (payload built, mapping blocked)

The preferred first target is a **single 32-bit load** of the AOP wrapper
identity at PA `0x210800008`, not a timer and not CPU-private state. The host
must first compare the live AP/AOP inventory value. The exact init data then
needs one read-only Device mapping to a proved-free firmware VA; replacing an
unknown live descriptor is not allowed.

`a10-gfx-aop-identity-read32.bin` performs exactly one `ldr r4,[r1]`, stores
only to the DRAM result at `r0`, and returns. Static verification rejects any
store through `r1`.

Adding that Device mapping likely requires changing the init descriptor and a
controlled GFX firmware restart. Those control/MMIO writes are absent from the
checked-in default. A future implementation needs an exact state snapshot,
bounded waits, and byte-for-byte restoration before it can be enabled.

### Stage 3 — CPU0 IORVBAR discriminator (built, later only)

`a10-gfx-cpu0-iorvbar-read32-pair.bin` issues two aligned ARM32 word loads and
records low/high words. It cannot prove one atomic 64-bit IORVBAR fabric
transaction. A reset/fault would therefore be ambiguous. This stage comes
only after repeated Stage 2 success and needs a separate explicit gate.

### Stage 4 — sleep/reset retention

Only after the foreign read works should the test hold the app/Metal object,
enter the chosen AP halt/reset transition, and observe whether the heartbeat
continues. The exact iOS handler and `power-managed` policy establish a GFX
power-off path. The reconstructed A10 driver goes further: normal idle shuts
RTKit down and clears Fender run, and its system-suspend path explicitly
powers state 0 off and resumes from a fresh image/init page because firmware
state lasts only while the domain is powered. That reconstruction is not a
stock-iOS sleep trace, but it makes survival across ordinary deep sleep
unlikely. A missing heartbeat is expected and is not evidence that the
payload or descriptor failed. A core-only halt/restart while the GFX domain is
held on remains a separate, narrower experiment. Never combine the first
mapping flight with a sleep transition.

## Blockers and probability

| Question | Current assessment |
|---|---|
| Can the paid dev-signed app obtain the AP physical primitive without a jailbreak? | High, because this is Trigon's supported A10/iOS 14.1 path; integration must retain the mapping during the probe. |
| Can exact GFX code execute a DRAM-only callback and be restored? | 55–70% after exact hook/BSS proof. Thumb-2 payload mechanics are simple; choosing a truly quiescent hook is the risk. |
| Can the GFX system MMU map the AOP wrapper page? | 45–60%. The later descriptor parser accepts host PFNs without an observed PA allowlist, but exact 18A8395 init layout and restart behavior are unproved. |
| Can GFX read the AOP identity once mapped? | 65–80% conditional on the mapping. It is an ordinary 32-bit device load and the same word is already harmless from AP/AOP. |
| Can stock GFX remain executing across the relevant deep sleep? | 5–15%. Existing iOS behavior says the domain is parked/powered down; this is the route's largest architectural blocker. |
| Can it still help a warm jump that resets/halt-restarts only AP cores while GFX stays powered? | 20–35%. Plausible for a narrowly controlled core reset, not yet for stock deep sleep or untethered cold boot. |

The GFX lane is therefore worthwhile as a foreign-requester and fabric-access
experiment, but it is not currently the leading wake agent. AOP/PMP/SIO-class
always-on requesters remain better aligned with the final untethered goal.

## Offline build and first live command

Offline build/verification, already run successfully:

```sh
scripts/kpp/a10-gfx-build.sh
```

It emits `build/kpp/a10-gfx/manifest.json`; no device is opened. Current
payload hashes are:

```text
heartbeat       f5d65bdfa85ed19ea282288f2fa562f3fcb316d7cbcbd843b8a1cdcd32a0fb0d
AOP read32       213d7f25f3fcbfe5c8d6ace022d74a6bdea05dd74852ce3122374ce9e50e2940
IORVBAR 2xread32 abfa51a66453375d7241f82be33b61362fb11e47d3c5f2ba611a986cc695852e
```

After root integrates the two harness files into Trigon, adds the inventory
mode/result-plist glue, rebuilds/signs/installs the app, the exact first live
command is:

```sh
scripts/kpp/a10-gfx-run.sh inventory
```

The runner refuses unless the signed local app contains the reviewed
`[A10-GFX] inventory PASS` marker and the USB device reports exactly
`iPhone9,3`, `14.1`, `18A8395`. No later mode exists in the runner.
