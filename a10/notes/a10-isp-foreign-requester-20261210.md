# A10 ISP foreign-requester proof package (D101 / 18A8395)

Date: 2026-12-10

Status: offline verified; no phone was contacted. The default Trigon harness is
inventory-only and its object imports no physical-write primitive. The three
payloads are ready for app integration. Control-write modes remain deliberately
blocked until the app supplies a real AppleH9CamIn power/quiescence lease; an
environment variable is not accepted as a substitute for that lease.

## Result in one paragraph

The T8010 ISP is a promising **pre-sleep writer**, not a persistent wake agent.
It is a host-booted AArch64 CPU with a 36-bit, 4 KiB DART, and normal iOS maps
SoC MMIO through that DART. That is enough to justify a staged test of whether
an ISP-originated transaction can reach first a harmless AOP identity register
and then CPU0 IORVBAR. It is not yet evidence that the CPU-private/debug fabric
accepts the ISP requester: a fabric/DAPF/target firewall may abort or hang the
transaction after DART translation. The ISP, DART, and SMMU all lose power in
sleep, so a successful route must prepare retained AP state or a reset vector
before sleep; it cannot itself execute the post-sleep jump.

## Observed hardware facts

### D101 address map

The D101 ADT (`build/sep/d10/d101-dt.json`) and the reconstructed Linux DT agree:

| Block | Physical address | Size / relevant offset |
|---|---:|---:|
| ISP low window | `0x205b00000` | `0x28000` |
| ISP DART walker/register bank | `0x205b28000` | `0x4000` |
| ISP SMMU front-end | `0x205b2c000` | `0x4000` |
| ISP high window | `0x205b30000` | `0x110000` |
| ISP CPU wrapper | `0x205c00000` | inside high window |
| ISP CPU base | `0x205c00008` | 32-bit control register |
| ISP CPU mask | `0x205c00028` | 32-bit control register |
| ISP CPU control | `0x205c00044` | `0x30` starts CPU in Linux driver |
| RTMUX PMGR state | `0x20e0802a8` | always-on PMGR window |
| ISP_SYS PMGR state | `0x20e0802d0` | actual state is bits `[7:4]` |
| AOP wrapper identity | `0x210800008` | harmless 32-bit read; observed `0x10e00000` |
| CPU0 IORVBAR | `0x202050000` | one architectural 64-bit load in stage 3 |
| CPU1 IORVBAR | `0x202150000` | not used by this proof |
| CPU0 debug/coresight | `0x202010000` | `0x40000`, not touched by this proof |

The Linux DT describes ISP streams 0 through 3 and explicitly says both DART
blocks go off with ISP_SYS (`t8010.dtsi:469-510`). The PMGR description places
ISP_SYS at PMGR `+0x802d0`, parented by RTMUX at `+0x802a8`
(`t8010-pmgr.dtsi:355-378`).

### DART/SMMU topology, resolved

`0x205b2c000` is **not** a second page-table walker and has no TTBR bank. The
TTBRs for all four streams are only at `0x205b28000 + 0x40 +
4 * (stream * 4 + index)`. The SMMU front-end shares that walker and mirrors
only translation-enable bit 7 for each stream in its packed TCR at `+0x0c`.

This is explicit in `drivers/iommu/apple-dart.c:516-563`: iOS ordering is DART
TCR first, read it back, then RMW the corresponding SMMU TCR bit. The harness
uses that per-stream order, preserves every non-enable TCR bit, and saves and
verifies all 16 DART TTBR words plus both complete TCR words on restoration.
It also clears and verifies any experiment-created DART/SMMU W1C fault latch.
It never invents an SMMU TTBR bank.

The old DART uses 4 KiB pages and a 36-bit output address. Table entries are
`PA | 3`; a writable leaf is `PA | 3`; a read-only leaf is `PA | 0x83`. All
three target PAs fit the 36-bit output mask. Invalidation of all four streams is
the self-clearing command `0x00000f02` at DART `+0x0`.

### Normal iOS already routes ISP transactions to SoC MMIO

Ghidra observations in the A10 / iOS 14.1 (18A8395) kernelcache:

- AppleH9CamIn start at `0xfffffff0068c0448` constructs a physical descriptor
  for `0x20e084000` / `0x4000` and maps it through the ISP DART.
- The common ISP mapper at `0xfffffff0068bf4a4` creates the IODMACommand path;
  there is no target-address allowlist in that helper.
- AOP motion setup at `0xfffffff0068c4e84` maps a dynamically supplied AOP
  interrupt-register physical page through the same mapper.

That proves DART-to-general-SoC-MMIO routing. It does **not** prove that an ISP
requester may access CPU-private IORVBAR or debug registers. A downstream
fabric, DAPF policy, requester-ID rule, or target-local lock can still reject
the translated request, and the old DART has no visible bypass-DAPF bit.

### Power and iOS-driver race

The ISP block is unsafe to read while ISP_SYS is off. The Linux driver carries
the same rule in code: its IRQ path takes the ISP mutex and refuses to touch
registers unless `isp->powered` is true (`t8010_isp.c:1114-1129`), and runtime
PM leaves ISP_SYS off until use (`t8010_isp.c:4420-4430`). Powering the ISP also
brings up dart-isp through a device link (`t8010_isp.c:1435-1443`).

Therefore a PMGR read showing state `0xf` is necessary but not sufficient: iOS
could power the device down immediately after that read. Before any control
mode, the app must acquire an exclusive AppleH9CamIn/ISP driver lease which:

1. holds ISP_SYS and RTMUX active for the whole transaction;
2. excludes the camera driver, IRQ worker, and power manager from racing DART
   or CPU-wrapper state;
3. presents the ISP CPU stopped and both PMU busy registers zero; and
4. stays held until the harness has verified restoration.

The scaffold exposes this as `a10_isp_probe_set_platform_session()` with
`begin`, `held`, and `end` callbacks. No callbacks are installed by default,
so even a control-enabled build refuses before reading ISP-domain MMIO. If
restoration fails, the harness returns `ENOTRECOVERABLE`, does not call `end`,
and tells the operator to retain the process/lease and reboot.

## Proof artifacts

Build and verify offline:

```sh
scripts/kpp/a10-isp-build.sh
```

The verifier enforces a 4 KiB image, entry at zero, result ABI at IOVA `0x600`,
16 exception vectors at `0x800`, no store through the foreign-MMIO base, exact
load width/count, the default no-write harness import set, and compilation of
the separately gated implementation.

| Image | Result kind | Operation | SHA-256 |
|---|---:|---|---|
| `a10-isp-dram-heartbeat.bin` | 1 | DRAM result only; no foreign load | `8eef74165c4439a992a813229c45c8fad48ca625c4ca58dcb66d094f5b77d135` |
| `a10-isp-aop-identity-read32.bin` | 2 | exactly one `ldr w21, [x20, #8]` | `893bb845cd57fb72afff3fe75f2a4913484e8f6acdefedd92e7a74fcd038f3f0` |
| `a10-isp-cpu0-iorvbar-read64.bin` | 3 | exactly one architectural `ldr x21, [x20]` | `df9f3efef65c566e5c51c09ee72da8a2d00cf8266afb1b3e54d97f24995410` |

The last statement is about the AArch64 instruction issued by the ISP CPU; it
does not assert how the downstream interconnect splits or transports the load.
The generated `build/kpp/a10-isp/manifest.json` records source/harness hashes,
the target tuple, topology, PMGR gate, and artifact hashes.

Owned source files:

- `scripts/kpp/a10-isp-probe.S`: raw AArch64 payload and fault latch.
- `scripts/kpp/a10-isp-probe.ld`: exact image layout.
- `scripts/kpp/a10-isp-build.sh`: offline builder.
- `scripts/kpp/a10-isp-verify.py`: byte/disassembly/import verifier and manifest.
- `scripts/kpp/a10-isp-readonly-harness.[ch]`: Trigon-compatible scaffold.
- `scripts/kpp/a10-isp-run.sh`: exact-target launch gate; no installation.

## Trigon integration specification

This path needs Trigon's in-app physical mapping primitive, not a jailbreak
daemon. On A10, `trigon()` calculates `gMappingBase` from the iBoot handoff and
keeps `gExploitEntry` live during test mode. Existing AOP tests already use
`map_page(gMappingBase, VM_PROT_READ | VM_PROT_WRITE)` as a known-physical,
16 KiB shared page. Reuse that exact page for the ISP buffer:

```c
struct a10_isp_probe_buffer buffer = {
    .va = (void *)map_page(gMappingBase, VM_PROT_READ | VM_PROT_WRITE),
    .pa = gMappingBase,
    .size = 0x4000,
};
```

Integration must reject a non-16-K-aligned `gMappingBase`, retain
`gExploitEntry` and `gPrimitives` until cleanup finishes, load the selected
verified 4 KiB payload from the signed app bundle, and call
`a10_isp_probe_run()` before Trigon clears its primitives. The harness uses
subpages `+0x0000` for code/result, `+0x2000` for the root table, and `+0x3000`
for the leaf table; IOVA `0x1000` is either unmapped or the single read-only
target page. All writes through Trigon's device-style physical aperture are
naturally aligned 32-bit operations (not libc bulk stores). Unmap the AP view
only after verified restoration.

For the first app build, compile with `A10_ISP_ENABLE_CONTROL_WRITES=0`. Add
the C/header to the Trigon target and wire autorun mode 0 only. A later
control-enabled build requires all of:

- compile-time `A10_ISP_ENABLE_CONTROL_WRITES=1`;
- the explicit runtime token already checked by the harness;
- a real registered platform-session implementation as described above; and
- the launcher's separate human acceptance gate.

Do not represent an AV capture session or a PMGR `0xf` sample alone as an
exclusive lease. The unresolved work is an iOS-driver synchronization hook,
not payload assembly or DART layout.

## Safe live ladder

Never auto-advance. Stop on any mismatch, exception, timeout, DART/SMMU fault,
restoration error, app crash, or device reset.

### Stage 0 — independently live inventory

After the inventory-only app has been integrated, signed, installed, and is
not running, the exact first live command is:

```sh
scripts/kpp/a10-isp-run.sh inventory
```

This mode reads only the always-on PMGR state words, the previously observed
AOP wrapper identity, and CPU0 IORVBAR (the same direct AP read Trigon already
uses). It intentionally does not read ISP, DART, or SMMU registers. Its harness
object imports no physical-write primitive. Expected AOP identity is exactly
`0x10e00000`; save the complete log and stop if it differs.

### Stage 1 — DRAM heartbeat

Only after implementing and reviewing the platform lease, build the gated app,
export `A10_ISP_I_ACCEPT_CONTROL_WRITES=YES` and
`A10_ISP_POWER_SESSION_INTEGRATED=YES`, then run:

```sh
scripts/kpp/a10-isp-run.sh heartbeat
```

This changes only DART/SMMU enable bits, TTBRs, and ISP CPU-wrapper control,
then restores and verifies them. The ISP payload touches only the shared DRAM
result page. A passed heartbeat proves arbitrary standalone ISP execution and
the table geometry, but says nothing about foreign MMIO.

### Stage 2 — harmless foreign-requester MMIO read

```sh
scripts/kpp/a10-isp-run.sh aop-identity
```

The target page is DART-read-only. The payload performs one 32-bit read of
IOVA `0x1008`, corresponding to PA `0x210800008`, and compares its result with
the AP-side inventory value. Expected D101/18A8395 value is `0x10e00000`.
Passing proves ISP requester -> DART/SMMU -> external MMIO routing.

### Stage 3 — CPU-private discriminator

After stages 1 and 2 have passed and logs/restoration are clean, additionally
export `A10_ISP_I_ACCEPT_CPU_PRIVATE_READ=YES` and run:

```sh
scripts/kpp/a10-isp-run.sh iorvbar-read64
```

The target page is read-only and the payload issues one aligned architectural
64-bit load. A matching value proves CPU-private visibility. A captured
synchronous abort is a clean negative result. A reset/hang is inconclusive
between firewall denial, target behavior, and fabric timeout; do not retry
variants until that failure is explained.

No stage writes AOP, IORVBAR, debug, or any target page. “Read-only” refers to
the foreign target; stages 1-3 necessarily make reversible control writes to
the ISP DART/SMMU and CPU wrapper.

## Alternative non-SEP IOPs

All percentages are engineering priors before the first discriminator, not
measured success rates and not independent probabilities.

Concrete fallback evidence:

- D101 `gfx-kf` occupies `0x201d20000/0x10000` and
  `0x201d00000/0x20000` and is marked `shutdown-sleep`. In the extracted GFX
  firmware, `FUN_00029cfc` maps a full 64-bit PA without a target allowlist;
  `0x201d00000` (Fender) and `0x20e104000` (AIC page) are observed external
  mappings. The firmware CPU is ARM32 RTBuddy, making exact 64-bit target
  access and lifecycle control harder than ISP.
- AVE is another host-loaded ARM32 firmware target. Its normal driver maps the
  PMGR page at `0x20e088000` through its DART with `dma_map_resource`, which is
  useful external-MMIO precedent, but AVE also powers down for sleep.
- VXD occupies `0x208100000/0x30000` plus `0x208130000/0x1000`. Its unsigned
  META firmware has a 40-bit GART whose PTE encoding can represent the target
  PAs, but no normal VXD-to-MMIO mapping was found and it has no separate DART.
- ANS/NVMe offers mailbox and DMA primitives through DART/NVMMU/SART, but no
  evidence of an independent requester route to AP-private reset/debug state;
  its sleep power behavior is also unfavorable.

| Route | Evidence | Benign external-MMIO read | CPU-private read | End-to-end warm-jump utility |
|---|---|---:|---:|---:|
| ISP | AArch64, unsigned host-loaded firmware, 36-bit DART, normal iOS maps PMGR/AOP MMIO | 55-70% | 30-50% | 10-20% |
| GFX | host-loaded ARM32 RTBuddy; firmware mapper `FUN_00029cfc` accepts 64-bit PA; known Fender/AIC MMIO mappings | 40-60% | 20-35% | 5-12% |
| AVE | host-loaded ARM32 firmware; its DART maps PMGR `0x20e088000` via `dma_map_resource` | 35-55% | 15-30% | 4-10% |
| VXD | unsigned META firmware and 40-bit GART, but no observed MMIO mapping and harder tooling | 15-30% | 10-20% | 2-8% |
| ANS/NVMe | useful host command/DMA engine, but no independent AP-control path and power is lost in sleep | under 10% | under 5% | under 5% |

ISP is first because its CPU and firmware format are simplest and iOS already
demonstrates MMIO through its DART. GFX is the best fallback if ISP requester
policy blocks CPU-private pages; it has external-MMIO precedent but ARM32
payload/tooling and RTKit lifecycle add risk. AVE is similar but less mature.
VXD lacks the critical proof that its GART can target MMIO. None of these IOPs
is expected to survive AP deep sleep, so none replaces an always-on wake agent;
their useful role is to prepare AP reset/debug/vector state before sleep.

## What each outcome means

- Heartbeat fails: fix power/session, firmware entry, or DART geometry; do not
  infer a requester firewall.
- Heartbeat passes, AOP identity fails with a captured abort: DART works but
  foreign MMIO is filtered or the target mapping attributes are wrong.
- AOP identity passes, IORVBAR aborts: general SoC MMIO is reachable but
  CPU-private routing is filtered/locked; try GFX/AVE requester IDs before
  attempting writes.
- IORVBAR matches: proceed to a separate, read-only CPU debug identity/status
  probe. It still does not prove post-KTRR write authority or a viable reset.
- Any restoration mismatch: keep the app and lease alive and reboot. Do not
  release the camera driver or let iOS continue with unknown translations.

The current strongest blocker is the iOS AppleH9CamIn power/quiescence lease.
The current strongest architectural unknown is downstream requester policy for
CPU-private pages. The payload, load widths, DART topology, default no-write
gate, and restoration checks are no longer the unknowns.
