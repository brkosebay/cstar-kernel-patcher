# A10 reconfiguration-engine ownership and input audit — 2026-12-23

Lane 06. Target: iPhone9,3 / D101AP / T8010, iOS 14.1 18A8395.
Scope: exact A10 hardware reconfiguration-engine ownership, pointer/base
registers, script fetch/decode/read-poll semantics, sequence selection, control
locks, wake ordering and legitimate runtime interfaces. No phone, source edits,
builds, new services or nested agents. All binary work is read-only through the
existing shared Ghidra servers.

## Artifact identity checked

- iBoot `iBoot.d10.RELEASE.im4p.dec`, SHA-256
  `cffb13287da7c89acfed841e0354176ddb7ef606a1aa555e3908840200f9f471`,
  string `iBoot-6723.11.41` at Ghidra offset `0x63563`. Ghidra `:8777`
  (`build/ghidra-iphone7-iboot18raw`): raw image, image base `0`, min `0`,
  max `0x7dd7f`, 515456 bytes, 2815 functions. Addresses below are Ghidra raw
  offsets; Apple's `0x1800b0000`-based VAs in header pointers are offset plus
  `0x1800b0000`.
- Kernel `kernelcache.release.iPhone9,1_3`, SHA-256
  `ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419`,
  Ghidra `:8784`, image base `0xfffffff00564c000`.
- Local source: `third_party/pongoOS/src/boot/patches.S` and
  `src/drivers/recfg/recfg_soc.c`, `recfg.c`, `recfg.h` (PongoOS source, not
  silicon measurement); Linux `build/orchard-linux-sparse/drivers/soc/apple/aop.c`;
  `docs/iphone7/aop-boot-re.md` (19H422 kernel/15.8.8 iBoot provenance where
  used); `build/kc/iphone7/dt/d101.json` and `build/adt-dl-t8010/d101.txt`.
- Live receipts: mode-1 inventory `179711786873686` and mode-57/58/59/60
  receipts recorded in `docs/kpp/A10-WARM-JUMP-LEDGER.md` lines 179,
  1113–1271.

Marks: **[B]** exact 18A8395 binary (Ghidra, address given); **[S]** local
source; **[M]** device measurement in the ledger/receipt; **[I]** inference;
**[U]** unknown/not in these artifacts.

## Result in one paragraph

The exact iBoot constructs and locks the complete eight-entry reconfiguration
table and sequences before XNU. There is no runtime path in iBoot, the exact
14.1 kernel strings/functions inspected, or the Linux AOP driver that changes
the active boot type, sequence selection, command bytes or lock state. Runtime
edits of event-7 data and of `LOCK_SET`/`LOCK_RANGE` are already measured
closed **[M]**. `AOP_CFG_TABLE` is not an open bypass: PongoOS explicitly states
that on pre-A11/T2 `AOP_SRAM_LOCK_SET` also locks `AOP_CFG_TABLE` **[S]** (not
independently write-probed on this A10, so treated as locked, not as an open
route). Boot-mode 5 is traced to iBoot's diagnostic/diag boot path and sets a
fixed `0x820800000` IORVBAR literal; it is a boot-time selector, not a runtime
selector, and requires an iBoot-loaded signed image. The bounded negative is:
**no demonstrated unprotected runtime input controls command address/value,
sequence selection, or CPU reset address.** One conditional, unproven base
register hypothesis remains (Section 7); it rests on two unverified hardware
assumptions and is not promoted.

## 1. Exact 18A8395 iBoot reconfiguration engine construction

All addresses are raw Ghidra `:8777` offsets.

### 1.1 Boot-type dispatch and call sites

`FUN_0001770c` (`0x1770c`) is the Darwin/boot prep dispatcher. It accepts boot
types 0, 2, 3, 5 and 8; type 4 and values above 8 panic; other values go to
the default error path **[B]**.

- Type 3 (`bootx`/Darwin normal path, `0x17764`–`0x177f0`):
  - `0x177c4` calls `FUN_00006f60((_DAT_00091300 & ~0xfff))`; `FUN_00006f60`
    writes the reset vector with bit 0 set to both IORVBARs
    (`0x202050000`, `0x202150000`) and verifies the readback, `0xfffffff`
    mask.
  - `0x177c8` calls `FUN_000189cc` (early platform setup).
  - `0x177d0` calls `FUN_0000b010(3)` — reconfiguration-table init.
  - `0x177d8` calls `FUN_00018b50(3)` — sequence insertion/build.
  - `0x177e0` calls thunk `0x52468` to `FUN_0000b320(3)` — reconfiguration
    lock.
- Type 5 (diagnostic boot path, `0x1782c`–`0x1784c`):
  - calls `FUN_000189cc`, then `FUN_0000b010(5)`, `FUN_00018b50(5)`,
    `FUN_0000b320(5)` (same three reconfiguration stages), then
    `FUN_000175d4` and `FUN_000015bc`.
- Types 0, 2 and 8 do not build/lock the reconfiguration table **[B]**.
- Type 10 is accepted by `FUN_0000b010`/`FUN_0000b320` internally but has no
  call site in this image (xrefs to `0x0b010` are only `0x177d0` and
  `0x17834`; `0x0b320` only through thunk `0x52468` at those type 3/5
  calls) **[B]**.

### 1.2 Table, sequence pointers and base arithmetic

`FUN_0000b010` (`0xb010`) is the table init **[B]**:

- `0x18768` initialises eight sequence addresses and eight sizes. Exact
  pointers/sizes:

  | event | sequence PA | size |
  | --- | --- | --- |
  | 0 | `0x210edc500` | `0x200` |
  | 1 | `0x210edc700` | `0x600` |
  | 2 | `0x210ed8100` | `0x200` |
  | 3 | `0x210ed8300` | `0x100` |
  | 4 | `0x210ed8400` | `0x100` |
  | 5 | `0x210ed8500` | `0x4000` |
  | 6 | `0x210edcd00` | `0x800` |
  | 7 | `0x210edd500` | `0x2a00` |

  `FUN_00018768` also stores `0x210ed8000` as the table address and writes the
  table entries as 32-bit `sequence_PA >> 4` values at `0x210ed8000`..`0x210ed801c`
  (`0xb0bc`–`0xb118`) **[B]**.
- `FUN_0000b164` looks up memory-region IDs `0x1f`/`0x24`/`0x1d` and returns
  the lower base; for this device the region base used by the arithmetic is
  `0x210e00000` (the AOP-SRAM region; confirmed by the live table/lock
  geometry and by `docs/iphone7/aop-boot-re.md` for the D101 layout)
  **[B]/[M]/[I]**.
- `FUN_0000b010` writes the 32-bit table offset register at PA
  `0x210000100` (`AOP_CFG_TABLE`) as
  `(0x10ed8000 - base) & 0x1fff80`; with base `0x210e00000` this is
  `0xd8000` **[B]** (arithmetic verified; live mode-1 receipt derives table
  `0x210ed8000` **[M]**).
- Type 10 would use table offset 0 and base `0x210ed8000`, but is unreachable
  in this image **[B]**.

Live mode-1 receipt (`179711786873686`) confirms the resulting layout:
`table=0x210ed8000`, `lock-set=1`,
`range=[0x210ed8000,0x210edff00)`, sequence 7 at
`0x210edd500..0x210edfd20`, 643 commands **[M]**.

### 1.3 Sequence insertion and event selection

`FUN_00018b50` (`0x18b50`) sets bit 0 of `0x210000124`
(`_DAT_210000124 |= 1`) and registers the `"AOP Global"` object, then calls
`FUN_00018c5c` for event indices 0, 1, 2, 4, 5, 6 and 7; it does **not**
call the builder for event 3 **[B]**.

`FUN_00018c5c` (`0x18c5c`) emits a 32-bit write to `0x2102b8028` (marker bits
derived from event index/phase), appends static blobs and dynamic pieces, emits
the closing marker, and calls `FUN_0000b1ec` to finalise the event buffer. The
exact marker register's architectural meaning is not identified in iBoot/kernel
strings (`0x102b8020` is the watchdog panic-save word in the D101 ADT; the
adjacent `+8` word is [U]).
Event names/ordering are documented by PongoOS:
`[0] AWAKE_AOP_DDR_PRE`, `[1] AWAKE_AOP_DDR_POST`,
`[2] AOP_DDR_S2R_AOP_PRE`, `[3] AOP_DDR_S2R_AOP_POST`,
`[4] S2R_AOP_AOP_DDR_PRE`, `[5] S2R_AOP_AOP_DDR_POST`,
`[6] AOP_DDR_AWAKE_PRE`, `[7] AOP_DDR_AWAKE_POST` **[S]**. The actual
selection is a hardware/lifecycle event index; iBoot has no runtime selector
register write for it. Event-7 reuse on real system sleep/wake is the measured
IORVBAR path **[M]**. Event 7's builder is `FUN_00018dd8`; event 5's is
`FUN_00018d10`; event 0's phase callback branches to `0x2467c`; events 1, 2, 4,
6 have null dynamic callbacks in this image **[B]**.

Event 3's pointer is present in the table and lies inside the locked range, but
its bytes are uninitialised SRAM content (mode-1 receipt shows random bytes and
parser rejection) **[M]**. It is not a controllable input.

### 1.4 Lock registers and exact locked span

`FUN_0000b320` (`0xb320`) is the lock function **[B]**:

1. For boot types 3/5 it computes `base = FUN_0000b164()`; for the
   unreachable type 10 it uses `0x210ed8000`.
2. It writes `AOP_SRAM_LOCK_RANGE` at `0x21000011c` with start/end fields:
   `low = ((0xd8000 - base) >> 6) & 0x7fff`,
   `high = ((0x37fbfc00 - (base << 10)) & 0x7fff0000) | low`.
   For `base=0x210e00000` this is exactly `0x37fb3600`.
3. It writes `AOP_SRAM_LOCK_SET` at `0x210000120` = 1, executes DSB, reads back,
   and panics unless the value is 1.

Measured values: `LOCK_SET = 1` three reads around a clear attempt
(`1/1/1`); `LOCK_RANGE = 0x37fb3600` three reads around a change attempt
(`0x37fb3600/0x37fb3600/0x37fb3600`) **[M]**. The lock span
`[0x210ed8000,0x210edff00)` covers the table and all eight sequence slots,
including the unused event-3 slot.

`third_party/pongoOS/src/boot/patches.S:354-363` explicitly states that
pre-A11/T2 `AOP_SRAM_LOCK_SET` locks both `AOP_SRAM_LOCK_RANGE` and
`AOP_CFG_TABLE`; `AOP_CFG_LOCK` exists only on T2/A11+ (Pongo `recfg_soc.c`
has `.aop_cfg_lock = NULL` for A10) **[S]**. Therefore the 32-bit table offset
`0x210000100` is treated as locked by the same one-way latch. It has not been
independently write-probed on this A10; per the lane brief, that absence is
not a bypass. No separate `AOP_CFG_LOCK` test exists on A10.

### 1.5 Command encoding, fetch/decode and read-poll semantics

The sequence bytecode format is documented in Pongo `recfg.h`/`recfg.c` and
matches the exact iBoot emitters (`FUN_0000aa20`/`0xab60` writes,
`FUN_0000acac` reads; wrappers `0x190ac`=write64, `0x19090`=write32,
`0x19098`=read64-compare, `0x1905c`=read32-poll, `0x19044`=marker write)
**[S]/[B]**:

- Header word: bits `[1:0]` command. `0` = meta (`meta[5:2]`: 0 = end,
  1 = delay); `1` = write32; `2` = read32/64; `3` = write64.
- Address is 36-bit physical: write/read base `[31:6] << 10` plus offset
  byte(s) times 4, 4-byte aligned. Writes carry 1–16 offsets packed into 4
  offset words, all within the same 1 KiB block, followed by 32- or 64-bit
  values; 64-bit values must be 8-byte aligned in live memory (an alignment
  pad appears as `0xdeadbeef` in extracted data) **[S]**.
- Reads carry `large` bit, offset, retry bit, retry count and mask/data words.
  Exact iBoot read builders set retry=1 and count `0xff` for status polls, or
  count 1 for the IORVBAR readback compare **[B]**.
- Sequence fetch is by the 32-bit table entry `<< 4` (36-bit PA); the engine
  fetches the selected event's command stream from that physical address.
  The command stream contains no branch, indirect jump, indirect address load
  or read-result-to-write-data path. A read-poll's result can at most control
  wait completion/retry/timeout; it is never stored as a command address or
  later write value. The exact hardware timeout/abort action on a failed poll
  is not in iBoot and is **[U]**.

Read-poll examples in the exact iBoot streams: `0x1905c` emits
`mask=0xf0, data=0xf0, retry=1, recnt=0xff` at PMGR power-gate registers;
`0x24ed0` emits a 32-bit read at PMGR device registers with
`mask=0x40000000, data=0, retry=1, recnt=0xff`; writes set `0xf`/values then
poll for the state transition. Changing a polled status register externally
can only affect timing/abort, not a command address, value or selection.

Build-time capture is distinct from runtime script input: phase 0 of event 7
calls `FUN_0001a900(0x210e00008)`, which reads words from AOP SRAM at build
time and emits only fixed-address AMCC/DDR-PHY writes whose *data* fields
include bits of that SRAM **[B]**. Event 5 `FUN_00018d10` similarly calls
`FUN_0001a8b8(0x210e00000)` and emits writes to fixed AMCC registers; for
boot type 5 it skips the later lock-related commands **[B]**. These are
captured into locked SRAM during iBoot; they are not runtime reads by the
engine, and the generated destination addresses are constants, not data.

## 2. Event 7 IORVBAR writes, readback compare and boot-mode 5

`FUN_00018dd8` (`0x18dd8`) is the event-7 dynamic builder **[B]**:

- Phase 0 (`w2==0`): appends blob `0x6db48` length `0xcf`, calls
  `FUN_0001a900(0x210e00008)`, appends blob `0x6de84` length `0x79`.
- Phase 1 (`w2==1`): builds PMGR/clock/power wake commands (including
  `0x20e080110/160/168/170/1e8` write/poll sequences, `0x20e0b8000/24`,
  etc.), then:
  - If `boot_type != 5` (`0x18fc0`): loads kernel physical base
    `_DAT_00091300`, forms `v = (_DAT_00091300 & ~0xfff) | 1`, emits a
    **write64** command to `0x202050000` and `0x202150000` via
    `0x190ac -> 0xaa20` (`FUN_0000aa20` option 1), then after each write
    emits a **read64 compare** via `0x19098` (`mask=0x0000ffffffffffff`,
    data=`v`, retry=1, recnt=1). The live mode-1 receipt reads
    `0x202050000 <- 0x210edeff0 = 0x8037b0001` and
    `0x202150000 <- 0x210edf018 = 0x8037b0001` **[M]**; this equals the
    kernel reset vector PA `0x8037b0000` plus lock bit.
  - If `boot_type == 5` (`0x18f7c`–`0x18fa4`): emits **write64** commands to
    both IORVBARs with the fixed literal `0x820800000` (`0x18f88`/`0x18f9c`)
    and **no readback compare**.
  - Then calls `FUN_000249dc` (PMGR/DDR/AMCC snapshot-and-wake builder; emits
    fixed register writes with values sampled from live MMIO at iBoot build
    time, plus `FUN_00024db4(0x3b,0x41)` PMGR device snapshot/clear-busy
    polls) **[B]**.
- Phase 2 (`w2==2`) only emits the boundary marker path (`0x19044`); phase 3
  is ignored.

### 2.1 Boot-mode 5 is the diagnostic/diag path, not a runtime selector

The chain in the exact image is **[B]**:

- `FUN_000019f0` (`0x19f0`) calls `FUN_0000181c(0x64696167)` (`'diag'`
  in the byte-order used by this image's fourcc table) and then
  `FUN_000018d4(0x64696167, "diags-path")`.
- `FUN_0000181c` (`0x181c`) loads through `FUN_0002891c` at `0x800800000`
  (size `0x20000000`) and calls `FUN_00002838(..., 0x800000)`.
- `FUN_000018d4` (`0x18d4`) resolves `"diags-path"`/`"/boot"` via
  `FUN_000285b8(0x820800000, 0x1e000000, ...)` and calls
  `FUN_00002838('diag', 0, 0x20800000)`.
- `FUN_00002838` calls `FUN_000026f0`, which looks up the fourcc in the
  table at `0x69060`; entries with the `'diag'` (`0x64696167`) and
  `0x616c6d6f` IDs map to boot type **5**, then calls `FUN_000024f6c` →
  `FUN_00001770c(5)`.
- `FUN_0000181c`/`FUN_000018d4` load signed iBoot images/objects and the
  boot path requires signature verification (`0x285b8`/`0x2891c`); no crypto
  bypass is in scope. The selector is consumed in iBoot before the table is
  built; no register or runtime interface changes a live boot type.
- Therefore boot-mode 5 changes the locked event-7 literal to
  `0x820800000`, but it is only reachable by a new iBoot diagnostic/diag
  boot, not by a running compromised iOS session. It does not provide a
  retained attacker stage, does not preserve an attacker bootargs handoff and
  cannot be used without replacing the signed diag payload. It is explicitly
  not promoted as a candidate. The fixed `0x820800000` target is nonetheless
  evidence that the engine accepts a write64 IORVBAR command without a
  readback compare.

## 3. Wake ordering and CPU release

From the exact builder and live receipts **[B]/[M]**:

- iBoot builds event 7 only; the hardware lifecycle event triggers it on
  system sleep/wake. Pongo's `recfg_soc_lock` and the live range show the
  sequence and table are locked before XNU starts.
- Event-7 sequence order is: marker writes → DDR/AMCC/PHY replay (phase 0,
  including build-time sampled data) → PMGR power-gate writes/read-polls and
  static PMGR/AMCC blobs → IORVBAR write64 plus read64 compare (type 3) →
  `FUN_000249dc` PMGR/AMCC wake restore/snapshot writes → final marker.
- The earliest retained AOP/PMP dispatch after real sleep read IORVBAR
  `0x033e8001` (lock=1), already after event 7's write **[M]**; the event-7
  callback is not an unlocked IORVBAR window.
- The earlier swarm2 statement that event 7 contains PMGR CPU-start writes
  (`0x20e0d4004 ← 1<<0`, `0x20e0d4008 ← 1<<0`) was inferred from m1n1
  `smp.c`, and that report itself records in §11 item 4 that the 643-command
  list was not published so the presence is inferred. The exact event-7
  builder/static blobs inspected here do not show immediate writes to
  `0x20e0d4004/8`; the runtime PMGR pointer table used by `FUN_00024db4` is
  initialised in iBoot RAM and not fully decodable statically from the raw
  image, so the exact CPU-release owner remains **[U]**. This does not create
  an address input: the PMGR CPU-start controller has no address field; a
  released core always fetches the current IORVBAR. Releasing early/late
  cannot redirect it, and a core reset runs Apple's reset vector which locks
  KTRR before any XNU continuation.

## 4. Runtime interfaces and AOP execution vs engine ownership

- Exact 14.1 kernel strings include `AppleA7IOP`, `AppleA7IOPV2`,
  `virtual void AppleA7IOPV2::_mapFirmware(uint64_t, IOMemoryDescriptor *)`,
  `AppleA7IOP::startCPUWithOptions` and the `"CPU already running"` warning
  (`:8784` cstrings at `0xfffffff0056fcbd8`, `0xfffffff0056fd998`,
  `0xfffffff0056fdab7`, `0xfffffff0056fced8`, `0xfffffff0056fcf40`).
  The 19H422 kernel read in `docs/iphone7/aop-boot-re.md` and the T8010
  Linux driver show these are AOP firmware-load/mailbox/CPU-run interfaces:
  the AKF block at `0x210800000` is programmed with firmware PA/size/IOVA
  when an OS starts the AOP; the Linux driver's `sram_window` is S8000-only
  and T8010 uses `.nonce=true` with no such write; CPU run is `AKF+0x44`
  bit 4 and auto-boot is the control block at `0x210000500` **[B]/[S]**.
  None of these interfaces touches `0x210000100/11c/120` or the sequence
  data.
- Exact 14.1 kernel strings also expose
  `AppleT8010PMGR::readAOPGlobalReg(UInt32)` and
  `writeAOPGlobalReg(UInt32, UInt32)` with an assertion bounds check against
  `AOP_GLOBAL_AP_CONTROLS_OFFSET` +
  `getReMapSize(kRegMapAOPGlobalAPControls)` (`:8784` strings at
  `0xfffffff005bca05d`, `0xfffffff005bca08d`, `0xfffffff005bca10a`;
  the older A9 note `docs/power/ds-idle-sleep.md:359-360` says
  `AOP_GLOBAL_AP_CONTROLS (+0x1000)` and that concrete offsets were not
  recovered). No static caller/offset was recovered here that reaches the
  reconfig table/locks; it is a PMGR-side AOP control window, not the
  reconfiguration engine, and remains an implementation unknown for offsets.
- AOP code execution is real and measured (bounded retained AOP hook across
  real type-7 sleep, **[M]**), but it is not ownership of the hardware
  reconfiguration engine. Ordinary AOP requester different-value writes to
  locked SRAM are rejected (`PMP` status `0x13`; AOP same test rejected)
  **[M]**. AOP execution therefore does not provide a shortcut to write the
  locked sequence/table or locks.
- `pmgr-reconfig-events` is a string in the exact kernelcache
  (`0xfffffff00595789e`) but no D101 ADT property of that name was found;
  its use is **[U]** and it is not a demonstrated runtime input.

## 5. Authority audit: can an unprotected input change the engine?

| Input/channel | Evidence | Status |
| --- | --- | --- |
| Event-7 data words in locked SRAM (`0x210edeff0`, `0x210edf018`, etc.) | mode 57 store ignored; lock-range sticky **[M]** | **CLOSED** |
| `AOP_SRAM_LOCK_SET` (`0x210000120`) | `1/1/1` around store **[M]** | **CLOSED** |
| `AOP_SRAM_LOCK_RANGE` (`0x21000011c`) | `0x37fb3600` unchanged around store **[M]** | **CLOSED** |
| `AOP_CFG_TABLE` pointer (`0x210000100`) | Pongo states LOCK_SET also locks it pre-A11/T2 **[S]**; not independently write-probed **[U]** | **Treated locked; not a bypass** |
| Table/sequence selection by boot type | built and locked in iBoot; only boot type 3/5 build reconfig; type 10 unreachable; boot 5 requires new iBoot diag boot **[B]** | **No runtime selector** |
| Command address/value from read-poll data | command stream has no branch/indirect path; reads only control wait/retry; exact hardware timeout action **[U]** | **No address/value input** |
| CPU release / PMGR CPU-start | no address field; IORVBAR is the address; IORVBAR locked **[B]/[S]/[M]** | **No address control** |
| AOP driver/AKF runtime interface (`0x210800044`, `0x210000500`, `AKF+0x08..0x38`) | starts/stops AOP or mailbox; no reconfig write; exact T8010 driver does not write AKF remap **[S]/[B]** | **No engine command control** |
| AOP `read/writeAOPGlobalReg` PMGR interface | bounds-checked PMGR-side AOP controls; concrete offsets/callers **[U]**; no reconfig register evidence | **Not a demonstrated input** |

## 6. Contradictions and uncertainty made explicit

1. **CPU-release writer.** `swarm2-sio-sleep-reset` §3 T9 names the
   AOP/reconfig script as writing PMGR CPU-start `0x20e0d4004/8`, but §11 item
   4 admits the 643-command stream was not published and the write was
   inferred from m1n1 `smp.c`. The exact iBoot event-7 builder/static blobs
   inspected here do not show those immediate writes; the PMGR pointer table
   is runtime-initialised. Keep CPU-release ownership **[U]**; independent of
   this, no unprotected input changes the fetch address because CPU start has
   no address field.
2. **`AOP_CFG_TABLE` lock evidence is source-level, not a direct A10 write
   probe.** PongoOS `patches.S` explicitly states the pre-A11/T2 coupling;
   live measurement covers `LOCK_SET` and `LOCK_RANGE` only. Treating it as
   locked is required by the source and the lane brief, not a measured
   exception.
3. **`AOP_SRAM_BASE` name vs AKF remap.** Pongo calls `0x210800008`
   `AOP_SRAM_BASE` and computes `table_pa = 0x200000000 + value + table_offset`
   **[S]**; Linux/iOS call the same field `REMAP_PA_LO` for the AOP CPU's
   firmware window. iBoot's own build computes the table offset from the
   memory-region base returned by `FUN_0000b164`, never from `0x210800008`
   **[B]**. Whether the hardware engine actually consumes the wrapper field
   is **[U]**.
4. **Event 3** is present in the table and locked range but never built;
   live contents are random/uninitialised **[M]**. Its hardware trigger
   mapping and any consequence of running it are **[U]**; it is not
   attacker-controlled.
5. **`0x210000124` and `0x2102b8028`** are written by iBoot (bit 0 / event
   marker bits) but their hardware semantics and runtime write effects are
   **[U]**. No evidence connects either to sequence selection or address
   generation.
6. **`pmgr-reconfig-events`** exists as a kernel string but is absent from
   the D101 ADT check; its consumer/values are **[U]**.

## 7. Candidates

### Candidate 1 (conditional, unproven; not promoted): `AOP_SRAM_BASE` base repoint to a fake config table

**New missing edge.** The only distinct unprotected register that could
influence the engine's SRAM base is the 32-bit AOP-wrapper field at
`0x210800008` (`AOP_SRAM_BASE`, also named `REMAP_PA_LO`). If (a) the
reconfiguration engine computes its table fetch as
`0x200000000 + field + (AOP_CFG_TABLE & 0x1fff80)` and (b) the AP/attacker can
write that field at runtime without lock semantics, then repointing the field
would move the table fetch away from the locked `0x210ed8000` table without
altering any locked data or lock register. The locked `AOP_CFG_TABLE` offset
(`0xd8000`) stays unchanged.

**Available primitives / complete chain if both assumptions hold.**

1. Compromised iOS with Trigon/libkrw stages a retained m1n1 image, a small
   entry trampoline that sets the boot-arguments pointer and a retained
   `boot_args`/DTB record in ordinary DRAM.
2. Read the locked 643-command event-7 sequence using the already-proven
   read capability (SmartIO read of locked SRAM is proven **[M]**),
   copy it to retained DRAM, patch the two IORVBAR write data values to
   `trampoline_PA | 1`, and patch (or omit) the two read64 compare data/mask
   records to the same value. The exact boot-mode-5 builder shows write64
   IORVBAR without a readback compare is syntactically valid; a patched copy
   can preserve the original readback compare with matching data.
3. Place a 32-byte fake table at an AP-writable, non-locked address in the
   `0x2` peripheral aperture (for example an unused AOP-SRAM cave below
   `0x210ed8000`, outside the measured lock range) with entry 7 =
   patched-copy PA `>> 4` and the other entries preserved; the table must not
   corrupt live AOP firmware or stacks.
4. Write `0x210800008` low 32 bits to a value that makes
   `0x200000000 + value + 0xd8000` equal the fake-table PA. No locked table,
   sequence or lock register is written.
5. Enter normal type-7 sleep/wake through the existing iOS path. The
   hardware event-7 engine must select entry 7, fetch the fake table from the
   rebased address, run the patched event-7 copy (preserving PMGR/DDR wake
   ordering) and write IORVBAR with the staged trampoline address.
6. CPU0 normal wake release fetches IORVBAR directly into the retained
   trampoline/m1n1; the XNU reset vector never executes, so CPU0 never writes
   its KTRR lock registers. Pass the retained bootargs in `x0`; keep CPU1
   parked (or route it to a park loop) and boot Linux with MMU on on CPU0,
   using the retained stage and avoiding any reset through Apple's reset
   vector. KTRR-on-CPU0 remains unlocked because the normal reset vector's
   lock write is bypassed, not because locked data was changed.

**Why existing negatives do not already falsify it.** Measured negatives
target event-7 SRAM data, `LOCK_SET`, `LOCK_RANGE`, AOP/PMP/SmartIO requester
writes to those locked locations, IORVBAR lock timing and table-pointer lock
source. Candidate 1 targets a different register outside the locked SRAM
range and leaves all locked data and locks untouched. It also does not use
AOP code execution as engine ownership.

**Strongest objection / explicit falsifiers.**

- Exact iBoot never reads or writes `0x210800008` when building the table; it
  computes the offset against the memory-map region base (`0x210e00000`) and
  uses hard-coded physical table/sequence addresses. The engine may use a
  fixed/latched SRAM base, making the field write irrelevant.
- The same field is the AOP CPU's `REMAP_PA_LO`; changing it likely redirects
  or breaks AOP CPU instruction/data translation before or during wake,
  possibly hanging the wake path before event 7 completes. No write admission
  to `0x210800008`, no lock status, and no AOP-survival evidence exist.
- Even if the engine uses it, no fake-table location in the `0x2` aperture is
  proven non-destructive and writable at runtime; AOP SRAM below the lock
  range is used by live AOP firmware and the runtime write path from
  compromised iOS was not measured here.
- If the field is ignored, masked, latched at reset, or the engine base is
  fixed, event 7 still fetches the original locked table and writes the
  original IORVBAR value. That immediately falsifies Candidate 1.

**Smallest decisive test specification (no code/device action here).** On a
disposable tethered boot with AOP traffic quiesced and a retained independent
observer, first establish whether `0x210800008` accepts a changed write and
whether AOP remains executable/readable. Then stage a fake table whose entry 7
is a benign sentinel sequence (single write to a retained DRAM word/end) at an
AOP-SRAM cave, rebase the field by the exact delta to that table, and perform
one system sleep/wake with CPU0 held by a pre-armed halt/reset catch. Pass =
the sentinel is written by the reconfiguration engine (or a bus trace shows
table fetch from the fake table); fail = original event 7 writes the original
IORVBAR, the field write is ignored, or AOP/wake does not survive. Any pass
must then be extended to the patched event-7 copy and IORVBAR readback compare
before promotion. Risk: changing the shared remap field may kill AOP/wake; do
not run on a nontethered setup.

**Implementation unknowns.** Whether the engine consumes `0x210800008`;
write/readback permission and any write-once/latch behavior; whether AOP CPU
uses the field live during wake; safe AP-writable non-locked table location in
the `0x2` aperture; exact PMGR CPU-release owner/timing (Section 3); whether
CPU1 can be parked cleanly before Linux; full `boot_args`/DTB staging for
m1n1 on this route.

No other candidate is proposed: table-pointer rewrite, sequence rewrite,
lock-control rewrite, boot-mode-5, event-3, AOP code execution, PMGR CPU-start
release and read-poll manipulation each fail the input/authority audit above.

## 8. Short result for orchestrator

Bounded negative for a demonstrated unprotected runtime input to the A10
reconfiguration engine. Exact iBoot `:8777` shows a complete pre-XNU build:
boot type 3/5 selects `FUN_0000b010` table init (`AOP_CFG_TABLE` offset
`0xd8000`, table at `0x210ed8000`), `FUN_00018b50` builds events
0,1,2,4,5,6,7 (event 3 unbuilt), and `FUN_0000b320` writes the sticky
`0x37fb3600` range and `LOCK_SET=1`; live receipts match. Event 7 type 3
writes both IORVBARs and issues read64 compare; boot-mode 5 is iBoot's
`diag` path (`FUN_000019f0` → `0x18d4`/`0x181c` → fourcc table `0x69060`)
with fixed `0x820800000`, not a runtime selector. `LOCK_SET` also locks
`AOP_CFG_TABLE` per Pongo; not an open bypass. AOP execution is separate from
engine ownership. One unpromoted conditional candidate remains: repoint
`AOP_SRAM_BASE`/`REMAP_PA_LO` at `0x210800008` to a fake table in the `0x2`
aperture; it requires unproven engine-base consumption and writable
non-destructive AOP-SRAM staging, and its strongest objection is that the
field is the AOP CPU remap, so changing it may break AOP/wake and the engine
may use a fixed/latched base.
