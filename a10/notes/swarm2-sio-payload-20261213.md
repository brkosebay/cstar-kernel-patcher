# Swarm lane — smallest SmartIO A7IOP payload for one 36-bit MMIO read

Date: 2026-12-13. Research only: no device, no phone, no source edits, no ledger
edits. Target: iPhone9,3 / D101AP / T8010 (A10), iOS 14.1 **18A8395**,
kernelcache `build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`
(UUID `597E91FD-B237-853B-BAE5-E2E6DEBD2289`).

Evidence tags: **[B]** exact firmware bytes/Ghidra; **[S]** checked-in Linux
driver source; **[D]** exact D101 device tree / Linux DTS; **[M]** existing
device measurement in the ledger; **[I]** inference, not measured; **[U]**
unknown.

## 0. Answer

**Use the 18A8395 firmware `12c9de73…`, not the `fw-d101` file
`408adbb0…`.** The `408adbb0…` blob in `build/iphone7-logs/fw-d101/` is a
different T8010 build; its function boundaries do **not** match lane 4's
`0x1738`/`0x18a6`/`0x25c6`/`0x265a` citations. The exact 18A8395 extraction is
the one whose function layout matches lane 4, and every address below is from
that image.

**Smallest design.** Reuse the firmware's existing opcode-3 mapping path on the
otherwise unused **endpoint 1**. That path already accepts a 32-bit page number
and maps it as a 36-bit LPAE page into the firmware's existing 2 MiB window at
VA `0x03e00000` (L1 index `0x1f`, L2 table `0x2d000`, PTE index 0). The entire
patch is:

| Patch | VA / file offset | Original | Patched |
|---|---:|---|---|
| redirect endpoint-1 param-8 map call | `0x155e` | `00 f0 41 f8` (`bl 0x15e4`) | `08 f0 bf fc` (`bl 0x9ee0`) |
| endpoint-1 attribute selector 2 → 0 | `0x15dc` | `02 20` (`movs r0,#2`) | `00 20` (`movs r0,#0`) |
| 74-byte Thumb cave in executable padding | `0x9ee0..0x9f29` | 74 zero bytes | see §4.2 |

No replacement page tables, no new stack, no relocation, no mailbox
reimplementation. The firmware's own mapper builds the Device PTE
`low=0x10800603`, `high=0x00040002` for PA `0x210800000`; the cave performs one
32-bit `ldr` from VA `0x3e00008` and writes the value to ordinary DRAM at
`firmware_dma+0x88084`, with sentinel `0x314f4953` at `firmware_dma+0x88080`.

**Flight.** Two mailbox messages on endpoint 1: parameter 9 with size
`0x1000`, then parameter 8 with page number `0x210800`. Each expects opcode
`0x65`. A passing flight returns `0x10e00000` (AOP wrapper identity). Expected
probability **≈25 % (20–35 %)**; clean negative ≈65 %; AP panic <2 %; the
payload/loader mechanics themselves are ≈90–95 % reliable.

**"Restored scratch write" in this design** means the DRAM result store: the
payload writes the sentinel and result into the firmware buffer's scratch line
(`0x88080`/`0x88084`), and the host restores both words to zero after reading
them (or reloads the firmware). The payload issues **no MMIO write**; the only
device transaction is the one 32-bit read. A same-value MMIO write is a later
rung (R3) and is not part of this flight.

## 1. Exact artifacts and the firmware-file correction

### 1.1 Exact 18A8395 firmware

Extract from the exact kernelcache (the output path must not exist):

```sh
PYTHONPATH=build/orchard-0.4/publish-final/orchard/src \
python3 build/orchard-0.4/publish-final/orchard/src/orchard/apple/smartio.py \
  build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3 \
  /tmp/t8010-smartio-18A8395.bin
```

Result **[B]**:

- bundle `com.apple.driver.AppleT8010SmartIO`, section `__DATA,__firmware`;
- kernel file offset `36,380,672`; size `557,152` (`0x88060`);
- SHA-256 `12c9de73040d8f39ecc0156361536b80f57595549cd9c6b5e70085b85a6d4fdb`.

### 1.2 The wrong file

`build/iphone7-logs/fw-d101/lib/firmware/apple/t8010-smartio.bin`
(SHA-256 `408adbb05e75469cbd9c4d94624fd116ae58be5f87cf40b5e495242a83140bcb`)
is a different build. It shares the entry/MMU skeleton but not the function
layout: e.g. its endpoint-1 handler is at `0x1506`, while the exact 18A8395
handler is at `0x1500`; its LPAE builder is `0x1744`, while the exact one is
`0x1738`. Lane 4's `0x1738`/`0x18a6`/`0x25c6`/`0x265a` addresses are correct
for `12c9de73…`. Do not mix the two images.

The local `fw-j71b` file has a third hash
(`85c32430f140a12d18a74f20dce520bb7266ae64ba20b20c67223c6f50047f6e`); it is
also not the D101 18A8395 image.

### 1.3 Exact 18A8395 function map used below **[B]**

| VA | Role |
|---:|---|
| `0x1040` | ARM reset entry: VBAR=`0x1000`, banked stacks, SCTLR C/I/Z, CPACR, FPEXC |
| `0x1500` | endpoint-1 handler (Thumb): opcode 3 params 9/8 |
| `0x152e` | param sub-handler: `9` → `0x1606`, `8` → `0x15e4` |
| `0x1584` | endpoint-1 init: object `0xb000`, map object `0xb098`, attr selector `0xb0d8=2` |
| `0x15e4` | generic "map this PA" helper |
| `0x1606` | generic "set map size" helper |
| `0x161e` | map callback: validate size/PA, install PTE, clean VA range |
| `0x167c` | map-object allocator |
| `0x1738` | LPAE descriptor builder (`0xd000` L1, `0xe000` L2) |
| `0x18a6` | locked map wrapper, returns mapped VA |
| `0x19de` | L2 table allocator |
| `0x1ada` | image mappings: `0x1000..0xa000` executable, `0xa000..0x89000` RW/XN |
| `0x1b4e` | enable MMU + main loop |
| `0x3c94` | `MAIR0=0x4ffff404`, `MAIR1=0`, `TCR=0x80800102`, `TTBR0=0xd000`, SCTLR.M |
| `0x3dba` | `TLBI VAE1` (`mcr p15,0,r0,c8,c6,1`) |
| `0x5eca` | panic path sends opcode `0x6a` to the AP |
| `0x6abc` | data-abort handler: print, send `0x6a`, reinit, WFI forever |
| `0x69e8` | firmware panic (non-abort) |

Ghidra: shared `:8796`, project directory
`build/ghidra-iphone7-sio-18A8395` (project
`t8010-smartio-18A8395_ghidra_mcp`), program `t8010-smartio-18A8395.bin`.
Existing `:8795` serves the wrong `408adbb0…` file.

## 2. Execution model

### 2.1 AArch32 mode

**[B]** The image is ARMv7-A AArch32, not AArch64:

- reset vector `0x0`: ARM `b 0x1040`; the other seven ARM vectors at `0x4..0x1c`
  spin.
- `0x1040` runs in ARM/SVC, sets `VBAR=0x1000`, loads the IRQ/FIQ/ABT/UND/SVC
  stacks, clears the async-abort bit, sets `SCTLR.C|I|Z` (`0x1804`), sets
  `CPACR=0xf00000`, `FPEXC=0x40000000`, then calls the cold-init path and
  never returns.
- C code and the endpoint handlers are Thumb-2. The cave is Thumb.
- SVC stack top is `0x88060` (literal at file offset `0x1104`); it grows down.
  The scratch chosen below is at `0x88080`, **above** the initial SP and in a
  different cache line from the live stack top (`0x88040` line).

### 2.2 LPAE tables and attributes

**[B]** `FUN_00003c94`:

```text
MAIR0 = 0x4ffff404   ; Attr0=0x04 Device-nGnRE, Attr1=0xf4 Normal WB,
                     ; Attr2=0xff Normal WB, Attr3=0x4f
MAIR1 = 0
TCR   = 0x80800102   ; EAE=1, T0SZ=2 -> 1 GiB TTBR0 walk
TTBR0 = 0xd000       ; 512-entry, 8-byte L1 table
TLBIALL
SCTLR.M = 1
```

- L1 table `0xd000`; L2 tables at `0xe000 + (VA>>21)*0x1000`.
- Image mapping 1: VA `0x1000`, size `0x8edc` → 9 pages, PA `0x1000`,
  mapper mode 1 → descriptor `0x68b`: MAIR AttrIdx2 (Normal WB), AP=10
  read-only, XN=0. It rounds to `0x1000..0xa000`, so the zero padding at
  `0x9edc..0xa000` is executable.
- Image mapping 2: VA `0xa000`, size `0x7e060` → 127 pages, PA `0xa000`,
  mapper mode 2 → descriptor `0x60b`: MAIR AttrIdx2 (Normal WB), AP=00 RW,
  XN=1. It rounds to `0xa000..0x89000`, so the page `0x88000..0x89000` is
  writable even though the image ends at `0x88060`.
- A7IOP register mapping (`FUN_00006196`): VA `0xae00000` → 36-bit PA
  `0x20ae00000`, 2 MiB block, mapper mode 0 → descriptor `0x603`: MAIR AttrIdx0
  (Device-nGnRE), AP=00 RW, XN=1. This is the firmware's own proof that the
  36-bit Device *block* path works. The flight's 4 KiB page at VA `0x3e00000`
  uses the slow page path into the allocated L2 table `0x2d000`; R1 is the
  first test of that path at a VA above 2 MiB.

Note on naming: the firmware's 2 MiB-aligned fast path writes an L1 entry with
bits `[1:0]=01` and PA `[31:12]` in the low word; that is the firmware's own
table convention, not a standard ARM L1 1 GiB block. The 4 KiB page path used
by the flight is the standard LPAE page descriptor (`0x603`/`0x400002`) under
an L1 table descriptor (`0x2d003`). "LPAE" in this document refers to the page
path the flight actually exercises.

### 2.3 Caches

**[B]** `SCTLR.C/I` are on. The mapper's `FUN_00001738` writes the PTE, calls
`FUN_00003dba(VA)` (`TLBI VAE1`), then DSB/ISB. The map callback `0x161e`
then executes `DCCIMVAC` over the mapped VA range (`0x1666..0x166e`). For a
Device mapping that maintenance is architecturally a no-op (no cache line)
**[I]**; it is left in place in the primary design. If the flight shows a
fault at that instruction, the contingency is the 2-byte skip
`0x1664: 04 d9 → 04 e0` (branch over the loop); do not apply it pre-emptively
because it also removes the clean for the normal shared-region mappings.

The cave must publish its DRAM scratch. It executes `DCCIMVAC` on the scratch
line `0x88080`, then `DSB`, after the sentinel store and again after the result
store. The AP reads through the SIO's coherent firmware mapping after
`dma_sync_single_for_cpu(..., DMA_FROM_DEVICE)`.

### 2.4 Mailbox, wake, and ack

**[S][D]** AP-side A7IOP base is PA `0x20ae00000`, size `0x10000`; the shim is
`0x20a000000`, size `0x2000`. `apple_sio_regs_v2`:

| AP offset | Register |
|---:|---|
| `+0x08/+0x10` | remap AP low/high (driver writes the firmware DMA address) |
| `+0x18/+0x20` | remap IOP low/high (driver writes 0) |
| `+0x28/+0x30` | remap size |
| `+0x38` | remap enable |
| `+0x44` | CPU control, bit 4 `CPU_RUN` |
| `+0x4000+0x00/0x04` | mask set/clear |
| `+0x4008/0x4010` | TX status / TX message |
| `+0x4020/0x4038` | RX status / RX message |

Message encoding (`linux/soc/apple/sio.h`): `endpoint[7:0]`,
`tag[15:8]`, `opcode[23:16]`, `parameter[31:24]`, `data[63:32]`.

Wake is the normal driver path **[S]**:
`REMAP_IOP=0`, `REMAP_SIZE=ALIGN(fw,4K)=0x89000`, `REMAP_AP=firmware_dma`,
`REMAP_ENABLE=1`; mask/unmask; timebase; `CPU_RUN=1`; wait for READY
(endpoint 0, tag 0, opcode `0x6d`, parameter 3) for 5 s; then ten setup
commands (endpoint 0/3) with expected opcode `0x65`. The endpoint-1 flight
runs only after those setup commands complete.

The firmware's IOP-side view of the same block is VA `0xae00000`
(PA `0x20ae00000`); its TX/RX wrapper registers are `0xae00bb0`/`0xae00b98`
and its TX-empty status is `0xae00ba0` bit 16. The AP mailbox FIFO bridges
these; do not touch the IOP-side addresses from the AP.

No separate "wake" message is needed for this flight: the SIO is already
awake and running. Do **not** send opcode 4 (the iOS suspend/stop message); it
parks the firmware in a WFI loop.

## 3. The existing mapper and the free endpoint 1

### 3.1 Endpoint 1 is unused on Linux

**[B][S]** Endpoint objects are created by `FUN_00006dae(obj, endpoint)` and
linked; the dispatch table is indexed by the message endpoint byte. The exact
18A8395 objects are:

| Endpoint | Object | Handler |
|---:|---:|---|
| 0 | `0x2e388` (DMA/control) | `0x7b9a` → `0x7c4c` (opcode 3 params `0x0f/0x10/0x1a/0x1b/0x01/0x02/0x0b/0x0c`) |
| 1 | `0xb000` | `0x1500` (opcode 3 params 9/8) |
| 2 | `0x800fc` | `0x8eb6` (opcode 3 params 5/6/7/0x11/0x12) |
| 3 | `0x2e56c` | `0x80c4` (opcode 3 params 0x0d/0x0e) |

The Linux driver uses endpoints 0 and 3 for the ten setup commands
(`endpoints = {0,0,0,0,3,3,0,0,0,0}`) and the DMA child's channel ranges
(`0x14..0x1b`, `0x28..0x31`, `0x3c..0x4d`). **Endpoint 1 is not used by the
Linux driver at all.** That makes it the clean, isolated flight surface. On
iOS, endpoint 1 may carry control traffic; do not assume it is free there.

The endpoint-1 vtable at `0x9d08` is
`0x7d35, 0x6e1b, 0x1501, 0x6e1d`; the third word is the Thumb handler
`0x1500`. The dispatch call is `(*(vtable+8))()`.

### 3.2 Endpoint-1 map object and VA window

**[B]** `FUN_00001584` creates endpoint 1 and its map object:

```text
object 0xb000   vtable 0x9d08
map object 0xb098
  +0x00  table pointer 0x9d20
  +0x04  low PA             (set by param 8)
  +0x08  high PA            (set by param 8)
  +0x0c  size in bytes      (set by param 9)
  +0x10  returned VA        (set by map callback)
  +0x14  mapped flag
  +0x18  map allocator (0xb0b0)
  +0x40  attribute selector (0xb0d8) = 2 initially
```

`FUN_0000167c(&0xb0b0, 1, 0x200000, 0, 0, 6)` allocates a 2 MiB window from
the global top VA `DAT_0xa008 = 0x04000000`:

```text
window VA   = 0x04000000 - 0x00200000 = 0x03e00000
L1 index    = 0x03e00000 >> 21 = 0x1f
L1 entry    = 0xd000 + 0x1f*8 = 0xd0f8 -> 0x0002d003 after boot
L2 table    = 0xe000 + 0x1f*0x1000 = 0x2d000
PTE index   = (0x03e00000 >> 12) & 0x1ff = 0
PTE address = 0x2d000
```

Both `0xd0f8` and `0x2d000` are zero in the fresh image; the boot allocator
writes the L1 entry, and the 74-byte cave does not touch either.

### 3.3 Exact PTE for the AOP wrapper page

**[B]** Param 8 data = `PA >> 12` = `0x210800000 >> 12 = 0x210800`. The
handler at `0x152e` splits it:

```text
low  = 0x210800 << 12 = 0x10800000   (low 32 bits)
high = 0x210800 >> 20 = 0x00000002   (PA[35:32])
```

The mapper's `FUN_00001738` combines `PFN = (low >> 12) | (high << 20) =
0x210800`, and for attribute selector 0 emits:

```text
PTE low  = 0x603 | ((0x210800 << 12) & 0xffffffff) = 0x10800603
PTE high = 0x400000 | (0x210800 >> 20)            = 0x00040002
```

Decode:

- bits `[1:0] = 11`: L3 page descriptor;
- `AttrIdx = 0` → MAIR0 byte 0 `0x04` = **Device-nGnRE**;
- AP = `00` → read/write at EL1 (the firmware runs SVC), no EL0 access;
- AF = 1; SH = 2 (outer shareable, ignored for Device);
- XN = 1 (high bit 22 `0x400000`), so the page is never executable;
- PA bits `[39:32] = 0x02`, PA `[31:12] = 0x10800` → PA `0x210800000`.

This is the same Device class the PMP payload used
(`low=0x10800447`, `high=0x00600002` in
`docs/kpp/experiments/a10-pmp-postwake-mmio-20261210.md`), with AttrIdx0
instead of AttrIdx1 and no PXN bit. For a data read the difference is
irrelevant.

The mapped VA returned by `FUN_000018a6` is `0x03e00000`; the cave reads
`VA+8 = 0x03e00008` → PA `0x210800008`.

### 3.4 Why not endpoint 0/2/3

- Endpoint 0's map objects (`0x2e424`, `0x2e008`) are already consumed by the
  driver's setup (`ep0_general`, `desc1`); they are one-shot and refuse a
  second mapping.
- Endpoint 2's objects (`0x871a0`, `0x871e4`) are the shared SPI/aux regions.
- Endpoint 3's object (`0x2ea20`) is the aux region.
- Only endpoint 1's object is untouched and its window/table is deterministic.
- Its default attr selector is 2 (Normal WB), which is why the 2-byte patch to
  0 is required; a Normal-WB mapping of MMIO would be cacheable and would not
  prove a device read.

## 4. Patch design

### 4.1 Patch sites

**[B]** All offsets are file offset = firmware VA (the image is loaded at IOP
VA 0 by the AKF remap).

| Offset | Original | Patched | Meaning |
|---:|---|---|---|
| `0x155e` | `00 f0 41 f8` | `08 f0 bf fc` | endpoint-1 param-8 `bl 0x15e4` → `bl 0x9ee0` |
| `0x15dc` | `02 20` | `00 20` | endpoint-1 map attr `2` → `0` (Device-nGnRE) |
| `0x9ee0..0x9f29` | 74 × `00` | cave | one read + sentinel/result |

No other byte changes. The patched image differs at 73 byte positions (80
bytes are written, but some cave bytes are already zero).

### 4.2 Cave bytes and disassembly

**[B]** Cave at `0x9ee0`, 74 bytes (`0x4a`):

```text
30b5 f7f77ffb f8b1 4bf2a804 c0f20004 2468 c4b1
48f28005 c0f20805 44f65313 c3f24f13 2b60
48f28000 c0f20800 07ee3e0f bff34f8f
a368 6b60 07ee3e0f bff34f8f
0120 00e0 0020 30bd
```

```text
9ee0  b530        push  {r4, r5, lr}
9ee2  f7f7 7ffb   bl    0x15e4          ; original map helper
9ee6  f8b1        cbz   r0, 0x9f28      ; already mapped -> fail
9ee8  4bf2 a804   movw  r4, #0xb0a8     ; map object + 0x10
9eec  c0f2 0004   movt  r4, #0
9ef0  2468        ldr   r4, [r4]        ; returned mapped VA
9ef2  c4b1        cbz   r4, 0x9f26      ; no VA -> fail
9ef4  48f2 8005   movw  r5, #0x8080
9ef8  c0f2 0805   movt  r5, #8         ; 0x88080 scratch
9efc  44f6 5313   movw  r3, #0x4953
9f00  c3f2 4f13   movt  r3, #0x314f    ; 0x314f4953 "SIO1"
9f04  2b60        str   r3, [r5]        ; sentinel before the read
9f06  48f2 8000   movw  r0, #0x8080
9f0a  c0f2 0800   movt  r0, #8
9f0e  07ee 3e0f   mcr   p15,0,r0,c7,c14,1  ; DCCIMVAC scratch line
9f12  bff3 4f8f   dsb   sy
9f16  a368        ldr   r3, [r4, #8]    ; one 32-bit Device read
9f18  6b60        str   r3, [r5, #4]    ; result at 0x88084
9f1a  07ee 3e0f   mcr   p15,0,r0,c7,c14,1  ; publish result line
9f1e  bff3 4f8f   dsb   sy
9f22  0120        movs  r0, #1
9f24  00e0        b     0x9f28
9f26  0020        movs  r0, #0
9f28  30bd        pop   {r4, r5, pc}
```

The sentinel is published **before** the read. Therefore:

- sentinel=`0x314f4953`, result=`0x10e00000` → read reached the AOP wrapper;
- sentinel=`0x314f4953`, result=`0` → the read faulted or hung;
- sentinel=`0` → the map/cave never ran (map rejected or firmware panicked
  before the sentinel).

The cave never writes to the mapped page; the only data transaction to it is
the single `ldr`. (The mapper's `DCCIMVAC` over the mapped VA is a
cache-maintenance operation and a no-op for Device memory.) This is essential:
the AOP page is not written.

### 4.3 Register preservation, stack, relocation

- Cave entry at `0x155e` has `r0=0xb098`, `r1=low`, `r2=high`; `r4`=message
  pointer, `r5`=handler object. The cave pushes `r4,r5,lr` and restores them,
  so the caller's `r4/r5` survive. `r0-r3/r12` are caller-saved.
- It calls the original `FUN_000015e4`, which preserves `r4-r11/lr` per AAPCS.
- On success it returns `r0=1`; the caller at `0x1562` sees success and sends
  opcode `0x65`. On map failure it returns `r0=0`, the caller sends `0x66`
  (parameter 3), and the AP request completes with `-EIO`.
- Stack use: 12 bytes below the SVC SP `0x88060`; the scratch at `0x88080` is
  above the SP and in a different cache line.
- Relocation: none. The firmware is loaded at IOP VA 0; all constants
  (`0xb0a8`, `0x8080`, `0x15e4`, `0x9ee0`) are absolute and match the image's
  own non-relocatable layout. Patch file offset = VA.
- The cave is in the executable page `0x9000..0xa000` (mapper mode 1,
  descriptor `0x68b`, read-only, XN=0), four bytes after the cold-init table
  `0x9eb0..0x9edc`. It is not referenced by any table or literal.

### 4.4 Cache publication and scratch

- The cave's `DCCIMVAC` targets line `0x88080..0x880bf`. The live SVC stack top
  is `0x88060` in line `0x88040..0x8807f`; the two lines do not overlap.
- `DSB` after each clean orders the maintenance before the AP read.
- The AP reads `firmware_dma+0x88080` (sentinel) and `+0x88084` (result) after
  `dma_sync_single_for_cpu(sio->dev, pa, 8, DMA_FROM_DEVICE)`. The firmware
  buffer was allocated with `dma_alloc_coherent`, so this is the correct
  coherency seam.
- The scratch's original content is zero (`memset(buffer,0,size)` in
  `apple_sio_start`; `size=0x89000`). Restore by writing zeros to both words
  (and `dma_sync_single_for_device`) or by reloading the firmware; the buffer
  is freed/reallocated on driver unbind.

### 4.5 Patched hash and exact restore

Patched image **[B]**:

- size `0x88060`;
- SHA-256 `41f2a897125b45e6199bc581d84bdb030cbf271da6f3787c3c55eab555562480`.

Restore:

```text
0x155e: 08 f0 bf fc -> 00 f0 41 f8
0x15dc: 00 20       -> 02 20
0x9ee0..0x9f29:     -> 74 zero bytes
```

After restore, SHA-256 must be
`12c9de73040d8f39ecc0156361536b80f57595549cd9c6b5e70085b85a6d4fdb`.
The 18A8395 blob is not modified in place on disk during the flight if the
test loads it from a private path; the driver reads the `firmware-name` DT
property, so point a test overlay at a private file or temporarily replace the
file. Do not leave a patched `/lib/firmware/apple/t8010-smartio.bin` behind.

## 5. Mailbox sequence and harness

### 5.1 Exact messages

After the driver's READY and ten setup commands, send two
`apple_sio_request()` calls on **endpoint 1**:

| Step | API | Message (tag 1) | Expected ack |
|---:|---|---|---|
| 1 | `apple_sio_request(sio,1,3,9,0x1000,0x65,...)` | `0x00001000_09030101` | `0x00000003_00650101` |
| 2 | `apple_sio_request(sio,1,3,8,0x210800,0x65,...)` | `0x00210800_08030101` | `0x00000003_00650101` |

- The driver allocates the lowest free tag on endpoint 1; since endpoint 1 has
  no other traffic, that is tag 1. The ack echoes endpoint 1/tag 1.
- Step 1 sets the map size (`FUN_00001606`); its callback runs with low/high
  zero and returns without mapping, then the handler acks `0x65`.
- Step 2 sets low/high (`FUN_000015e4`), invokes the patched cave, maps the
  page, reads, stores, and acks `0x65`.
- Timeout: 1000 ms is ample; the firmware completes the map/read in
  microseconds. Use `msecs_to_jiffies(1000)`.

### 5.2 Harness and scratch read

A temporary test module can avoid any driver source edit:

1. Iterate platform devices for `of_device_is_compatible(dev->of_node,
   "apple,t8010-sio")`; `sio = dev_get_drvdata(dev)` (the driver stores the
   opaque `struct apple_sio *` there). The test module must be GPL because
   `apple_sio_request` is `EXPORT_SYMBOL_GPL`. If the SIO device is not bound
   yet, run the flight from a delayed work item after probe.
2. Map the `a7iop` resource with `devm_ioremap` (not
   `devm_ioremap_resource`, which would collide with the driver's region
   request), read `+0x08/+0x10` to get
   `firmware_dma = lo | ((u64)hi << 32)`. This is the same value the driver
   wrote to the AKF remap and is the AP PA of the firmware buffer. If those
   registers read back zero on this silicon, log `firmware_dma` once from the
   driver probe as a test-only fallback.
3. `scratch_pa = firmware_dma + 0x88080`.
4. `apple_sio_set_notify(sio, 0, cb, ctx)` to capture the panic-path
   `0x6a` message.
5. Send the two requests; on success
   `dma_sync_single_for_cpu(dev, scratch_pa, 8, DMA_FROM_DEVICE)` then read
   `phys_to_virt(scratch_pa)` and `+4`.
6. On failure, read the same words anyway (the sentinel is published before
   the fault), then unbind the driver.

The test module must not use `ioremap` on the scratch (it is RAM);
`phys_to_virt` on the DMA-coherent linear-map page is valid. If the kernel
returns a DMA address that is not in the linear map (CMA/remap), use
`memremap(scratch_pa & PAGE_MASK, PAGE_SIZE, MEMREMAP_WB)` and still call
`dma_sync_single_for_cpu` on the DMA address before reading; arm64 caches are
PIPT, so the sync invalidates the alias. The fixed-scratch design is the
smallest; a test-owned coherent result page would require a runtime destination
field in the cave and a second mapping.

### 5.3 Error taxonomy

| Wire event | Meaning | AP request result |
|---|---|---|
| opcode `0x65`, endpoint 1/tag 1 | map/read returned | success |
| opcode `0x66`, parameter 3, endpoint 1/tag 1 | handler rejected (already mapped, size 0, cave returned 0) | `-EIO` |
| opcode `0x6a`, endpoint 0/tag 0 | firmware panic/data abort; sent 0x6a and WFI | request times out; notify captures `0x6a` |
| no message, timeout | firmware hung on the bus or did not run | timeout; sentinel tells whether the cave started |

The panic `0x6a` is not matched to the endpoint-1 request (endpoint/tag 0), so
the request always times out in that case. The notify callback is the reliable
way to distinguish a fault from a hang.

## 6. Minimal flight ladder

The ladder is fail-closed; do not skip a rung. Each rung needs a fresh
firmware load because the endpoint-1 map object is one-shot.

### R0 — boot and setup

- Load the patched blob (based on `12c9de73…`; patched hash `41f2a897…`);
  rebind the SIO driver (or boot).
- The exact sysfs name is the SIO platform device (DTS node
  `dma-controller@20ae00000`); list
  `/sys/bus/platform/drivers/apple-sio/` rather than guessing.
- Expect: `SmartIO firmware ready`; all ten setup commands complete; no
  timeout/error in dmesg.
- Failure: the patch is wrong or the firmware file is the wrong build. Revert
  and compare the hash.

### R1 — DRAM self-test (mapper/cave proof)

- Test module allocates a 4 KiB coherent page, writes `0xdeadbeef` at offset 8,
  `dma_sync_single_for_device`, sends param 9 `0x1000` and param 8 with
  `PFN = dma >> 12`.
- Expect sentinel `0x314f4953`, result `0xdeadbeef`.
- Optional diagnostic readback: the L1 entry at `firmware_dma+0xd0f8`
  (expect `0x0002d003`) and the PTE at `firmware_dma+0x2d000` (expect
  `0x603 | (dma & 0xfffff000)`, high `0x400000 | (dma >> 32)`). A zero L1
  or PTE readback is **not** a failure: the mapper writes the tables with
  Normal WB and does not clean those lines to PoC, so the IOP D-cache may
  still hold them. The data result is the primary proof; the table readback is
  only a diagnostic.
- This proves the endpoint-1 object, the mapping/read path, the cave, the
  cache publication, and the AP scratch read. The attr-0 Device PTE is
  confirmed by the optional table readback, or by R2's Device-sensitive
  behavior; R1's DRAM data alone would also pass with a Normal-WB mapping.
- Failure modes: map rejected (`-EIO`, sentinel 0), firmware panic (`0x6a`,
  sentinel 0), wrong result or table (mapper/cave bug).

### R2 — AOP identity read (the discriminator)

- Fresh load; send param 9 `0x1000`, param 8 `0x210800`.
- Expect sentinel `0x314f4953`, result `0x10e00000`.
- A fault/hang with the sentinel set is a clean negative for the SIO → AOP
  wrapper path. Do not retry variants in the same boot; reload and inspect.
- Only a passing R2 promotes a CPU-private read (EDITR/IORVBAR) or a
  same-value write rung. A different-value write is forbidden until a
  same-value read-back passes.

### R3 (not part of this flight)

If R2 passes, the next distinct questions are:

1. a same-value write + read-back to a writable word in the same page (do not
   assume the identity word itself is writable);
2. CPU-private read (CPU0 IORVBAR/EDSCR) through the same mapped page;
3. only then a same-value protected write and a different-value write.

Each is a separate firmware reload and a separate risk decision. R2 does not
prove any of them.

## 7. Failure recovery

| Failure | Detection | Recovery |
|---|---|---|
| Patched blob does not boot | no READY; driver times out after 5 s | revert hash; rebind; no AP impact |
| Map rejected | `-EIO`; sentinel 0 | check param 9 sent once; reload (object is one-shot) |
| MMIO read faults | `0x6a` notify; sentinel set; result 0 | read scratch, then unbind/rebind; if the SIO CPU stays wedged, reboot Linux |
| MMIO read hangs | no `0x6a`; timeout; sentinel set; result 0 | classify as bus hang/inconclusive; unbind; if unbind hangs, reboot |
| AP panic | panic log | capture; do not retry; the record identifies the address/requester |
| SIO CPU wedged | CPU_RUN remains set; rebind fails `-EBUSY` | `apple_sio_stop` writes CPU_RUN=0; if the bus is hung, power-cycle the `ps_sio` domain or reboot |

The SIO is a separate IOP. A firmware data abort is contained: the firmware
prints, sends `0x6a`, reinitializes its state, and WFI-loops. The AP remains
alive. The expected AP-visible symptom is a 1 s request timeout, not a panic.
An AP panic is a strong negative; stop and inspect before any retry.

Do not leave the patched blob installed. Restore the exact
`12c9de73…` file and verify its hash before the next boot.

## 8. Probability

Engineering priors, conditional and not independent:

| Event | P | Basis |
|---|---:|---|
| Patched blob boots; READY + setup | 0.95 | only cold-init attr + unused-padding cave + endpoint-1 BL; driver path unchanged |
| Endpoint-1 param 9/8 accepted | 0.98 | exact object/table; one-shot semantics measured in code |
| R1 DRAM self-test returns the pattern | 0.95 | Device PTE + cave + cache publication; no foreign fabric |
| R2 read reaches the AOP wrapper | 0.30 | SIO is a DART-less A7IOP, but the AOP wrapper is a different port/firewall class; PMP can read it, GFX cannot |
| R2 returns `0x10e00000` | 0.28 | identity stable if the read reaches |
| Clean negative (fault/hang, AP alive) | 0.65 | separate IOP; firmware abort path is contained |
| AP panic | <0.02 | no CPU-private PIO aperture; foreign read only |
| **Overall R2 pass** | **≈0.25 (0.20–0.35)** | product of the above |

The dominant unknown is **the fabric port**, not the payload. R1 exists to
remove the payload/mapper uncertainty before R2 spends the flight on that
unknown. A passing R2 would raise the requester-path confidence but would not
by itself raise the warm-jump probability: a true protected write still needs
AMCC/CTRR admission and a pre-lock control point.

## 9. Reusing the firmware mapper vs a replacement payload

| Property | Reuse (this design) | Replacement payload |
|---|---|---|
| Patch size | 4 + 2 + 74 = 80 bytes | ≈200–400 bytes |
| Page tables | existing `0xd000`/`0x2d000` | must build/walk tables or reuse TTBR0 |
| TLB/cache maintenance | existing `TLBI VAE1` + `DSB/ISB`; cave adds `DCCIMVAC` | must implement |
| Stack | 12 bytes on the existing SVC stack | own stack or careful inherited SP |
| Relocation | none (absolute VA 0 image) | none or explicit relocation |
| Mailbox | existing driver `apple_sio_request` and ack matching | same, but more code to trigger |
| Risk | small, isolated endpoint 1; only unused padding | higher: table/TTBR/stack/cache state |
| Benefit | none lost: the mapper already emits Device/36-bit PTEs | only if the mapper were unsuitable, which it is not |

The firmware mapper is already exercised by the Linux driver's shared-region
setup (`ep0_general`, `desc1`, SPI/aux). R1 reuses that same code path with a
different PA/attr. A replacement payload would re-implement a mechanism that
is already proven in the same binary.

## 10. What this proves and does not prove

**Proves if R2 passes:**

- the SmartIO A7IOP core can issue a 32-bit Device read that reaches the AOP
  wrapper identity register at PA `0x210800008`;
- the firmware's 36-bit LPAE Device mapping works for a foreign peripheral PA,
  not only for its own register block;
- the requester path is not blocked by the SIO's own MMU/AKF remap.

**Does not prove:**

- that a write to the same or any protected address is admitted (AMCC/CTRR is
  a separate check; GFX mode 54 was rejected by address, not by requester);
- that the CPU-private aperture (EDITR/IORVBAR) is reachable; that is a
  different port/firewall question;
- that a passing Linux flight transfers to iOS. The same firmware blob is in
  the iOS kernelcache, but delivering the patch to the running iOS SmartIO
  (finding its buffer, cleaning the IOP cache, or forcing a reload) is a
  separate mechanism;
- that the SIO can act in the pre-KTRR sleep/reset window. The existing
  `swarm2-sio-sleep-reset` analysis puts that at 1–2 % independent of this
  read.

**A negative R2 is also useful:** a data abort/`0x6a` with the sentinel set
closes the SIO → AOP-wrapper read path for this firmware/SoC, leaving the PMP
as the only proven reader and redirecting the warm-jump work to the boot-chain
lanes.

## 11. Artifacts consulted

- `docs/kpp/A10-WARM-JUMP-LEDGER.md` — item 6, lane 4, measured state.
- `docs/kpp/experiments/a10-pmp-postwake-mmio-20261210.md` — exact LPAE
  Device descriptor and PMP mapper geometry.
- `docs/kpp/research/swarm2-other-iop-route-20261213.md` — SIO candidate
  matrix and 25–40 % prior.
- `docs/kpp/research/swarm2-sio-sleep-reset-20261213.md` — SIO power/sleep
  timing (not the flight surface).
- `docs/kpp/research/swarm2-master-firewall-audit-20261213.md` — requester
  port vs descriptor.
- `build/orchard-linux-pr-gpio/drivers/soc/apple/apple-sio-core.c` — mailbox,
  remap, READY/setup, `apple_sio_request`, stop.
- `build/orchard-linux-pr-gpio/include/linux/soc/apple/sio.h` — message
  fields, endpoints, tags, DMA pdata.
- `build/orchard-linux-pr-gpio/arch/arm64/boot/dts/apple/t8010.dtsi` — SIO
  `reg` `0x20ae00000` + shim, interrupts, firmware name.
- `build/kc/iphone7/dt/d101.json` — D101 `arm-io/sio` node.
- Exact 18A8395 firmware
  `/tmp/t8010-smartio-18A8395.bin` (regenerate with `smartio.py`;
  SHA-256 `12c9de73…`), Ghidra `:8796`, project directory
  `build/ghidra-iphone7-sio-18A8395`, program `t8010-smartio-18A8395.bin`.
- Patched test image `/tmp/t8010-smartio-18A8395-patched.bin`
  (SHA-256 `41f2a897…`), not installed anywhere.
