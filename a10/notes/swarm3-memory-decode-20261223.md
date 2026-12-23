# Lane 11 — Downstream DRAM decode, cache status and controller ordering on D101 / 18A8395

Date: 2026-12-23. Research only: no phone, source edits, builds, or device actions.
Target: iPhone9,3 / D101AP / T8010 / iOS 14.1 18A8395.

Evidence labels: **[B]** exact 18A8395 kernelcache read in shared Ghidra `:8784`;
**[Bi]** exact 18A8395 iBoot read in shared Ghidra `:8777`; **[M]** existing
measured receipt in `docs/kpp/A10-WARM-JUMP-LEDGER.md`; **[S]** supporting source
or public comparison (different version/SoC unless stated); **[I]** inference;
**[U]** unknown.

Artifacts verified:

- Kernelcache `build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`,
  SHA-256 `ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419`.
- iBoot `build/firmware/iphone7/iboot-18A8395/18A8395__iPhone9,3/Firmware/all_flash/iBoot.d10.RELEASE.im4p.dec`,
  SHA-256 `cffb13287da7c89acfed841e0354176ddb7ef606a1aa555e3908840200f9f471`, raw base 0.
- Device tree `build/adt-dl-t8010/d101.txt` and
  `build/kc/iphone7/dt/d101.json`; local Linux tree `build/orchard-linux-sparse`;
  local m1n1 trees `build/third_party/orchard-m1n1` and `build/m1n1-armv7-a6`.
- Supporting lane 01 work: `docs/kpp/research/swarm3-amcc-policy-20261223.md`.

## 0. Result

**0 complete chains.** On the exact 18A8395 pair and the local Linux/m1n1 trees,
**no concrete mutable downstream control is shown to change the physical DRAM
backing of the AMCC-protected range after the locked address classification.**
Yes, cache-policy and timing/configuration registers are mutable while the AMCC
lock is set; no, there is no evidence that any of them is an address-decoding
remap, a non-injective alias, or a backing selector that can make an ordinary
physical address land in the protected cells while also permitting sustained
Linux instruction fetch with the MMU on.

The closest residual hypothesis (H-DECODE below) is an **unpromoted register
semantics question**, not a chain: exact T8010 code contains a handful of
writable AMCC/AMCX control fields whose bit meanings are not established by any
local exact binary or public T8010 register documentation. Missing evidence is
the exact 18A8395 LLB/DRAM-init image and T8010 MCC/AMCX field definitions.
Without an identified address-bearing field, further arbitrary register/PA
experiments are unjustified.

## 1. Exact T8010 memory-path geometry

The `arm-io` range maps child address 0 to physical `0x200000000` (size
`0x100000000`). Therefore the D101 device-tree resources are **[D]/[S]**:

- `/arm-io/mcc` reg[0], child `0x0` size `0x300000`:
  - `0x200000000..0x2001fffff` — 2 MiB AMCC block (lock-regs aperture size
    `0x200000`, lane 01);
  - `0x200200000..0x2002fffff` — 1 MiB block named `AMCX` by the
    `/arm-io/error-handler` node, used by `AppleT8010MemCacheController` as four
    `0x40000`-stride channel blocks (`dcs_num_channels = 4`).
- `/arm-io/mcc` reg[1], child `0xe0b4000` size `0x1000` -> physical
  `0x20e0b4000` (inside the PMGR/SoC register window; not an AMCC policy block).
- `/arm-io/error-handler`: AMCC at `0x200000000` (size `0x1000`), AMCX at
  `0x200200000` (size `0x100000`).
- `/chosen/lock-regs/amcc`: one aperture/one plane at `0x200000000`; only
  `ctrr-a` is exported (`lower 0x7e4`, `upper 0x7e8`, `lock 0x7ec`). The hidden
  `tz0` policy block is at `+0x480/+0x484/+0x490` (lane 01).

`mcc` DT properties read by `AppleT8010MemCacheController::start` **[B]**:

- `config-data`: 200 bytes = five 40-byte records. Word 0 is `0x10` or `0x8`;
  word 1 is `1`; the remaining fields are constant across the five records.
- `dramcfg-data`: 12 bytes = three little-endian u32 words:
  `0x00000033`, `0xfffe00ff`, `0x0947ffd9`.
- `dcs_num_channels = 4`, `perf-state-freqs` (`0x18c`/`0x318`), `dcs0-idle-perf-num = 7`,
  `perf-state-energy-consts`; the last fields feed only perf/IOReport paths [B].

## 2. Exact controller controls and lock ownership

### 2.1 `AppleT8010MemCacheController` (kernel MCC driver)

The start body is at `0xfffffff006d446f4..0xfffffff006d44db3` (not auto-defined
as a function in the shared project; decoded from Ghidra-read bytes; its string
xrefs are at `0xfffffff006d44894` / `...448ec`). It maps `mcc` reg[0] at object
`+0x110` **[B]**.

All exact AMCC/AMCX writes found in this driver:

| Function | Exact effect | Meaning / evidence |
|---|---|---|
| `FUN_6d4588c` (`_mccApplyTunables`) | `+0x4 |= 1`; `+0x8 |= 0x10000000`, and if chip-revision `+0xfc != 0` also `+0x8 |= 0x20000000`; `+0x20 |= 0x100` if revision != 0; `+0x780` clears bits 5..6, sets bits 4 and 7; `+0x798`; `+0x7d8`; `+0x804/+0x808/+0x80c`; `+0x4000..+0x3c000` slice words | Cache/timing tunables. `+0x4/+0x8/+0x20` semantics are **not documented** [B]/[U]. Chip-revision is a DT placeholder 0 in `d101.txt`; live value [U]. |
| `FUN_6d455ec` active/quiesce | Active: `+0x7c8 |= 0x1010`; `+0x780 |= 1`; writes `+0x798` from `config-data[0]` (low 5 bits) and bit 8 from record word 1; calls `FUN_6d4588c`; optional `+0x7a0..+0x7b0` only if record byte `+0x24` bit 2 is set (D101 records have it clear). Quiesce: `+0x798 &= ~0x1f`; spin until `+0x79c` bits `0x3e0` and `0x3e0000` clear; `+0x780 &= ~1` | Explicit M$ cache mode/drain ordering [B]. |
| `FUN_6d45a64` (`_mccSelectDynamicCacheMode`) | Requires mode < `*(u32*)(this+0x13c)` (config-data length/40 = 5); writes `+0x798` low 5 bits from record[0] and bit 8 from record[1], preserving other bits | Selects one of five cache configurations; not a decode register [B]. |
| `FUN_6d45ae8` (`_mccSelectDynamicDRAMCFGMode`) | Mode 0 restores the per-channel words captured at start from `+0x200428/+0x20042c/+0x2001ec + 0x40000*c`; mode 1 writes `dramcfg-data[0..2]` to those three words for all four channels | Per-channel DRAMCFG timing/mode data, not shown address-bearing [B] + family comparison below. |
| `FUN_6d45bc4`, `FUN_6d45c54` (dynamic power-gate mode) | Writes `+0x8` bit 29 (revision-gated) and AMCX channel `+0x200010 + 0x40000*c` bit 12; mode >=2 or `45c54` clears/polls/sets `+0x30000` bit 6 using `+0x788` bit 12 | Power-gating/clock-control path [B]. |
| `FUN_6d45c9c` (`_mccFlushRange` helper), `FUN_6d45d64` | For a 64-byte-aligned range with base < `0x400000000 - size` and size ≤ `0x400000000`: per 64 B, write `+0x78c = (off >> 6) | 0xc0000000` and wait for sign bit to clear; on invalid/unaligned range set `+0x780 |= 0x1000` | Cache flush/maintenance command keyed by address; cannot change which DRAM cells a PA reaches [B]. `FUN_6d45d64` is called through `FUN_6d471c0`; start saves the validated PRAM base/size fields used here. |
| `FUN_6d45da8`/`FUN_6d45e68`/`FUN_6d467c8` | Table-driven perf counters at `0x7a512d0` (19 × 0x50 entries), and IOReport state capture | Perf/IOReport only; table offsets target AMCC/AMCX counter and selector words, not a decode map [B]. |

`FUN_6d46f78` is the mode dispatcher: case 1 = cache mode, case 2/3 = power
gate, case 4 = perf-state update, case 5 = DRAMCFG mode **[B]**.

### 2.2 iBoot writes and boot ordering

Exact iBoot `FUN_0001770c` boot-type-3 (`prepare_and_jump` / `platform_bootprep`
role) does the following in order **[Bi]**:

1. `FUN_00018680` programs and locks the SEP-facing `tz0` block
   (`+0x480/+0x484`, lock `+0x490=1`) unless already handled;
2. `FUN_00052e0c(..., 0x1000, 0x100, 1)` writes/verifies `ctrr-a` lower/upper
   `+0x7e4/+0x7e8` (it does not write `+0x7ec`; XNU does);
3. `FUN_00018980(0x794)` sets **`*(u32 *)0x200000794 |= 1`** and the following
   readback checks bit 0 is set (panic code `0x8a3` otherwise). `FUN_00018980`
   constructs the address as `(arg & 0xffff0000ffffffff) | 0x200000000`.

Step 3 is a real exact-18A8395 iBoot controller write outside the lane-01
range/TZ0 summary and is easy to miss. Its hardware meaning is **[U]**: the
old ledger/experiments call it a memory-controller lock; PongoOS
`src/boot/jump_to_image.S` writes the same bit in its L3-SRAM-release path on
devices with EL3, while T7000/T8010-family drivers use nearby `+0x794`/`+0x798`
as cache configuration words [S]. It is **not** shown to alter DRAM decode or
backing, and it does not replace or soften the AMCC `+0x7ec` RoRgn lock.

No exact 18A8395 **LLB/iBSS DRAM initialization** image is present in the
workspace. The 18A8395 iBoot image is a later-stage image; its AMCC/AMCX
programming is the generic lock-regs descriptor applier above plus the
`0x794 |= 1` step below, with no decode/remap field. Thus any
address-decode/channel-hash setup done before iBoot is outside the exact
artifacts available here **[U]**. (The local `build/iphone7-ibss/iBSS.d10.19H422.dec`
is 19H422, not 18A8395, so it is supporting only.)

### 2.3 Exact local Linux and m1n1 controller code

- `build/third_party/orchard-m1n1/src/mcc.c` and
  `build/m1n1-armv7-a6/src/mcc.c`: `mcc_init()` has no `mcc,t8010` case. It
  prints unsupported and leaves `mcc_initialized == false`; therefore
  `mcc_enable_cache()` and `mcc_unmap_carveouts()` return `-1` without touching
  hardware. For supported descendants (T8103/T6000/T6030/T6031/T8122/T8132),
  the code only programs cache-way enable/status and reads/unmaps TZ carveouts;
  it has no address-decode/remap implementation **[S]**.
- `build/orchard-linux-sparse/drivers/soc/apple/mcc-t8020.c` is the only MCC
  driver in the Linux tree and matches only `apple,t8020-mcc`; it only sets
  cache ways. `arch/arm64/boot/dts/apple/t8010*.dts*` has no `mcc` memory
  controller node (only PMGR `ps_mcc`/`ps_dcs*` always-on power domains).
  Linux does not map or reprogram the T8010 AMCC/AMCX block **[S]**.
- Consequence: **m1n1 and Linux do not own or repair downstream decode, cache
  policy, timing, or backing selection on T8010.** They inherit whatever the
  boot chain left. If an attacker changed a decode register while XNU is
  running, nothing in m1n1/Linux would restore it; conversely, no Linux/m1n1
  code supplies a hidden remap path.

## 3. Is there an address decode/backing-selection control?

### 3.1 What exact code shows

The exact kernel MCC driver has no named or structured decode/remap operation.
Its register writes fall into four observable classes **[B]**:

1. M$ cache mode/status/way and flush controls: `+0x780`, `+0x78c`, `+0x798`,
   `+0x79c`, `+0x7a0..+0x7b0`, `+0x7c8`, `+0x7d8`, `+0x804..+0x80c`,
   `+0x4000..+0x3c000` slices;
2. per-channel power-gate controls: AMCX `+0x10` bit 12, AMCC `+0x8` bit 29,
   `+0x30000`/`+0x788` power handshake;
3. per-channel **DRAMCFG** words at `+0x1ec`, `+0x428`, `+0x42c` (4 channels);
4. performance/IOReport counters.

The family comparison supports class 3 being timing/mode configuration, not a
PA remap. The T8030/T8103 trees carry the same `dramcfg-data` DT property, whose
two fast words (`0x133`, `0x55555340`) equal local m1n1's
`T8103_DCC_DRAMCFG0_FAST` / `T8103_DCC_DRAMCFG1_FAST` constants
(`build/third_party/orchard-m1n1/src/mcc.c:119-128`) [S]. T8010's 12-byte
three-word form is different and its bitfields are **[U]**, but there is no
evidence any bit is a physical address base/mask or remap.

The only writes whose semantics are truly opaque are `+0x4`, `+0x8` and `+0x20`
(`FUN_6d4588c`), plus iBoot's one-time `+0x794` bit 0. Public T8030 code names
same-offset plane words `MCC_CHANNEL_DEC`/`HASH0..1`, but T8030 demonstrably has
a different register layout (T8030 lock `0x68c`, cache status `0x1c00`, TZ0
`0x6a0`; T8010 lock `0x7ec`, cache status `0x780`, TZ0 `0x480`). Those names
cannot be imported as T8010 hardware proof **[S]/[U]**. No T8010 code writes a
map-mode/remap/base register; no public T8010 register manual was found; no
exact 18A8395 LLB is present to show what LLB programmed there.

### 3.2 Why the residual decode hypothesis is not a chain

H-DECODE (unpromoted): if an opaque writable field in AMCC/AMCX encoded an
address base/mask/remap or a non-bijective channel hash, an attacker could
repoint an ordinary out-of-range PA at the physical cells backing the protected
range. Writes through the ordinary PA would pass the AMCC range comparator;
fetches from the protected PA would pass KTRR because the CPU fetch PA remains
inside the locked range, potentially letting m1n1/Linux code sit at in-range
PAs with the MMU on.

The chain is incomplete at its first missing edge: **no exact artifact shows
that any mutable field has that address/backing effect.** Channel-hash/channel
decode, if present, is normally a bijective choice of DRAM channel/rank for a
given PA, not an address translation; changing a channel permutation cannot
make two distinct PAs share the same DRAM cell unless a field ignores/masks
address bits or introduces a mirror/base remap. No such field is found in the
exact driver or iBoot applier, and TZ0 is a separate SEP firewall range, not a
backing remap (lane 01).

## 4. Coherency, cache-status and ordering

- **XNU lockdown order** **[B]**: `FUN_7271db8` (rorgn_lockdown) parses
  `/chosen/lock-regs/amcc`, then calls `FUN_712d5dc(start,len)` to clean+invalidate
  the protected range: `FUN_712d5a0` toggles `HID4` (`S3_0_C15_C4_0`) bit 11
  around `DC CIVAC` loop `FUN_712d564`, then writes AMCC lock `+0x7ec=1`, then
  writes KTRR MSRs `S3_4_C15_C2_3/4/2` and issues `TLBI VMALLE1IS`.
- **cache-status**: `/chosen/lock-regs/amcc/cache-status-reg-offset=0x780`,
  mask 1, value 0 is parsed into `0xfffffff0070e3ac8..ad0`, but lane 01 and this
  pass find no consumer in the kernelcache; `rorgn_lockdown` neither reads nor
  enforces it. The `+0x780` bit 0 writer is the MCC driver (`|=1` active,
  `&=~1` quiesce). This corrects the old ledger statement that XNU checks it at
  lockdown. iBoot also does not use the cache-status descriptor (`FUN_00052e14`
  recognizes and then discards it; lane 01).
- **MCC active/quiesce order** **[B]**: quiesce first turns off way selection
  (`+0x798` low bits), polls occupancy/status `+0x79c` bits clear, and only then
  clears `+0x780` bit 0. Active sets `+0x780` bit 0 and then `+0x798`/tunables.
  `FUN_6d45c9c` issues per-line cache flush commands through `+0x78c` and uses
  `+0x780` bit 12 as an all-flush fallback.
- **Ordering implication**: cache policy is mutable after boot and after the
  AMCC lock is set (active/quiesce and dynamic modes are normal runtime paths),
  but the ordering is cache mode → drain/status → cache-enable bit, not
  "change which DRAM cells the protected range uses". XNU does not drain the M$
  system cache before setting the AMCC lock; at cold boot M$ is not shown to
  hold attacker-dirty protected lines, and after lock the address filter still
  judges every write transaction by its physical address.
- **Measured cache-path negative** **[M]**: mode 54's cached Fender store to
  `__LAST+0x100` produced an AMCC error with `MCCAFERRLOG[0] = 0x04a14100`, the
  exact target PA. The address filter therefore sees the protected destination
  through the cache path; cached/uncached/requester/cache-maintenance variants
  are already closed (ledger and lane 6). The AP's own cache flush commands,
  including the MCC `+0x78c` command, only clean/invalidate/evict lines; they
  do not allocate or author data into a protected PA.

## 5. Distinctions that must not be conflated

1. **AP virtual aliases vs physical decode.** TTBR0/PTE changes, user/physical/
   physmap aliases, 16 KiB vs 4 KiB mappings, executable/PXN bits, and Linux
   `vmap` aliases only change the VA→PA translation. They do not alter the
   controller's PA decode or backing. The decisive gateway flight faulted on
   the first private-DRAM instruction with `ESR=0x8600000f` despite
   `PXNTable=0` and a live executable leaf **[M]**. An AP virtual alias is not
   a physical decoder remap.
2. **Ignored AMCC error vs accepted write.** In `FUN_6d43830`, the IODAP branch
   (`([+0x728] & 0xff) == 0x88`) logs "AMCC Error from IODAP (ignored)", clears
   `+0x708` and returns; the second non-fatal branch (`<=1`, with
   `MCCAFERRLOG1`/INTSTS/address conditions) increments a counter and clears
   status. Both run **after** the controller has logged/rejected a transaction
   (lane 01). Nonfatal/ignored does not imply accepted, and unchanged same-value
   readback also does not prove acceptance. A positive needs a distinct marker
   observed through a fresh mapping plus exact restoration.
3. **Same-value/no-panic vs accepted.** A same-value store, no panic, or a
   readback of the unchanged old value cannot distinguish an admitted write
   from a silently dropped one. Conversely, the mode-54 panic is a valid
   rejection receipt because its error log matches the exact target PA.

## 6. Contradictions and missing evidence

**Contradictions / corrections kept explicit:**

- Exact 18A8395 iBoot writes and verifies **`0x200000794 |= 1`** in bootprep
  case 3 (`FUN_0001770c` → `FUN_00018980(0x794)`); lane 01's summary listed
  only `ctrr-a` and `tz0` there. This extra controller bit is real [Bi], its
  role is unknown [U], and it is not a RoRgn bound/lock or a proven decode
  control.
- The old ledger statement that XNU checks `cache-status` once at lockdown is
  not supported by exact 18A8395 (parsed only; no consumer; lane 01).
- Public T8030 hash/channel-decode register names cannot be transferred to
  T8010: the offset layout differs substantially (T8010 TZ0 `0x480`, AMCC lock
  `0x7ec`, cache status `0x780`; T8030 TZ0 `0x6a0`, lock `0x68c`, cache status
  `0x1c00`). The T7000/J81 `+0x794/+0x798` cache-config analogy is likewise
  supporting only and does not establish T8010 semantics.
- `dramcfg-data` on T8010 has three words, unlike T8030/T8103's two; the third
  word's semantics are unknown.

**Bounded missing evidence:**

- Exact 18A8395 LLB/iBSS (or its DRAM-init code) is absent from the workspace;
  the exact iBoot artifact here does not initialize DRAM/address decode.
- No T8010 AMCC/AMCX register specification defines bits in `+0x4`, `+0x8`,
  `+0x20`, `+0x794`, `+0x780`, `+0x798`, `+0x7d8`, `+0x804..+0x80c`, slice
  words `0x4000..0x3c000`, or channel words `+0x10`, `+0x1ec`, `+0x428`,
  `+0x42c`, `+0x500/+0x504`, `+0x580/+0x584`. Only driver write signatures
  exist.
- No live read of these T8010 MCC/AMCX words exists in the retained receipts;
  no proof that any hash/channel field is non-bijective or writable/alive
  after `+0x7ec` lock beyond inference from normal runtime cache power
  transitions.
- No evidence that any cache-policy change can alter DRAM backing; existing
  cache/PTE/offset variants are closed by the ledger.

## 7. Strongest falsifier and minimal decisive test specification

**Strongest falsifier.** The strongest reason H-DECODE fails is that the
observed writable controls are cache/way/timing/power/flush fields, and the
family's DRAMCFG property and local m1n1 driver treat them as timing/cache
configuration, not address translation; any channel-hash field is expected to
be a bijective channel selection, and the AMCC address filter is measured on
the incoming PA (mode 54). If that bijectivity/no-remap property is true for
T8010—and nothing in the exact code shows a base/mask/map-mode field—then no
mutable downstream control can create a protected-backing alias at all.

**Minimal decisive test specification (no action taken; specification only).**

1. **First, offline only (required):** obtain the exact 18A8395 LLB/iBSS DRAM
   init or a T8010 register specification and identify one concrete mutable
   field with an address base/mask/remap or non-bijective hash semantic. If none
   is found, the bounded negative is final for this lane; no device test is
   justified.
2. **Only if a concrete field is identified:** in one controlled session with
   the live AMCC lock observed `=1`, record baseline `0x2000007e4/7e8/7ec`, the
   candidate field's old value, and the AMCC error registers; change only that
   identified field by a documented reversible delta (restore planned before
   the write); write a distinct marker to a proven ordinary-DRAM scratch PA
   through the already-proven ordinary-DRAM writer; read an unused
   zero-padded word inside the live AMCC range but outside the CPU KTRR range
   (for example the existing `__LAST+0x100` target) through a fresh AP physical
   mapping; then restore the field and target exactly. Positive/H-DECODE if
   the protected-range word shows the distinct marker with no address-filter
   rejection of the ordinary-PA write; negative if the marker never appears or
   the AMCC rejects the ordinary-PA transaction. Do not count same-value or
   no-panic as acceptance.
3. **Sustained Linux check is separate:** even a positive alias test only
   establishes a protected-backing write; it does not establish a complete
   chain. A further separate test would be required to place m1n1/Linux text at
   the aliased in-range physical address and execute it with the MMU enabled
   through the Linux transition. No such test is proposed here.

## Result for orchestrator

Lane 11: **0 complete chains.** Exact 18A8395 kernel/iBoot show the T8010
memory path as AMCC `0x200000000` (2 MiB) plus AMCX/DCS channel blocks at
`0x200200000` (4 × 0x40000). All identified mutable controller writes are
cache-way/status/flush, power-gate, perf, and per-channel `dramcfg-data`
timing/configuration controls; iBoot additionally sets and verifies the opaque
`0x200000794` bit 0 in bootprep case 3. No exact code or local Linux/m1n1
controller path supplies a mutable downstream PA decode/remap or backing
selector; AP virtual aliases are not physical decode, and ignored AMCC errors
are post-rejection. Cache/policy controls can change while the AMCC lock is
set, but there is no evidence they change protected physical backing, so no
chain to sustained Linux MMU-on fetch exists. The strongest remaining
uncertainty is the missing exact 18A8395 LLB/DRAM-init evidence and the
undocumented T8010 AMCC/AMCX field semantics (especially `0x4/0x8/0x20`,
`0x794`, and the three DRAMCFG words); without a concrete address-bearing
field, no device experiment is recommended.
