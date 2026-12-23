# SmartIO A7IOP live takeover — D101/A10, iOS 14.1 (18A8395)

Research lane: swarm-2, shortest live takeover of the already-running SmartIO
A7IOP from the AP using Trigon physical KRW. Target: iPhone9,3 / D101AP /
T8010, iOS 14.1 18A8395. No device was touched for this report.

Evidence classes used below:

- **[P]** measured on this exact device/build (device receipt exists).
- **[D]** read from the exact 18A8395 kernelcache or the exact
  `t8010-smartio.bin` disassembly.
- **[L]** from the Linux `apple-sio` driver, which runs this same block on
  A8/A9/A10/A10X hardware.
- **[O]** open; must be measured by the flight.

Exact firmware analysed (same file the shared Ghidra server `:8795` serves):

```
path   build/iphone7-logs/fw-d101/lib/firmware/apple/t8010-smartio.bin
size   557152 (0x88060)
sha256 408adbb05e75469cbd9c4d94624fd116ae58be5f87cf40b5e495242a83140bcb
md5    990a0562ee40131aa94a19501b183e01
```

Exact kernelcache: iPhone9,3 18A8395, `kernelcache.release.iPhone9,1_3`
(shared Ghidra `:8771`/`:8784`), `AppleSmartIO-230`, `AppleA7IOP-147.0.1`.

---

## 1. Verdict

1. The running SmartIO firmware has **no command that returns memory
   contents**. Its complete inbound opcode set is `1,2,3,4,5,6,7,8,0x0e,0x0f,
   0x10,0x11,0x12`; only `3` (setParam) accepts a 36-bit physical page number,
   and it only installs a mapping (or stores a base/size). `query` returns
   firmware bookkeeping, not memory. Therefore the requested
   "firmware-originated read of the AOP wrapper identity" **cannot be done
   with existing commands**.
2. It does not need a firmware *replacement* either. The firmware image is
   ordinary AP DRAM, mapped through the wrapper's remap window with a plain
   physical address `[D]`. A **28-byte live code stub plus one 4-byte branch
   patch** in that image is enough; no reflash, no signature, no new image.
3. The shortest viable takeover is: read-only inventory of the wrapper and
   the image, then patch the control endpoint's unsupported-opcode path to a
   read stub, then use the *existing* `setParam(0x0f/0x10)` general-region
   mapper to place the AOP wrapper page in the firmware's address space, then
   trigger the stub with a single opcode-2 message. The stub reads
   `AOP_wrapper+8` and writes the value into firmware DRAM with a
   `DCCMVAC`, so no mailbox reply is involved.
4. The critical address correction for this lane: the SIO firmware lives in
   the **IOP address space**, not the AP alias space. The AOP wrapper is at
   **IOP PA `0x10800000`** (identity at `0x10800008` = `0x10e00000`), not
   `0x210800000`. `0x210800000` is the AP alias (`+0x200000000`). The
   `0x210800008` target in `A10-WARM-JUMP-LEDGER.md` is the AP's view and is
   wrong for a SmartIO-originated access. Reading `0x10800008` is the
   decisive test; `0x210800008` is only a fallback alias experiment.
5. Probability that the AOP wrapper read itself is allowed by the T8010
   fabric from the SIO core port: **≈0.6**. Probability that the whole
   described flight returns `0x10e00000` on the first implementation:
   **≈0.35** (mechanism risk is separate from fabric risk). Probability of
   permanent damage: **<0.01**; the patch lives only in DRAM and a reboot
   restores everything.

---

## 2. Address model

T8010 exposes each A7IOP-family block twice:

| view | SmartIO | AOP |
| --- | --- | --- |
| IOP / device-tree space | `0x0ae00000` (64 KiB) | `0x10800000` (`0x1c000`) + SRAM `0x10e00000` (`0xa0000`) |
| AP alias | `0x20ae00000` | `0x210800000` |

Rule, confirmed from the live ADT (`sio@AE00000` reg `0xae00000`, ioreg
`IODeviceMemory.address = 0x20ae00000`) and from the firmware's own wrapper
writes at `0x0ae00000`:

```
AP address = IOP address + 0x200000000      (peripheral space)
DRAM addresses are common to both masters: 0x800000000 + offset
```

The SIO firmware addresses its own wrapper as `0x0ae00000`, and its mapped
buffers live at AP DRAM physical addresses such as `0x8xxxxxxxx`. Both are
outside the remap window (`0..remap_size`), which proves the IOP address
space passes through to the fabric outside the window. Therefore a SmartIO
transaction to the AOP wrapper must use **IOP `0x10800000`**; whether the
fabric then permits it is the open question, not the address decode itself.
A write/read of `0x210800000` from the SIO would be decoded in the AP alias
window and may or may not be the same target; it is not the natural address
and must not be the primary test.

The AOP wrapper's `+8` register is proven on this device to read
`0x10e00000` (the AOP SRAM base in IOP space): PMP identity flight
`PMP-MMIO-IDENTITY-PROOF.txt`, `identity=0x10e00000`, and the AOP harness
asserts `0x200000000 + wrapper_base == 0x210e00000` **[P]**.

---

## 3. Exact live wrapper / remap state to inventory

All reads are plain 32-bit MMIO reads from the AP. `physread32` through the
KPP primitives is sufficient; these are read-only and have no side effects
(the mailbox *data* registers are excluded on purpose, see §4).

### 3.1 Wrapper registers (AP base `0x020ae00000`)

| off | name | meaning / expected live value |
| --- | --- | --- |
| `0x000` | block ID/status | no firmware write observed; read as inventory |
| `0x008` | `REMAP_AP_LO` | low 32 bits of the **firmware image PA** |
| `0x010` | `REMAP_AP_HI` | high 32 bits of the image PA |
| `0x018` | `REMAP_IOP_LO` | expected `0` (firmware linked at VA 0) |
| `0x020` | `REMAP_IOP_HI` | expected `0` |
| `0x028` | `REMAP_SIZE_LO` | image length rounded **down** to 4 KiB (`iOS: getLength & 0xfffff000`) |
| `0x030` | `REMAP_SIZE_HI` | `0` |
| `0x038` | `REMAP_ENABLE` | `1` while iOS keeps the IOP running |
| `0x040` | wrapper control | IOP writes `0x000f0401` at boot **[D]** |
| `0x044` | `CPU_CONTROL` | bit 4 = `CPU_RUN`; `0x10` set while running (Linux semantics **[L]**) |
| `0x80c` | `TIME_CONTROL` | IOP writes `0x60000003` at boot **[D]** |
| `0xb84` | legacy IRQ status | IOP writes `0x10`/`0x100` here as an ack **[D]** |
| `0xb88` | IOP inbox status | bit 17 = AP message available **[D]** |
| `0xb98` | IOP inbox data | 64-bit, **do not read** (pops the message) |
| `0xba0` | IOP outbox status | bit 16 = busy (reply slot full) **[D]** |
| `0xbb0` | IOP outbox data | 64-bit, **do not read** (pops the reply) |
| `0xbf8` | init word | IOP writes `0x1111` **[D]** |
| `0xc000`/`0xc004` | IOP IRQ mask set/clear | IOP writes `0xf` then clears `0x10` **[D]** |
| `0xc008`/`0xc028`/`0xc018`/`0xc01c` | AP doorbell block | IOP writes doorbell payload/control here in the IRQ path **[D]** |
| `0xc020` | doorbell control | IOP writes `2` **[D]** |
| `0xc030`/`0xc038` | time lo/hi | timebase handshake **[L]** |
| `0x4000` | AP mailbox `MASK_SET` | write 1 to mask an interrupt source |
| `0x4004` | AP mailbox `MASK_CLEAR` | write 1 to unmask |
| `0x4008` | AP TX status | bit 0 enable, bits 19:18 error, bit 17 empty |
| `0x4010` | AP TX message | 64-bit write = AP→IOP message |
| `0x4020` | AP RX status | bit 0 enable, bits 19:18 error, bit 17 empty (**1 = empty**) |
| `0x4038` | AP RX message | 64-bit read = IOP→AP message (destructive) |
| `0x0c00`/`0x0c04` | mask set/clear mirror | Linux writes both copies **[L]** |

### 3.2 Firmware image inventory

```
image_pa   = (u64)rd32(0x20ae00010) << 32 | rd32(0x20ae00008)
image_size = (u64)rd32(0x20ae00030) << 32 | rd32(0x20ae00028)
iop_base   = (u64)rd32(0x20ae00020) << 32 | rd32(0x20ae00018)   // expect 0
```

Read `image_size` bytes at `image_pa` with `physreadbuf` and compare against
the pristine `t8010-smartio.bin` (sha256 above). Differences identify the
live state. Offsets that must be decoded:

| off | object | meaning |
| --- | --- | --- |
| `0x2e094` | endpoint table | 0x82 × u32 object pointers; 0 = no object |
| `0x2e2b4` | message-pending byte | set by the main loop when a message is handled |
| `0x2e2b8`/`0x2e2bc` | desc0 PA lo/hi | as passed to the mapper |
| `0x2e2c0` | desc0 slot count | |
| `0x2e2c8`/`0x2e2cc`/`0x2e2d0` | desc1 PA lo/hi/count | |
| `0x2e2d4` | desc0 map state | `+0xc` = desc0 VA |
| `0x2e2fc` | desc1 map state | |
| `0x2e324`/`0x2e328` | desc0/desc1 mapped VA | written by `FUN_000025ee`/`FUN_00002682` |
| `0x2e008` | SmartIO/region object ("sio") | see §7.4; **never use for MMIO** |
| `0x2e424` | general region object | same layout, `+0x40` = attr 5, generic mapper |
| `0x871a0`/`0x871e4` | UART-class region objects | same layout, generic mapper |
| `0xa008` | VA arena top | region VAs are carved downward from here |
| `0xa214` | idle-loop counter | increments once per idle main-loop pass |
| `0xa238` | boot magic | `0x636f6c64` "cold" / `0x7761726d` "warm" |
| `0xd000` | L1 table | 512 × 8-byte LPAE entries |
| `0xe000` | L2/L3 tables | one 4 KiB table per 2 MiB of VA, in VA order |

Object layout for the region objects (validated in `FUN_00001620` **[D]**):

```
+0x00  vtable pointer
+0x04  PA low          (one-shot; cleared to reuse)
+0x08  PA high
+0x0c  size in bytes   (one-shot; cleared to reuse)
+0x10  mapped VA       (written by the mapper)
+0x14  mapped flag     (one-shot; cleared to reuse)
+0x18  map state       (state+0xc is the VA base used by FUN_000018c8)
+0x40  attribute index (5 = Normal outer-WB/inner-WT, XN)
```

### 3.3 Page-table decode

- `TTBR0 = 0xd000`, `TTBCR = 0x80800102` (EAE = 1, long descriptors).
- `MAIR0 = 0x4ffff404`: attr0 = `0x04` Device-nGnRE, attr1 = `0xf4`
  Normal outer-WB/inner-WT, attr2 = `0xff` Normal WB, attr3 = `0x4f`.
- The image is mapped in two pieces by the cold init **[D]**:
  - VA `0x1000..0x9eec` → PA identity, **attr 1, XN=0 (executable)**;
  - VA `0xa000..0x88060` → PA identity, **attr 2, XN=1 (data)**.
- For every 2 MiB of VA, one 4 KiB L2 table is used; entry `n` for VA
  `[n·2M, (n+1)·2M)` sits at file offset `0xe000 + n·0x1000`, index
  `(VA>>12)&0x1ff`, 8 bytes/entry. Scanning the tables for a chosen output
  PA recovers the mapped VA.
- The stub page must be in the executable piece; the scratch page must be in
  the data piece. The candidate stub slot `0x6d5e` and scratch `0x86f00`
  satisfy both.

---

## 4. Mailbox protocol (exact)

### 4.1 Message format (64-bit)

```
byte 0  endpoint    bits  7:0
byte 1  tag         bits 15:8
byte 2  opcode      bits 23:16
byte 3  parameter   bits 31:24
bytes 4..7 data     bits 63:32
```

Ready message (firmware → AP, at every boot): `0x036d0000`
(endpoint 0, tag 0, opcode `0x6d`, parameter 3).

### 4.2 Sending (AP → IOP)

1. Wait until `rd32(0x20ae04008)` has bit 17 set **and** bits 19:18 clear
   **and** bit 0 set. Timeout 10 ms.
2. Single 64-bit store to `0x20ae04010` (`physwritebuf(..., 8)`).
3. The write is the doorbell; no separate ring register exists on the AP
   side.

Linux does exactly this (`apple_sio_send`, `dma_wmb()` before the write)
**[L]**. iOS's `AppleA7IOPV2::_getInboxEmpty` reads `0x4008` and returns
bit 17, with a bit-16 fallback when bits 19:18 are set **[D]**.

### 4.3 Receiving (IOP → AP)

1. `rd32(0x20ae04020)`; a message is present when bit 17 is **clear**,
   bits 19:18 clear, bit 0 set.
2. `rd64(0x20ae04038)` pops it.
3. Reading the register without a pending message is not defined; never do
   it.

The IOP side mirrors are `0x0b88` (status bit 17) + `0x0b98` (data) for the
inbox and `0x0ba0` (bit 16 busy) + `0x0bb0` (data) for the outbox **[D]**.
Reading the IOP-side data registers from the AP pops the same FIFO; the
inventory must not touch them.

### 4.4 Interrupt mask

The AP outbox interrupt is bit 12 (`0x1000`): Linux masks all sources with
`0x1111`, then unmasks bit 0 and bit 12 **[L]**. To hide our ack from iOS:

```
mask:   wr32(0x20ae04000, 0x1000); wr32(0x20ae00c00, 0x1000)
unmask: wr32(0x20ae04004, 0x1000); wr32(0x20ae00c04, 0x1000)
```

### 4.5 Replies

| opcode | name | fields |
| --- | --- | --- |
| `0x65` | ack | endpoint/tag echoed, parameter = 0 |
| `0x66` | error | endpoint/tag echoed, parameter = error code |
| `0x67` | param value | endpoint/tag echoed, parameter = param, data = value |
| `0x68` | DMA complete | parameter bit 7 = tagged; data = bytes |
| `0x69` | query result | parameter/data = position |
| `0x6a` | DMA error | |
| `0x6d` | ready | parameter 3 |

---

## 5. Firmware image and warm state

### 5.1 Boot path

```
Reset 0x1040
  VBAR = 0x1000; SVC/IRQ/ABT stacks 0x88060/0x87c60/0x87860
  SCTLR |= I,Z,C; FPEXC; call 0x730c (stores 0xaff at 0x2e384)
  call 0x687c:
     if *(u32*)0xa238 == "cold": run cold-init table 0x9ec0..0x9eec
                                set 0xa238 = "warm"
     FUN_00001b6e(is_cold) -> MMU init 0x3d0e + main loop 0x2322
Main loop 0x2322:
  send READY 0x036d0000
  loop: poll outbox-free; read one message; dispatch endpoint object;
        idle path increments 0xa214
```

`FUN_00001b6e` calls the endpoint-table fill `FUN_00006d5e` **only when
`is_cold != 0`** **[D]**. A warm restart (core reset without DRAM loss)
therefore skips it, and the restore path `FUN_00001b98` is only used by the
panic handler.

### 5.2 Live state after a warm restart

A core reset clears the CPU but not the DRAM image: the page tables at
`0xd000/0xe000`, the region objects, the endpoint table and the VA arena all
survive. The firmware re-sends READY and re-enters the main loop. Whether the
core reset also invalidates the L1 I/D caches is **[O]** and must not be
assumed.

### 5.3 Coherence

The firmware maps its own image and all client buffers as **Normal WB**
(attr 2) or Normal outer-WB/inner-WT (attr 5) **[D]**. It performs explicit
`DCCMVAC`/`DCCIMVAC` over mapped buffer ranges when it submits or completes
DMA **[D]**. Consequences:

- AP writes to firmware DRAM are not guaranteed visible to the IOP until the
  IOP's line is invalidated; the firmware does that only for DMA segment
  ranges, not for its own globals or code.
- AP reads of firmware globals can be stale if the IOP holds a dirty line.
- The one AP-side primitive that is proven usable on this device is the KPP
  physical read/write pair; whether its magic PTE is Device or Normal is not
  documented in this repo, so assume the worst and cross-check every written
  word by reading it back.

A warm restart is therefore attractive (it removes I-cache doubt), and in
this build it does **not** re-run the object constructors: the warm-init
table range in `FUN_00002322` is `[0xa2f4, 0xa2f4)` and is always skipped.
What it does re-run is `FUN_00001ed4`, which re-initializes the shim
hardware at `0x0a000000`/`0x0a100000`. With the SIO idle (screen off, no
audio) that is acceptable; it does mean any iOS shim configuration that was
live is lost and must be re-established by iOS. The patch design in §10 is
deliberately fail-safe so that the no-restart attempt is the first choice.

---

## 6. MMU and the 36-bit mapper

`FUN_00001744(state, va, pa_lo, pa_hi, attr, pages)`:

- `page_number = (pa_lo >> 12) | (pa_hi << 20)` (36-bit-capable).
- 4 KiB entry = `attr_word | (page_number << 12)` and
  `0x400000 | (page_number >> 20)` where `0x400000` is XN for the data
  attribute cases.
- L1 at `0xd000` (2 MiB blocks or table pointers), L2 tables at `0xe000` in
  VA order.
- `FUN_00001a02` turns a 2 MiB block into an L2 table pointer when a 4 KiB
  mapping is needed.

`FUN_000018c8(state, 3, pa_lo, pa_hi, size, attr)` is the region wrapper:
it takes the VA base from `state+0xc`, maps `(size + 0xfff) >> 12` pages,
and returns the VA. This is what `setParam` uses.

`FUN_00001620(obj)` is the region-object mapper (`setParam` method):
it maps `[obj+4]/[obj+8]` at `[obj+0x18]+0xc` with size `[obj+0xc]`, using
attribute `[obj+0x40]`, sets `[obj+0x14]=1` and `[obj+0x10]=VA`, then
`DCCIMVAC`s the new range. Because that cache maintenance is only defined for
Normal memory, the attribute must stay at 5 (Normal) when the target page is
MMIO; forcing attr 0 (Device) would make the `DCCIMVAC` unpredictable.

The **sio object `0x2e008` must not be used** for an MMIO target: its method
is `0x1c9c`, which after the generic map also writes an 8-byte header at
`[VA]`/`[VA+4]` (`orr r2,sb,#1; str r2,[r1]`). Aimed at the AOP wrapper that
would be a write to `0x10800000`/`0x10800004`. Use the general region
(`0x2e424`) or a UART region (`0x871a0`/`0x871e4`), whose vtable is the
generic mapper `0x1620` with no header write.

Both setters are one-shot:

```
FUN_000015ea(obj, lo, hi)  stores PA only if [obj+4]==0 && [obj+8]==0
FUN_00001608(obj, value)   stores size only if [obj+0xc]==0
```

This one-shot behaviour is why a remap requires zeroing the object fields
first (§11, step R2-a).

Attribute indices (from the `FUN_00001744` switch and MAIR0 above):

| attr | descriptor bits | meaning | XN |
| --- | --- | --- | --- |
| 0 | `0x603` | Device-nGnRE (attr0 `0x04`) | 1 |
| 1 | `0x68b` | Normal outer-WB/inner-WT | 0 |
| 2 | `0x60b` | Normal WB | 1 |
| 3 | `0x68f` | Normal (attr3 `0x4f`) | 1 |
| 4 | `0x60f` | Normal (attr3) | 1 |
| 5 | `0x607` | Normal outer-WB/inner-WT | 1 |

The region objects use attr 5, i.e. a *cacheable* mapping of whatever
physical page is installed. A read of an MMIO page through it will perform a
cache-line fill. For the AOP wrapper page this reads the first 64 bytes
(identity/status registers) and is expected to be safe, but it is not a
Device access and must be recorded as a residual risk.

---

## 7. Endpoint model and complete opcode table

### 7.1 Dispatch

`FUN_0000244e(table, msg)`:

```
ep = msg.byte0
if ep < 0x82: obj = table[ep]        // table at VA 0x2e094
else:         obj = default object   // 0xa24c, vtable 0x9dd8
call *(obj->vtable + 8)(obj, msg)
```

An endpoint with a NULL table entry is **not** a safe sink: it would be
dereferenced and fault. Only endpoints with objects may be used.

Class vtables found in the image:

| vtable | handler | class / supported opcodes |
| --- | --- | --- |
| `0x9dd8` | `0x6d80` | default: log only, **no reply** |
| `0x9e10` | `0x7b9e` | control (endpoint 0): 1 ack, 3 setParam, 4 park, 0x0e panic; all else error 2 |
| `0x9e2c` | `0x80e8` | ep3/SPI: 3 params `0xd,0xe`; opcodes `0xf,0x10` |
| `0x9e40` | `0x8ec2` | UART: 3 params `5,6,7,0x11,0x12` |
| (in `FUN_00002c48`) | `0x2c48` | DMA: 1 ack, 5 configure, 6 submit, 7 query, 8 stop |

### 7.2 Control endpoint (endpoint 0) — `0x7b9e`

| opcode | behaviour |
| --- | --- |
| 1 | reply `0x65` |
| 2 | falls through to `0x7c32`: reply `0x66`, parameter 2 (**unused by iOS**) |
| 3 | `FUN_00007c50`: setParam (below); reply `0x65` or error 3 |
| 4 | `FUN_00003db0` (sets idle counter `0xa214` to 1), `DCCMVAC` over `[0xc034, +0xc040)`, then `WFI` loop — **no reply** |
| 0x0e | `FUN_00006924("due to host request")` — panic, no reply |

### 7.3 setParam (`0x7c50`) — data is a 24-bit page number

```
PA = ((data >> 20) & 0xf) << 32 | ((data << 12) & 0xfffff000)
```

| param | target | effect |
| --- | --- | --- |
| `0x01` | `FUN_000025ee` | desc0 base page (maps at desc0 VA) |
| `0x02` | `FUN_000025ee` | desc0 slot count |
| `0x0b` | `FUN_00002682` | desc1 base page |
| `0x0c` | `FUN_00002682` | desc1 slot count |
| `0x0f` | `FUN_000015ea(&0x2e424)` | general region base page |
| `0x10` | `FUN_00001608(&0x2e424)` | general region size |
| `0x1a` | `FUN_000015ea(&0x2e008)` | sio (ep0 SPI) region base page — **MMIO-hazard, §6** |
| `0x1b` | `FUN_00001608(&0x2e008)` | sio region size |
| `0x0d`,`0x0e` | error on ep0 | handled by the ep3 object |

Linux's setup table (`params 0x0f,0x10,0x1a,0x1b,0x0d,0x0e,0x01,0x02,0x0b,
0x0c`) matches this exactly, including the tag allocation [L].

### 7.4 DMA endpoint (`0x2c48`)

| opcode | behaviour |
| --- | --- |
| 5 | configure: `data` = desc0 slot index; copies 8 words (xfer, timeout, fifo, trigger, limit, w5, frame, w7); ack `0x65` |
| 6 | submit: `data` = first slot; 6 header slots (word14 flags, word15 segment count) + `{addr_lo, addr_hi, len}` slots; ack `0x65`, later `0x68` |
| 7 | query: returns segment location/completed; reply `0x69` |
| 8 | stop: ack `0x65`; queued commands complete |
| 1 | ack only |
| 2 | ack only unless parameter 10 (shim FIFO operation) |

Segment addresses are 64-bit and are mapped by the firmware with
`FUN_000018c8(..., attr 2)` before cache maintenance; the shim DMA then uses
them. This proves the SIO accepts arbitrary 36-bit PAs in descriptors, but
it does not return any memory contents.

---

## 8. iOS ownership and races

### 8.1 What iOS does

`AppleSmartIO::start` (`0x675c1b4` region) **[D]**:

1. `safeMetaCast` the A7IOP nub; `IOMapper::copyMapperForDevice` — the live
   ADT has **no DART node for sio**, so this is the physical path.
2. `AppleA7IOPV2::_mapFirmware` (`0x5ee80e8`) writes the wrapper:
   `+8/+10` = `IOMemoryDescriptor::getPhysicalAddress()` low/high,
   `+18/+20` = IOP address (0), `+28` = `getLength() & 0xfffff000`,
   `+30` = 0, `+38` = 1. It then starts the CPU (`+44` RUN path in the
   `startCPUWithOptions` family).
3. The outbox handler drains `0x4038` on the doorbell and dispatches by
   endpoint to `endpoints[ep]->vtable+0x100`; unexpected endpoints are
   logged, not fatal.
4. `AppleSmartIOEndpoint::send_command`/`getParam`/`setParam` use opcodes
   `1`/`2`/`3`; `getParam` expects `0x67` and is effectively unused on this
   build (no `0x67` sender exists in the firmware).
5. `AppleSmartIOControl::suspend` sends opcode `4` asynchronously
   (`0x675ed28`), which is exactly the park path in §7.2.
6. `notifyOSActive` sends the ten region setParams at boot (control endpoint
   tags 1..8, ep3 tags 1..2), which is why every region object's one-shot
   fields are non-zero afterwards.

At the 20H350 boot snapshot the SIO service had 16 `AppleSmartIODMA`
channels, 3 `AppleSmartIOEndpoint` objects, 1 `AppleSmartIOControl`, 1
`AppleSmartIOPerf` and 1 `AppleSmartIOFirmware` instance. On this device the
active DMA clients are the touch SPI3 pair, the MCA audio pairs and the
UART pairs declared in the ADT (`dma-channels` records at the `spi@...`,
`mca@...`, `uart@...` nodes).

### 8.2 Race rules that constrain the takeover

1. **One TX slot, one RX slot.** Both the AP and the firmware see single
   entry FIFOs. Our TX must not race iOS's TX; our RX read must not steal
   iOS's reply.
2. **iOS drains the RX slot on the doorbell.** Any reply we provoke
   (including a normal `0x65` ack to our setParam) will be delivered to
   iOS's handler unless we mask bit 12 and pop it ourselves.
3. **Control-endpoint tag discipline.** iOS's start/async paths assert on
   unexpected endpoints/tags ("got unexpected 'tag' on message from
   SmartIO"). Use tag `0x1f` (never allocated by the ten boot setParams,
   tags 1..8) and do not send control opcodes iOS uses.
4. **The firmware gates new messages on its outbox being free**
   (`FUN_00005ff0` checks `0xba0` bit 16). A reply left in the slot blocks
   the firmware; drain it.
5. **Firmware panic = IOP loss.** A data abort in the firmware hangs the
   SIO; iOS clients (touch/audio) then fail, usually ending in a kernel
   panic. Recoverable only by reboot.
6. **Cache coherence is manual on both sides.** Do not assume a DRAM write
   changed what the firmware sees; design every step to fail safely if it
   did not.

---

## 9. What existing commands can and cannot do

Can:

- map **any** 36-bit physical page into the firmware's 32-bit VA space
  (`setParam` base params, up to the VA arena/table limit);
- install a mapping whose attribute is one of the six table entries, with
  the region objects fixed at attr 5 (cacheable Normal, XN);
- run cache maintenance over a mapped range;
- park (opcode 4) and panic (opcode 0x0e) the firmware;
- DMA between a peripheral shim and any 36-bit PA.

Cannot:

- return the contents of a mapped page. Descriptor/config fetches read
  memory but interpret it; `query`/`getParam` return bookkeeping; the
  perf/trace/jconsole endpoints push firmware data to the AP, never read AP
  or MMIO pages.
- create an executable mapping (all region attrs are XN).

Therefore the identity read requires code execution in the firmware, i.e. a
patch. A full firmware *replacement* is unnecessary: the image is writable
AP DRAM and the patch is 32 bytes total.

---

## 10. The minimal live patch

### 10.1 Read stub (28 bytes, exact bytes)

Slot: firmware VA **`0x6d5e`**, the cold-boot-only endpoint-table fill
(`FUN_00006d5e`, 0x6d5e..0x6d7f, only caller `FUN_00001b6e` under
`is_cold != 0`). The message's 32-bit data field carries the **region object
VA** to use. The general region `0x2e424` is the primary; `0x871a0`/`0x871e4`
are the alternates. **Do not pass `0x2e008`** (the sio object writes a header
into the mapped page, §6).

```
6d5e: 60 68         ldr  r0, [r4, #4]     ; r0 = region object VA (msg data)
6d60: 00 69         ldr  r0, [r0, #0x10]  ; r0 = that object's mapped VA
6d62: 08 30         adds r0, #8            ; AOP identity register
6d64: 01 68         ldr  r1, [r0]          ; the read
6d66: 46 f6 00 72   movw r2, #0x6f00
6d6a: c0 f2 08 02   movt r2, #0x8          ; r2 = 0x86f00 scratch VA
6d6e: 11 60         str  r1, [r2]
6d70: 07 ee 3a 2f   mcr  p15, 0, r2, c7, c10, 1   ; DCCMVAC scratch
6d74: bf f3 4f 8f   dsb  sy
6d78: b0 bd         pop  {r4, r5, r7, pc}  ; return through the handler frame
```

Full byte string (28 bytes; the tail 0x6d7a..0x6d7f keeps the old dead
bytes and is never reached):

```
606800690830016846f60072c0f20802116007ee3a2fbff34f8fb0bd
```

The stub deliberately reads the VA through the firmware's own object field
instead of a VA computed by the AP. That removes every dependence on AP-side
cache coherence for the target address.

**I-cache caveat.** The 28 bytes span two 32-byte lines
(`0x6d40..0x6d5f` and `0x6d60..0x6d7f`). The old code at `0x6d5e` is
idempotent and returns harmlessly, but the old code at `0x6d60` expects
`r0 = 0xa244` and would dereference a low address if entered mid-function
with our `r0`. The failure is therefore safe when both lines are stale or
both are fresh, and unsafe only in the unlikely mixed-line state. Sequencing
handles this: the first (no-restart) attempt either passes the self-test
(both lines fresh) or returns an error reply (both stale); only then is a
warm restart used, after which a core reset puts both lines in the same
state. A mixed-line state is the one outcome that can hang the IOP, and it is
recoverable by reboot.

### 10.2 Trigger patch (4 bytes)

Patch the control handler's **unsupported-opcode** path, which is what
opcode 2 reaches:

```
original 0x7c32: 28 46 21 46        mov r0,r5 ; mov r1,r4
patched  0x7c32: ff f7 94 f8        bl  0x6d5e        (word 0xf894f7ff)
```

With the patch absent or stale, opcode 2 produces a harmless `0x66` error
reply (parameter 2). With the patch live, the stub runs and writes the
scratch word, and never reaches the reply path. The only unsafe cache state
is the mixed-line stub case described in §10.1.

### 10.3 Scratch and self-test words

- Scratch (stub output): firmware VA `0x86f00` = image offset `0x86f00`,
  inside the data mapping `0xa000..0x88060`, XN, Normal WB.
- Self-test input: image offset `0x86008` (first page of the same verified
  free region) receives cookie `0xa10f00d5`.

These offsets are the candidate; R0 must confirm the observed heap watermark
is at least `0x10000` below `0x86000` and that the page is still zero. If it
is not, move both the stub scratch and the self-test page up (still below the
`0x87860` IRQ stack) and rebuild the two `movw/movt` immediates.

### 10.4 What the stub returns

- After mapping the self-test page, `[VA+8]` = `image_pa + 0x86008`, so the
  scratch must read back the cookie.
- After mapping the AOP wrapper page (`0x10800000`), `[VA+8]` must read
  `0x10e00000`.

---

## 11. Minimal progression

### R0 — read-only inventory (no writes)

1. Read the wrapper registers in §3.1. Require:
   `remap_enable == 1`, `cpu_control & 0x10`, `remap_iop == 0`,
   `remap_ap != 0`, `remap_size >= 0x88000`, `0x4008` bit 17 = 1, bits 19:18
   = 0, `0x4020` bit 17 = 1.
2. `physreadbuf(image_pa, 0x88000)`; hash and diff against the pristine
   image. Record:
   - magic `0xa238` must be `0x7761726d` ("warm");
   - `0xa214` idle counter (read twice, 10 ms apart, require change);
   - region objects `0x2e008`, `0x2e2fc`, `0x2e424`, `0x871a0`, `0x871e4`:
     PA lo/hi, size, VA, flag, attr;
   - endpoint table `0x2e094` (which endpoints have objects);
   - heap watermark = highest non-zero byte in `[0xa400, 0x88000)`.
3. Decode the page tables: confirm `[0x1000,0x9eec)` executable and
   `[0xa000,0x88060)` data, and that `0x6d5e`, `0x7c32`, `0x86000..0x87000`
   are in the expected pieces.
4. Choose the region to remap: prefer `0x2e424` (general region) or a UART
   object `0x871a0`/`0x871e4` whose `PA lo/hi`, `size` and `mapped flag` are
   zero (a region iOS never configured). Never choose `0x2e008`: its mapper
   writes a header into the mapped page. If no candidate is zero, use
   `0x2e424` and clear its one-shot fields (it is only used by iOS for panic
   core dumps).

Abort if the magic is cold, the idle counter does not move, the image hash
differs outside the known runtime areas, or the wrapper is not running.

### R1 — patch and self-test (no requester risk)

1. Write the 28-byte stub at image offset `0x6d5e`; read it back.
2. Write the 4-byte branch at `0x7c32`; read it back. Save the original word
   `0x46214628`.
3. Clear the chosen region object's one-shot fields (`+4,+8,+0xc,+0x14`),
   **leave `+0x40` unchanged (normally 5, Normal; the mapper's `DCCIMVAC` is
   only defined for Normal memory)**, and write cookie `0xa10f00d5` at
   `0x86008`.
4. Send `setParam(0x0f or the chosen base param, data = page_number(image_pa
   + 0x86000))`, then the size param with `0x1000`, using the masked RX
   protocol (§4.4). **Drain each `0x65` ack before sending the next message**
   — the firmware gates new messages on its outbox being free (`0xba0`
   bit 16).
   - Page number for `image_pa + 0x86000`: `(image_pa >> 12) + 0x86`; encode
     as a 24-bit page number (`PA[35:32]` in bits 23:20).
5. If either ack times out or the reply tag/endpoint does not match, unmask,
   restore, and stop.
6. Send the trigger: endpoint 0, tag `0x1f`, opcode 2, parameter 0, data =
   **chosen region object VA** (for 0x2e424: `0x0002e424_00021f00`;
   for 0x871a0: `0x000871a0_00021f00`).
7. Poll `physread32(image_pa + 0x86f00)` for 20 ms. Expect `0xa10f00d5`.
   - Got the cookie: the patch, trigger, mapper and scratch path are all
     live. Continue to R2.
   - Got nothing / an error reply: the trigger or stub line was stale. Either
     retry once, or perform a warm restart (§11.1) and retry. Do not proceed
     to R2 while R1 fails.

### R2 — the AOP identity read

1. Remap the region to the AOP wrapper: `setParam(0x0f, data = 0x10800)`
   (page number of IOP `0x10800000`), then `setParam(0x10, 0x1000)`, with
   the same masked protocol and the same drain-before-next rule. Expect two
   `0x65` acks.
2. Trigger with the same message shape as R1 step 6 (data = chosen object
   VA).
3. Read `image_pa + 0x86f00`. Expect `0x10e00000`.
   - `0x10e00000`: **PROVEN** that the SmartIO core port can read the AOP
     wrapper. This is the decisive result of the lane.
   - Any other value: the mapping did not take effect or the read returned
     the AP-alias/invalid data. Do not write anything.
   - No change and the idle counter `0xa214` also stopped: the firmware
     faulted. Go to recovery.

### R3 — write direction (only after R2 passes)

Write stub variant at the same slot: it takes the region object VA from the
message data, resolves the mapped VA exactly like the read stub, and writes
the fixed cookie `0xdeadc0de` at that VA:

```
6d5e: 60 68         ldr  r0, [r4, #4]
6d60: 00 69         ldr  r0, [r0, #0x10]
6d62: 4c f2 de 01   movw r1, #0xc0de
6d66: cd f6 ad 61   movt r1, #0xdead
6d6a: 01 60         str  r1, [r0]
6d6c: 07 ee 3a 0f   mcr  p15, 0, r0, c7, c10, 1
6d70: bf f3 4f 8f   dsb  sy
6d74: b0 bd         pop  {r4, r5, r7, pc}
```

Bytes:

```
606800694cf2de01cdf6ad61016007ee3a0fbff34f8fb0bd
```

Target: the self-test DRAM page (`image_pa + 0x86000`). Verify with
`physread32(image_pa + 0x86000) == 0xdeadc0de`, then restore the original
word with `physwrite32` + cache maintenance and clear the region mapping.
A same-value write to the AOP identity register is a **separate** rung and is
not part of the minimal flight: the register may be write-sensitive.

### R4 — restore

1. Restore the original word at `0x7c32` (`0x46214628`) and the 34 bytes of
   `FUN_00006d5e` at `0x6d5e` from the pristine image.
2. Restore the region object's saved fields (`+4,+8,+0xc,+0x10,+0x14,+0x40`)
   and re-run the two setParams for the original PA/size so the firmware's
   page table matches iOS's expectation again (clear the one-shot fields
   first).
3. Clear the scratch and self-test words.
4. Optionally warm-restart to drop any stale I-cache line; then re-read the
   wrapper state and the idle counter.
5. Verify: image hash equals the pristine image except known runtime areas;
   region object fields equal the R0 snapshot; wrapper regs unchanged.

### 11.1 Warm restart (only if needed)

```
magic = rd32(image_pa + 0xa238)          // require 0x7761726d
ctl   = rd32(0x20ae00044)
wr32(0x20ae00044, ctl & ~0x10); rd32(0x20ae00044); 1 ms
wr32(0x20ae00044, ctl |  0x10); rd32(0x20ae00044)
wait 200 ms for 0xa214 to advance
```

Risk: `FUN_00001ed4` re-initializes the shim hardware at `0x0a000000` /
`0x0a100000`, so any live iOS shim configuration is lost; it also re-programs
the wrapper mailbox and masks. Verify the region object fields and the page
tables afterwards (they survive; the warm-init table is empty), and expect
iOS's next DMA to need a reconfiguration. A spurious READY (`0x036d0000`) is
delivered to iOS; the ready parameter is the protocol version and is expected
to be tolerated, but this is **[O]**.

---

## 12. Timeout and recovery matrix

| step | timeout | on timeout |
| --- | --- | --- |
| TX empty (`0x4008`) | 10 ms | abort, restore mask, no write |
| ack for setParam | 50 ms | unmask, restore object, stop |
| stub scratch | 20 ms | check idle counter; retry once or warm-restart |
| idle counter after restart | 200 ms | re-toggle RUN; if still dead, reboot |
| firmware liveness | any two reads of `0xa214` 10 ms apart | reboot if static |

Recovery rules:

- **Never** leave bit 12 masked; unmask in the same function that masked it.
- **Never** leave the region remapped: restore the saved fields even if the
  flight aborts.
- If the firmware faulted (idle counter frozen), toggle RUN; if the firmware
  still does not run, restore the image in DRAM and toggle RUN again; if iOS
  is already wedged, reboot. DRAM contains no persistent state.
- A panic on the AP does not damage syscfg, NVRAM or boot firmware; only the
  documented never-write regions are forbidden and none are touched here.

---

## 13. What would falsify the plan

- The live `remap_iop` is non-zero (firmware not linked at VA 0): all image
  offsets shift by that base; the plan is still valid but every offset must
  be rebased.
- `remap_size < 0x88000`: the image window is truncated; the stub/scratch
  offsets must move below the size and the page-table parse must confirm the
  executable mapping covers them.
- The image hash differs from the pristine file *outside* the known runtime
  areas: a different firmware build is running; stop and re-identify.
- `0xa238` is "cold" at flight time: the IOP has not completed a cold boot
  path on this DRAM image; do not warm-restart, use the no-restart attempt
  only.
- The endpoint object for the chosen region is not the class assumed (vtable
  mismatch): re-run the R0 object decode; the setParam params in §7.3 are
  tied to the object layout, not to the endpoint number.

---

## 14. Summary of exact constants

```
SIO wrapper AP base        0x020ae00000
SIO wrapper IOP base       0x0ae00000
AOP wrapper AP base        0x210800000
AOP wrapper IOP base       0x10800000
AP alias offset            0x200000000
AOP identity reg           IOP 0x10800008 -> 0x10e00000   [P]
firmware sha256            408adbb05e75469cbd9c4d94624fd116ae58be5f87cf40b5e495242a83140bcb
firmware size              0x88060
exec mapping               0x1000..0x9eec  attr1 XN=0
data mapping               0xa000..0x88060 attr2 XN=1
stub VA                    0x6d5e  (28 bytes)
trigger patch VA           0x7c32  (4 bytes, BL 0x6d5e = ff f7 94 f8)
scratch VA                 0x86f00
self-test page offset      0x86000 (cookie at +8)
trigger message            ((u64)object_va << 32) | 0x00021f00
                           object 0x2e424 -> 0x0002e42400021f00
setParam base (AOP)        low32 0x0f031f00, data 0x10800
setParam size              low32 0x10031f00, data 0x1000
ack opcode                 0x65
error opcode               0x66
ready message              0x036d0000
mask bit (RX IRQ)          0x1000 at 0x4000/0xc00, clear at 0x4004/0xc04
TX status                  0x4008: bit0 enable, 19:18 error, 17 empty
RX status                  0x4020: bit0 enable, 19:18 error, 17 empty(1)
```

---

## 15. Ledger correction

`A10-WARM-JUMP-LEDGER.md` "Exact next work" item 6 says to read
`0x210800008`. For a SmartIO-originated access that address is in the AP
alias window. The SmartIO firmware addresses the same register at
`0x10800008`. The ledger should be corrected so the flight does not spend its
one decisive shot on the alias. The expected value is identical
(`0x10e00000`) because it is the same register; the alias is only the
fallback experiment.

---

## 16. Probability and the smallest decisive flight

Component probabilities:

| claim | estimate |
| --- | --- |
| T8010 fabric lets the SIO core read the AOP wrapper page | 0.60 |
| patch/trigger/mapper/scratch mechanism works as specified on first try | 0.65 |
| R1 self-test passes (conditional on mechanism) | 0.80 |
| R2 returns exactly `0x10e00000` | **0.35** |
| negative result survivable without a reboot (screen off, no audio) | 0.35 |
| persistent damage | <0.01 |

The two independent risks are the fabric decode (the real question) and the
cache-coherence/one-shot field handling and I-cache state (the engineering
risk). R1 exists to collapse the second risk before spending the first.

**Smallest decisive flight:** one boot, screen off, no audio, with a single
artifact that performs R0 (read-only inventory), then R1 (self-test), then R2
(identity read), and R3/R4 only if R2 passes. The flight is decisive because
the identity register is a known constant on this exact device
(`0x10e00000`, independently proven by the PMP read), and the stub's result
is read from DRAM without any mailbox reply, so there is no ambiguity between
"read succeeded", "read was blocked" and "the reply was lost".

The single most valuable variant if R2 fails with a value other than
`0x10e00000` but the firmware stays alive: repeat R2 with the AP alias page
number `0x210800` (PA `0x210800000`) to distinguish "wrong address space"
from "fabric refusal". Do not do this before the primary target fails.
