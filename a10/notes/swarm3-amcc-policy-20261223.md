# Lane 01 — AMCC policy and lock implementation on D101 / 18A8395

Date: 2026-12-23. Research only: no phone, source edits, builds, or device actions.
Target: iPhone9,3 / D101AP / T8010 / iOS 14.1 18A8395.

Evidence labels: **[B]** exact 18A8395 kernelcache read in shared Ghidra `:8784`;
**[Bi]** exact 18A8395 iBoot read in shared Ghidra `:8777`; **[S]** supporting source
or document (different version unless noted); **[M]** existing measured receipt in the
ledger; **[I]** inference; **[U]** unknown.

Artifacts verified:

- Kernelcache `build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`,
  SHA-256 `ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419`.
- iBoot `build/firmware/iphone7/iboot-18A8395/18A8395__iPhone9,3/Firmware/all_flash/iBoot.d10.RELEASE.im4p.dec`,
  SHA-256 `cffb13287da7c89acfed841e0354176ddb7ef606a1aa555e3908840200f9f471`,
  raw base 0.
- Supporting: `third_party/xnu-8796.141.3` (newer than 18A8395, used only for names/
  context where stated), `third_party/pongoOS/src/drivers/tz/tz.c`, and
  `docs/iphone7/bpr-tz0-boot-route.md`.

## 0. Result

**No viable AMCC-policy candidate for an iOS→m1n1/Linux transition with the Linux MMU
on was found (0 candidates).** On this exact iBoot/kernelcache pair:

- `/chosen/lock-regs/amcc` describes one aperture, one plane, one range child
  `amcc-ctrr-a`, with only lower-limit (`+0x7e4`), upper-limit (`+0x7e8`) and lock
  (`+0x7ec`, mask 1, value 1). There is **no `enable`, `write-disable`,
  `dsid-force-enable`, `master-lock`, `broadcast`, `ctrr-b`, `ctrr-c` or `ioa`**
  property in the D101 tree. XNU's optional enable/write-disable globals stay zero and
  are never written.
- XNU's rorgn code programs only the lock (`+0x7ec = 1`); iBoot directly programs only
  the lower/upper range for `ctrr-a` (with readback verification) and the SEP-facing
  `tz0` block. No software write path in exact iBoot or XNU writes `ctrr-a` range/lock
  other than these.
- The XNU AMCC error handler's “ignored” branches are panic-suppression after hardware
  has already logged/rejected a transaction. They do **not** indicate write acceptance
  and write no policy register except clearing status `+0x708`.
- Several genuine software-accessible AMCC-block surfaces outside `+0x7e4/7e8/7ec`
  exist, but they are error-interrupt control (`+0x700/+0x72c/+0x708`), MCC cache/perf
  registers (`+0x780`, `+0x78c`, `+0x798`, `+0x7a0..+0x7b0`, `+0x7c8`, `+0x7d8`,
  `+0x804..+0x80c`, `+0x4000` strides), and the SEP `tz0` block (`+0x480/+0x484/
  +0x490`). None is an alternate AMCC RoRgn bound/enable/lock.

## 1. Exact lock-register description built by iBoot

iBoot has one fixed source tree, built by `FUN_00017214` (`:8777`, base 0), used by
the generic applier `FUN_00052e14` and copied to `/chosen/lock-regs` by
`FUN_00053878`. Decoding its writes:

Root node `"amcc"` (node type `0x1000`):

| Property | Value |
|---|---|
| `aperture-count` | 1 |
| `aperture-size` | `0x00200000` |
| `plane-count` | 1 |
| `plane-stride` | 0 |
| `aperture-phys-addr` | `[0x200000000]` (one 64-bit PA) |
| `cache-status-reg-offset` | `0x780` |
| `cache-status-reg-mask` | 1 |
| `cache-status-reg-value` | 0 |

Children:

- **`amcc-ctrr-a`** (type `0x100`, visible to `/chosen`):
  - `page-size-shift = 14`
  - `lower-limit`: offset `0x7e4`, mask `0xffffffff`, no value property
  - `upper-limit`: offset `0x7e8`, mask `0xffffffff`, no value property
  - `lock`: offset `0x7ec`, mask `1`, value `1`
  - **No** `enable`, `write-disable`, `dsid-force-enable`, `broadcast` or
    `master-lock` entries.
- **`tz0`** (type `0x103`, byte at node-field `+4` has bit 2 set; `FUN_00053878`
  skips entries with bit 2 set, so it is **not exported** to `/chosen`):
  - `page-size-shift = 12`
  - `lower-limit`: offset `0x480`, mask `0xffffffff`
  - `upper-limit`: offset `0x484`, mask `0xffffffff`
  - `lock`: offset `0x490`, mask `1`, value `1`

`ctrr-b`, `ctrr-c`, `ioa`, `tz1..tz3`, `broadcast`, `master-lock` and
`dsid-force-enable` names exist only in the generic parser tables; D101's builder
instantiates none of them. This is a bounded negative for “range A/B/C” and for
enable/write-disable control on this SoC.

The exported `/chosen/lock-regs` tree matches the ADT node listing in
`build/adt-dl-t8010/d101.txt:196-201` (only `amcc` → `amcc-ctrr-a`).

### 1.1 `FUN_00052e14` semantics (exact iBoot applier)

The generic applier maps the child-node properties as follows:

| Flag bit | Property | Effect on D101 |
|---|---|---|
| 0 | lower/upper limits | values from descriptor; normal mode writes then reads back; bit30 queues commands |
| 1 | `enable` (type 3) | absent → skipped |
| 2 | `write-disable` (type 5) | absent → skipped |
| 3 | `lock` (type 4) | present only for `tz0` in direct iBoot path; queued for event 5 |
| 4 | `dsid-force-enable` (type 6) | absent → skipped |
| 5 | `master-lock` (parent type `0xc2`) | absent → skipped |
| 30 | command-queue mode | emits AOP command records via `FUN_0000aa20`/`FUN_0000acac` instead of MMIO stores; requires a stream id ≠ −1 |

`cache-status` (parent type `0xc1`) is recognized and duplicate-checked in the
property scan but its pointer is overwritten at `0x52f84` and never used. `broadcast`
(type `0xc0`) would be written unconditionally if present; it is absent.

In normal mode (bit30 clear; `FUN_00052e0c` sets param 5 to −1), each selected
property is written directly to `aperture_base + plane*stride + reg_offset` and then
read back; a readback mismatch accumulates and panics with code `0x5c3`. The lock
property additionally checks that `(read & mask) != value` before storing (error
`0x46e` if already set), then stores and verifies it. In bit30 mode
(`FUN_00053870`/`FUN_000190c4`), writes are queued as AOP command records and there
is no direct hardware write.

## 2. iBoot write and readback sequence on D101

### 2.1 AMCC `ctrr-a` range comes from the loaded kernel image

`FUN_00015158` (kernel loader) locates the kernel segment range:

- `__PRELINK_TEXT` if present and nonzero, else `__TEXT` (`0x15bb0..0x15c00`).
- End is `__LAST` (`0x15c00..0x15c44`).
- Calls `FUN_00025cd4(start, size, 1)` at `0x15d70..0x15d7c`; that calls
  `FUN_0002b22c`, which requires 16 KiB alignment and stores:
  - `desc+0x10 = (start − 0x800000000) >> 14`
  - `desc+0x14 = ((end − 0x4000) − 0x800000000) >> 14`
  - `desc+0x08 = end − 0x4000` (inclusive end)

`FUN_00025cec` returns that descriptor (`&DAT_00088cc8`).

### 2.2 Direct writes in `FUN_0001770c` (case `param_1 == 3`)

The exact 18A8395 iBoot case 3 role matches the boot-type-3 `platform_bootprep`
role described in `docs/iphone7/bpr-tz0-boot-route.md:29-35` (the document is for the
19H422 iBSS, so only the shared code shape is supporting context).

- `FUN_00018680` (`0x18680`) builds the TZ0 descriptor from memory-map region type 4
  via `FUN_00052838(4)`, `FUN_0002b29c` (4 KiB pages above `0x800000000`), and calls
  `FUN_00052e0c(desc, 0x1000, 0x103, 0x19)`:
  - child `tz0`; flags 0x19 = range + lock + dsid-force-enable (dsid absent).
  - writes `tz0` lower `+0x480`, upper `+0x484`, lock `+0x490=1`, with readback
    verification.
  - The measured live range is base `0x7c05c`, end `0x7de5b`, lock `1`
    (`0x87c05c000..0x87de5bfff`), matching `docs/sep/d10-device-reads.md:28-35`.
- `FUN_0001770c` case 3 calls `FUN_00052e0c(descriptor, 0x1000, 0x100, 1)`:
  - child `ctrr-a`; flags 1 = lower/upper only.
  - writes AMCC `+0x7e4` and `+0x7e8` and verifies them by readback.
  - **does not write `+0x7ec`**.
- Boot path case 5 in `FUN_0001770c` skips both direct setup calls (retained-state
  path; full reset-domain analysis is lane 05).

`tz0` is a separate TrustZone/SEP range firewall, visible only to iBoot (pongoOS
`tz.c` documents `0x480` base / `0x484` end / `0x490` lock and the 4 KiB page
encoding); it does not cover the kernel image or impose KTRR execution exclusion.

### 2.3 AOP event-5 command stream

`FUN_00018b50` registers event-sequence callbacks via `FUN_00018c5c`; event id 5
uses callback `FUN_00018d10`. On callback iteration `param_3 == 1`:

- It always calls `FUN_0001a8b8(0x210e00000)` (checked before the `param_1 != 5`
  branch). That reads two u32 words from AOP SRAM `0x210e00000/4` and queues writes
  to AMCC aperture offsets `+0x4c8` and `+0x4a4` into stream/event 5.
- If `param_1 != 5`, it also calls `FUN_000190c4` for `tz0` then `ctrr-a`; that
  wrapper sets flags `0x40000009` (bit30 + range + lock), so `FUN_00052e14` queues
  `ctrr-a` lower/upper/lock and `tz0` lower/upper/lock writes into event 5 instead of
  writing hardware.
- Iteration `param_3 == 3` injects a static 0x952-byte command blob at
  `DAT_0006af00`.

This is a real static finding, but these are **fixed legitimate range/lock values**
queued for AOP replay, not an attacker-settable policy input. The existing live
mode-1 inventory (`A10-WARM-JUMP-LEDGER.md`) parsed only event 7 (and found no write
to `+0x7ec`); it did not report parsing event 5. Live event-5 contents and the
meaning of `+0x4a4/+0x4c8` remain **[U]**; no live device data was taken in this lane.

## 3. Exact XNU implementation

### 3.1 Parser `FUN_fffffff007271720`

Reads `/chosen/lock-regs/amcc` and `/chosen/lock-regs/amcc/amcc-ctrr-a`:

- Parent: `aperture-count` (≤16), `aperture-size`, `plane-count` (≤16),
  `plane-stride` (optional, default 0), `aperture-phys-addr` array, and
  `cache-status-reg-offset/mask/value` → `0xfffffff0070e3ac8/acc/ad0`.
- Child: `page-size-shift` → `e3ad4`; `lower-limit` → `e3ad8/ae0` (offset/mask;
  value not required); `upper-limit` → `e3ae4/aec`; optional `enable` →
  `e3af0/af4/af8`; optional `write-disable` → `e3afc/b00/b04`; `lock` →
  `e3b08/b0c/b10` (required offset/mask/value); sets parsed flag `e3b18`.
- On D101 the optional enable/write-disable properties are absent, so their offset,
  mask and value cells remain zero (BSS). `cache-status` is parsed into `e3ac8..e3ad0`
  but has **no other direct xref/consumer** anywhere in the kernelcache.

### 3.2 Range read `FUN_fffffff007271470` (rorgn_stash_range)

- Maps each aperture and reads the lower/upper limit registers at offsets from DT
  across every plane, requiring all values to match.
- Converts raw indices using `gPhysBase` (`0xfffffff0070e3e68`):
  - `DAT_fffffff007814a00 = gPhysBase + (lower_raw << page_size_shift)`
  - `DAT_fffffff007814a08 = gPhysBase + (upper_raw << page_size_shift) + (1 << page_size_shift) - 1`
  - Thus `upper_raw` is an **inclusive last-page index**, not an exclusive end.
- Separately computes the CTRR protected-bound cells `0xfffffff0070e3b20/3b28` from
  kernel segment/translation state for later writes to `S3_4_C15_C2_3/4`.

### 3.3 Lockdown `FUN_fffffff007271db8` (rorgn_lockdown)

Called from `machine_lockdown` in `FUN_fffffff007198648`:

1. `FUN_7271720` ensures DT parse.
2. Translates `DAT_814a00/08` with `phystokv_8entry`, calls `FUN_712d5dc(start,len)`
   → `FUN_712d5a0` toggles bit 11 of `S3_0_C15_C4_0` while `FUN_712d564` performs
   `DC CIVAC` clean+invalidate over the AMCC range, then restores bit 11.
3. For each aperture/plane (descending), conditionally stores:
   - enable value at `base + plane*stride + e3af0` if mask `e3af4 != 0`
   - write-disable value at `... + e3afc` if mask `e3b00 != 0`
   - lock value at `... + e3b08` if mask `e3b0c != 0`
   - `ISB`, then next plane.
   On D101 only the lock mask is nonzero: **one 32-bit store of `1` to `0x2000007ec`**.
4. Writes `S3_4_C15_C2_3 = 0x70e3b20`, `S3_4_C15_C2_4 = 0x70e3b28`,
   `S3_4_C15_C2_2 = 1`, then `ISB; TLBI VMALLE1IS; DSB ISH; ISB`.
5. Unmaps and frees the aperture mappings.

There is **no readback/verification in XNU** after the lock store, and no write to
`+0x7e4`, `+0x7e8`, `+0x780`, or any other AMCC register from rorgn code.

### 3.4 AMCC error handler `FUN_fffffff006d43830`

Called through `FUN_fffffff006d43754`; holds AMCC mapped base at `param+0xa0`, reads
status at `+0x708`, and handles ECC bits (bit 22 multi-bit, bit 21 single-bit) then
AMCC errors:

- Regular fatal path: reads `+0x714`, `+0x718`, `+0x71c`, `+0x720`, `+0x724`,
  `+0x728` for diagnostics, then calls `FUN_fffffff006d47724`, which panics with
  `AMCC Error! AMCC_IRERRDBG_INTSTS=..., MCCTAGPARLOG1/2..., MCCDATERRLOG...,
  MCCAFERRLOG[0..2]..., RNKCFG[0..3]...`.
- **Branch A (logged ignored)**: if `([+0x728] & 0xff) == 0x88`, logs
  `AMCC Error from IODAP (ignored)` using format at `0x5c8f974`, then clears
  `+0x708` and returns. It does not change any policy register.
- **Branch B (silent ignore)**: if `([+0x728] & 0xff) <= 1`, it forms a fault
  address from `[+0x720]` plus the low nibble of `[+0x724]` (BFM `x9,x8,#0x20,#3`)
  and requires:
  - `(MCCAFERRLOG1 & 0x7f0000) == 0x7f0000` (`~err1 & 0x7f0000 == 0`)
  - bit 24 of `MCCAFERRLOG1` == 0
  - bit 24 of `INTSTS` == 1
  - `(MCCAFERRLOG1 & 0x3f00) == 0xc00`
  - fault address in `[0x800000000 + (lower_reg << 14),
    0x800000000 + ((upper_reg + 1) << 14))`
  If all hold, it increments `DAT_fffffff007a51968` and clears `+0x708`/returns
  without panic. No policy write.
- **Mode 54 contrast [M]**: the Fender store to `0x804a14100` produced
  `INTSTS=0x1800000`, `MCCAFERRLOG[0]=0x04a14100` and a fatal `AMCC Error!` panic.
  The fault address matched the intended target and lies inside the AMCC range, yet
  the handler did not take either ignored branch (its `MCCAFERRLOG1`/status signature
  did not match). This demonstrates both that the address check alone is not enough
  and that paying attention to handler ignore conditions cannot turn a rejected write
  into an accepted one.

### 3.5 Other AMCC-block writes in XNU

**AppleT8010PlatformErrorHandler::start** (`0x6d43370..0x6d43750`) maps
`/arm-io/error-handler` reg[0] (through `/arm-io` ranges: child 0 →
`0x200000000`, size `0x1000`) at object `+0xa0`, and writes:

- `+0x700 = 0x037f0000`
- `+0x72c = 3`
- reads `+0x708`, writes it back (clear status)

`FUN_6d437b8` and the platform action handler `FUN_6d443d8` repeat this on
`gIOPlatformActiveActionKey`; on `gIOPlatformQuiesceActionKey`, `FUN_6d443d8` writes
`+0x700 = 0` (and performs the analogous CP map write). These are error-interrupt/
status controls, not RoRgn range or lock fields.

**AppleT8010MemCacheController** (`FUN_6d446f8` start, string
`AppleT8010MemCacheController::start`) maps `/arm-io/mcc` reg[0], which `/arm-io`
ranges translate to physical `0x200000000..0x2002fffff` (it includes AMCC
`0x200000000..0x2001fffff` plus AMCX at `+0x200000`), and stores at object `+0x110`.
Its exact AMCC-block stores include:

- `FUN_6d4588c` (“Applying MCC Tunables”): `+0x780` bits 4,7 and clear bits 5-7;
  `+0x798`, `+0x7d8`, `+0x804`, `+0x808`, `+0x80c`, and per-channel/rank offsets
  `0x4000..0x3c000` (stride `0x4000`), plus `+0x4/+0x8/+0x20`.
- `FUN_6d455ec`: on quiesce clears `+0x798` low bits, polls `+0x79c`, clears bit 0 of
  `+0x780`; on active sets `+0x7c8 |= 0x1010`, `+0x780 |= 1`, rewrites `+0x798`,
  calls `FUN_6d4588c`, and optionally writes MCC tunables `+0x7a0..+0x7b0`.
- `FUN_6d45c9c`: writes cache flush command `+0x78c = (PA>>6)|0xc0000000`, polling
  bit 31 of `+0x78c`; on unaligned fallback sets `+0x780 |= 0x1000`.
- `FUN_6d45a64`: performance-state writes to `+0x798` and AMCX (`+0x200580` etc).

The strings `-disable_mcc` / `-disable_mcc_perfcntr` and
“found -disable_mcc in boot-args, will skip switching to M$ into cache mode”
(`0x5c90265`, xref from MCC start logic) confirm `+0x780` is the M$ cache-mode/status
control, not an AMCC RoRgn enable. The iBoot `/chosen/lock-regs/amcc` property
`cache-status-reg-offset=0x780, mask=1, value=0` refers to this same bit, but XNU's
rorgn code neither reads nor enforces it; the only XNU writer is the MCC driver
(`+0x780 |= 1` on platform active, `&= ~1` on quiesce). A bounded store scan of the
AppleT8010PlatformErrorHandler/MemCacheController region (`0x6d43000..0x6d47fff`)
shows no stores to `+0x7e4`, `+0x7e8`, or `+0x7ec`.

## 4. Measured values and persistence

- Mode 1 [M] (`179711847738843`): `gPhysBase=0x800000000`, AMCC raw
  `base=0x72e`, `end=0xf7a`, `lock=1` → `0x801cb8000..0x803debfff` inclusive
  (`mode1` printed the last-page base `0x803de8000`; adding `0x3fff` gives the
  inclusive end). CPU0 reset vector `0x8037b0000` is inside (`covered=yes`).
- Mode 63 [M] (`179718700996711`): `amcc_raw=0xb75..0x13c1 lock=1`,
  decoded `0x802dd4000..0x804f04000` (inclusive end `0x804f07fff` with the upper-page
  convention above); CTRR `[0x802dd4000,0x804efffff]` and XNU rorgn
  `[0x802dd4000,0x804f07fff]`. CPU executable range is wholly covered.
- Mode 50 [M] (`179711789376487`): `0x2000007ec` read `1` before `IOPMSleepSystem`
  and `1` after wake. Retained across S2R; window before AP resumes is not excluded
  by this measurement (as recorded in the ledger).
- TZ0 live measured `+0x480=0x7c05c`, `+0x484=0x7de5b`, `+0x490=1`
  (`docs/sep/d10-device-reads.md:28-35`).
- Cold/reset boot behavior: iBoot `FUN_0001770c` case 3 writes `ctrr-a` limits and
  verifies readback, and writes TZ0 lock (with “already locked” pre-check). This
  implies the AMCC state is expected to be unlocked/reset on the path that runs
  case 3 (reset-domain detail owned by lane 05); **[I]**, not a new measurement.
- XNU quiesce clears AMCC error config `+0x700` and active restores it **[B]**; no
  measurement of this field was taken.

## 5. Bounded negatives and candidate assessment

1. **Additional AMCC range/enable/write-disable/planes/A-B-C surfaces — absent
   [Bi][B].** Exact D101 iBoot constructs one aperture, one plane, one range child
   (`ctrr-a`) with only lower/upper/lock; XNU's optional enable/write-disable fields
   stay zero and there are no stores to any such register. There is no hidden
   ctrr-b/c/ioa instance in the source tree builder or live ADT child list. No chain
   to an accepted write or Linux MMU-on execution.
2. **`cache-status` `+0x780` / MCC cache-mode registers — real, but not an AMCC
   protection policy [Bi][B].** The property is parsed by XNU and unused by rorgn
   code; the MCC driver independently toggles `+0x780` bit 0 (M$ cache mode) and
   configures cache/perf registers. No static evidence connects these to RoRgn
   bounds/lock or write admission; whether cache-mode/timing changes interact with
   protected-line writeback is a cache/ordering question for lane 11, not an AMCC
   policy bypass. No candidate from this lane.
3. **Error-interrupt/config `+0x700/+0x72c/+0x708`, ignored-error branches, TZ0, and
   AOP event-5 queued writes — no admission or execution effect [B][Bi][S].**
   `+0x700/+0x72c` are written only by the error-handler start/active/quiesce logic;
   `+0x708` is W1C status. Both ignored branches run after the hardware has logged
   and rejected a transaction and just clear status/return (or increment a counter).
   TZ0 (`+0x480/+0x484/+0x490`) protects the SEP range and is boot-locked/not
   exported to XNU; SEP is excluded. Event-5 AOP commands are fixed legitimate
   range/lock values (plus unknown `+0x4a4/+0x4c8` values from AOP SRAM), executed
   after the one-way lock is already set; no chain to Linux MMU-on execution.

**Contradictions / uncertainties to keep explicit:**

- The older ledger note “cache-status register XNU checks once at lockdown (M$ enable)”
  is not supported by the exact 18A8395 binary: XNU parses it into `e3ac8..e3ad0` with
  no consumer, and the actual `+0x780` writer is AppleT8010MemCacheController.
- Lane 6 summarized the handler as having one IODAP-ignored branch; exact 18A8395 has
  two non-fatal paths (logged `+0x728&0xff==0x88`, and silent counter path for
  `+0x728&0xff<=1` with MCCAFERRLOG1/status/address conditions). Neither changes
  transaction admission.
- Live AOP event-5 contents and `+0x4a4/+0x4c8` semantics are unmeasured [U]; static
  iBoot code proves only what would be queued, not what is live in AOP SRAM.
- `+0x700/+0x72c` bit semantics and persistence across sleep are from code only, not
  measured; they do not touch RoRgn control.
- No numerical success probability is assigned; none of these negatives changes the
  existing measured KTRR/AMCC constraints.

No new device test is recommended by this lane. If any future work needs to resolve
an unknown, the smallest read-only check is a static/live dump of AOP event-5 command
destinations plus current AMCC/MCC register values, but that cannot by itself create
a policy bypass.

## Result for orchestrator

Lane 01: **0 candidates.** Exact D101 iBoot and 18A8395 XNU show only one AMCC RoRgn
control set (`ctrr-a` at `0x200000000` base, one aperture/one plane/14-bit pages:
`lower 0x7e4`, `upper 0x7e8`, `lock 0x7ec=1`); enable/write-disable and ctrr-b/c/ioa
do not exist on this target. XNU lockdown writes only the lock; iBoot writes only
lower/upper (with readback) and separately locks a hidden SEP `tz0` block. Other
AMCC-block writes are error-interrupt/config (`+0x700/+0x72c/+0x708`), MCC cache/perf
registers (`+0x780` etc.), or fixed legitimate AOP event-5 commands; none yields an
accepted protected-DRAM write or a Linux-MMU-on execution path. Cache-status is parsed
but unused by XNU lockdown (correction to older assumption).
