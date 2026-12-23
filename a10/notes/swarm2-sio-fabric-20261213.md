# SmartIO (A7IOP) requester and fabric permissions for the A10 warm jump

Date: 2026-12-13. Research only: no device, no source or ledger edits.
Target: iPhone9,3 / D101AP / T8010 / iOS 14.1 18A8395.
Lane: swarm2, SmartIO A7IOP requester/fabric.

Evidence tags: **[M]** device measurement already in the ledger or a receipt;
**[B]** read in a local binary/source (shared Ghidra or exact firmware);
**[D]** live/stock device tree; **[I]** inference, not measured; **[O]** open,
needs a device flight.

---

## 0. Verdict

1. **SmartIO is a fully AP-controlled, DART-less A7IOP with a real 36-bit LPAE
   mapper and raw-PA DMA.** It is not a peripheral-only engine: its core maps
   arbitrary 36-bit physical pages with its own MMU, and its DMA descriptors
   carry `{addr_lo, addr_hi, length}` with no SID/IOVA translation. The only
   hardware translation on its core path is a single low boot remap window that
   covers the firmware image; addresses above that window pass through to the
   AP bus untranslated. This is established from the exact 18A8395 firmware and
   the Linux driver, not inferred from the ADT alone.
2. **Its reach to AP peripheral MMIO is likely (~65%), but its reach to the
   CPU-private PIO aperture is the real question (~45%).** The measured
   differential is by *physical master port*: the PMP/AOP (A7IOP) reach CPU0
   EDSCR and RVBAR; Fender/GFX (external accelerator) is rejected at the L2C
   PIO map. SmartIO is an A7IOP of the same V2 block as AOP, but it is a
   different instance with an OS-loaded audio role. No measurement yet places
   it on either side of that gate. The sibling SIO sleep/reset lane
   (`swarm2-sio-sleep-reset-20261213.md`) adds a second, independent limit: the
   SIO core is very likely unpowered and not executing during S2R, and in the
   CPU0-only-reset variant it has no trigger and no writable target. That lane
   puts the end-to-end SmartIO redirect at **1–2%**.
3. **The warm-jump writes are gated by locks, not only by the fabric.** RVBAR
   (IORVBAR) is programmed by iBoot, not XNU, and reads locked (`0x...001`) in
   every measured state. XNU's own `IOPMGR.h` says `enableCPUCore(entry_pa)` is
   not honored on Apple Silicon because "RVBAR_EL1 is programmed by iBoot"
   **[B]**; `cpu.c` calls `PE_cpu_start(cpu_id, NULL, NULL)` with no entry
   **[B]**. The A9 CPU1 experiment shows the lock and base survive a CPU
   power-down + PMGR start. AMCC configuration is presumed ROM-locked. The AOP
   SRAM rejects a PMP-originating write (`status=0x13`). EDITR injection is
   refused by the A10 core. SmartIO does not create a new unlock; it can only be
   a different writer into an already-open window.
4. **Minimum redirect write, if the window exists:** one 32-bit store to
   `0x202050000` of `(m1n1_vectors_pa & 0xfffffffe) | 1`. The RVBAR high word
   observed awake is `0x01020008` (PA bits `0x8` plus control), so an m1n1
   vector in `0x8_00000000..0x8_ffffffff` needs no high-word change. A second
   store to `0x202050004 = 0x01020008` is needed only if the high word is also
   cleared by the reset.
5. **Best role for SmartIO in this program:** the cheapest *read* discriminator
   that settles whether a third A7IOP instance inherits the PMP/AOP CPU-private
   admission. It is not a standalone redirect. The decisive ladder is
   AOP-wrapper identity read -> CPU0 EDSCR read -> CPU0 RVBAR-low read -> a
   reversible lock-bit write test. Probabilities are in section 9.

---

## 1. Target, artifacts, method

- Kernelcache: `build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`,
  UUID `597E91FD-B237-853B-BAE5-E2E6DEBD2289` (lane 6), SHA-256
  `ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419`
  (the 2026-12-10 PMP inventory pins it).
- Exact SmartIO firmware: `com.apple.driver.AppleT8010SmartIO`,
  `__DATA,__firmware`, size `0x88060` (557,152), SHA-256
  `12c9de73040d8f39ecc0156361536b80f57595549cd9c6b5e70085b85a6d4fdb`.
  Re-extracted locally with the documented script into
  `/private/var/folders/z7/wb24tkzj6qg_jmgfdrg02p180000gn/T/opencode/t8010-smartio-exact.bin`
  and verified against the hash **[B]**.
- Shared Ghidra `:8795` serves a sibling T8010 SmartIO build,
  `build/iphone7-logs/fw-d101/lib/firmware/apple/t8010-smartio.bin`,
  SHA-256 `408adbb05e75469cbd9c4d94624fd116ae58be5f87cf40b5e495242a83140bcb`,
  same size. Its mapper functions are `FUN_00001744` / `FUN_000018c8`; the exact
  image's entries are `0x1738` / `0x18a6` (Thumb prologue / body), as lane 4
  reported. The mapper logic matches in the parts that matter (same
  `uVar5 = (pa_low>>12)|(pa_high<<20)` and the same descriptor case table); the
  two builds differ in a few function addresses (main `0x73c1` exact vs
  `0x730d` sibling), so only the exact image's addresses are used for the
  firmware, and the sibling is used for decompiled *logic* with that caveat.
- Linux drivers:
  - `build/orchard-linux-pr-gpio/drivers/soc/apple/apple-sio-core.c`
  - `build/orchard-pr2/cs/a10-pr/drivers/dma/apple-sio-dma.c`
  - `build/orchard-linux-pr-gpio/include/linux/soc/apple/sio.h`
- Device tree: `build/kc/iphone7/dt/d101.json` (stock D101), plus the live
  `build/firmware/private/IODeviceTree.txt` (A9 j71t) only where it corroborates
  the SIO window.
- Prior work: `docs/kpp/A10-WARM-JUMP-LEDGER.md`,
  `docs/kpp/research/lane6-fabric-l2-requester-20261213.md`,
  `docs/kpp/experiments/a10-debug-fabric-aliases-lane3-20261213.md`,
  `docs/kpp/experiments/a10-pmp-retained-resume-20261210.md`,
  `docs/kpp/experiments/a10-pmp-postwake-mmio-20261210.md`,
  `docs/kpp/CPU1-WARM-CONTINUITY-DESIGN.md`.

---

## 2. SmartIO is an AP-controlled, DART-less A7IOP

### 2.1 Stock D101 device tree

`/arm-io/sio` **[D]**:

```text
compatible     = "iop,t8010", "iop,s8000"
device_type    = "sio"
role           = "SIO"
iop-version    = 1
reg            = 0x0ae00000, size 0x10000   (physical 0x20ae00000..0x20ae0ffff)
power-gates    = 90
clock-gates    = 90, 4
clock-ids      = 278, 279
interrupts     = 211, 210, 213, 212
```

It has **no** `region-base`, `firmware-name`, `iommu-parent`, `dapf`, or
`dart` property. The child `iop-sio-nub` is only `compatible="iop-nub,sio"`; the
child `sio-dma` is `compatible="sio-dma-controller"` **[D]**.

The power-gate encoding is worth stating exactly: `power-gates = [90]` maps to
PMGR `0x20e080168` (`ps_sio_p`, the core-power domain), with `ps_sio_busif` at
`0x20e080160` (gate 88) as its parent. The top `ps_sio` domain at
`0x20e080170` is marked `apple,always-on` in the checked-in Linux DTS, so the
**wrapper/mailbox can remain AP-accessible while the core domain is gated**
**[D][S]**. That distinction is used by the sibling sleep/reset lane's decisive
RUN/gate test and is consistent with the ADT's `ignore-gating = <nil>`.

Compare **[D]**:

| Engine | compatible | SRAM/region | IOMMU |
|---|---|---|---|
| AOP | `iop,t8010`,`iop,s8000` | `region-base=0x210e00000`, `region-size=0xa0000` | none |
| PMP | `iop-pmp,s8000` | nub `region-base=0x20e500000`, size `0x20000`, `sram-index=1` | none |
| SIO | `iop,t8010`,`iop,s8000` | **none** | none |

The D101 DART list is only `dart-disp0`, `dart-scaler`, `dart-jpeg0`,
`dart-jpeg1`, `dart-isp`, `dart-ave`, `dart-apcie0/2/3` **[D]**. There is no
SIO DART, no AOP/PMP/SEP/GFX DART, and no `dapf` node. The only `iommu-present`
property is on the global `arm-io` node; it is not wired to `sio` **[D]**.

### 2.2 What the Linux driver proves about the address path

T8010 uses the V2 A7IOP register layout (`apple_sio_regs_v2`) **[B]**:

```text
remap_ap_lo   0x08      remap_ap_hi   0x10
remap_iop_lo  0x18      remap_iop_hi  0x20
remap_size_lo 0x28      remap_size_hi 0x30
remap_enable  0x38
cpu_control   0x44      CPU_RUN = BIT(4)
mailbox       0x4000    +0x00 mask set, +0x04 mask clear, +0x08 tx status,
                        +0x10 tx message, +0x20 rx status, +0x38 rx message
irq status    0x0b88    legacy 0x0b84   mirror 0x0c00/0x0c04
time          0x0c030/0x0c038
```

`apple_sio_start()` programs `remap_iop=0`, `remap_size=ALIGN(fw_size,4K)`,
`remap_ap=firmware DMA PA`, `remap_enable=1`, then sets `CPU_RUN` **[B]**. This
is a **single low-address relocation**, from IOP address `0..size` to the AP
DRAM firmware buffer. It is the boot path, not a full-address-space firewall:
the firmware's own mappings for host regions are at much higher IOP addresses
(section 3), and those are outside the remap window.

`apple-sio-dma.c` documents the DMA submit record **[B]**:

```text
op 6 submit: 6 header slots (word 14 flags, word 15 segment count),
             then one { addr lo, addr hi, length } slot per segment.
```

The driver fills those words from `sg_phys()` — an AP physical address. There is
no IOVA, no SID, and no `dma_map_resource()` translation. The firmware/DMA
therefore use raw 36-bit PAs. This is the exact opposite of the DART-backed
devices (disp0/isp/ave/jpeg/scaler/apcie), which are IOVA-translated **[B][D]**.

### 2.3 Firmware provenance

The firmware is a `__DATA,__firmware` blob inside
`com.apple.driver.AppleT8010SmartIO` in the kernelcache, i.e. it is loaded by
the OS at runtime, not by iBoot/LLB from the boot chain **[B]**. The AOP and
PMP also have OS-loaded images, but into protected SRAM. SIO's image lives in
ordinary coherent DRAM, so an AP with physical R/W can rewrite the entire SIO
firmware — the requester is fully attacker-controlled. This is the most
important difference from a peripheral with a fixed ROM: the only limit on what
SmartIO issues is the fabric, not the firmware's code.

---

## 3. Exact firmware model

### 3.1 Boot and MMU

The exact image is `0x88060` bytes, of which `0x00000..0x0b000` is code/data and
the rest is zero BSS/stack. The ARM reset stub at `0x1040` sets `SCTLR` caches,
`CPACR`, `FPEXC`, then loads and calls the two literals at `0x1104`/`0x1100`:
`0x00088060` (stack top) and `0x000073c1` (Thumb main) **[B]**.

The MMU setup at `0x3c94` is exact **[B]**:

```text
MAIR0 = 0x4ffff404      Attr0 = 0x04 Device-nGnRE
                        Attr1 = 0xf4 Normal WB
                        Attr2 = 0xff Normal WB
                        Attr3 = 0x4f Normal
MAIR1 = 0
TTBCR = 0x80800102
TTBR0 = 0x000000000000d000
TLBIALL
SCTLR.M = 1
```

This is a real LPAE MMU with its tables in the low image/BSS. The Device memory
type is **AttrIdx0**, not the PMP's AttrIdx1 (`0x4ff404ff`) **[B]**. That
matters for descriptor comparison (section 6): a SmartIO Device leaf would be
`...0603`, not the PMP's `...0447`, but the fabric gate is the master port, not
the AttrIdx (lane 6's descriptor-identical differential).

### 3.2 The mapper

Exact entry `0x1738`, body `0x1744`; the sibling Ghidra names it
`FUN_00001744` **[B]**:

```c
uVar5 = (param_3 >> 12) | (param_4 << 20);   /* 32-bit PFN from low/high PA */
switch (attr) {
  case 1: desc = 0x68b; break;
  case 2: desc = 0x60b; break;
  case 3: desc = 0x68f; break;
  case 4: desc = 0x60f; break;
  case 5: desc = 0x607; break;
  default: desc = 0x603; break;              /* AttrIdx0 = Device-nGnRE */
}
/* L2 table at 0xd000 indexed by VA>>21; L3 bank at 0xe000 + ... */
*puVar8     = (desc & 0x68d) | (uVar5 << 12);
puVar8[1]   = 0x400000 | (uVar5 >> 20);
/* per-page TLBI (MCR p15,0,VA,c8,c6,1) after each install */
```

The exact wrapper `0x18a6` takes `(map, mode, pa_low, pa_high, size, attr)`;
mode 3 adds the map's VA base to the page offset **[B]**. Lane 4's
`0x1738`/`0x18a6` are the exact image's addresses; the sibling's Ghidra
`FUN_00001744`/`FUN_000018c8` are the same logic at +0xc/+0x22.

The map allocator cell at `0xA008` holds `0x04000000` **[B]**. In the sibling
build, two 1 MiB host maps are created at `0x3F00000` and `0x3E00000`
(descending from `0x4000000`) **[B/I for the exact build's function address]**.
Those VAs are far above the `0x89000` boot remap window. The MMU output is the
AP PA; the remap only sees the low window and passes the high PA through. That
is the structural proof that the SIO core is a raw-PA master, not a
window-confined peripheral.

### 3.3 Host data path

The firmware maps the descriptor ring and the general regions by taking the AP
physical page number from the setup message. The desc0 path (sibling
`FUN_000025ee`; same protocol in the exact image) stores `base_low`/`base_high`
and calls the mapper with a size
of `count*0xc` (12-byte descriptor slots), bounded only by
`count*0xc < 0x100001` **[B]**. There is no PA-range check in the mapper. The
DMA submit path takes the segment `{addr_lo, addr_hi, length}` from the
descriptors **[B]**. Both paths can therefore be pointed at any 36-bit PA by an
AP that controls the descriptor ring or the firmware. The stock firmware does
not expose a Device mapping through its normal setup commands (desc0 uses attr
2 = Normal; the general maps use attr 6 = lazy). A flight must patch the
firmware or reuse an existing Device mapping (the local shim window at
`0x0a000000` is the obvious existing one) **[B/I]**.

### 3.4 DMA shim observability

The firmware's `FUN_0000220e` reads the shim machine-check block **[B]**:

```text
Shim0: 0x0a000004 AXI_Error_Status, 0x0a000008 AXIW_Error_Log,
       0x0a00000c AXIR_Error_Log
Shim1: 0x0a100008 / 0x0a10000c / 0x0a100010
```

and `FUN_00002120` walks the shim state tables. These are local AXI error
logs. It is **not established** that they capture AP-memory-side rejections
rather than only the peripheral-side shim path **[I]**. Do not rely on them as
a panic-free detector without a flight.

---

## 4. Address and firewall map (exact physical addresses)

D101 device-tree raw addresses are low 32 bits of the physical address; add
`0x200000000` for the AP peripheral space. All values below are physical unless
noted.

### 4.1 CPU-private PIO aperture `0x202000000..0x202fffffff` **[D][M]**

| Address | Size | Unit | Evidence |
|---|---:|---|---|
| `0x202050000` | `0x1000` | CPU0 `cpu-impl-reg`; RVBAR/IORVBAR low at +0, high at +4 | `cpu-impl-reg` decoded `0x02050000/0x1000`; PMP read PA `0x202050000` **[M]** |
| `0x202150000` | `0x1000` | CPU1 `cpu-impl-reg`; RVBAR | `cpu-impl-reg` **[D]**; A9 CPU1 read `0x202150000` **[M]** |
| `0x202010000` | `0x40000` | CPU0 `coresight-reg` / `reg-private` | **[D]**; retail A10 does **not** answer this as an ED block |
| `0x202110000` | `0x40000` | CPU1 `coresight-reg` / `reg-private` | **[D]**; same hole |
| `0x202210000` | `0x1000` | live CPU0 external-debug block (ED0); EDITR +0x84, EDSCR +0x88, EDRCR +0x90, DBGLAR +0xfb0 | **[M]** lane 3 |
| `0x202240000` | — | CPU0 halt wrapper (`ED0 + 0x30000`) | **[M]** lane 3 |
| `0x202310000`, `0x202410000` | — | aliases of the same ED unit | **[M]** lane 3 |
| `0x202040000`, `0x202140000` | `0x1000` | UTT/trace windows | **[D]** `cpu-debug-interface` `enable_trace` |
| `0x202f20020` | — | ACC p-state (bits 4:0) | **[M]** lane 3 |
| `0x202f40000` | `0x10000` | ACC `acc-impl-reg` | **[D]** |
| `0x202f50000` | — | cluster debug block; `cpu_halt` at `0x202f500b0` (64-bit, one bit per physical core, `0xf`), trace at `+0x50/+0xa8` | **[D][M]** lane 3 |

### 4.2 Memory-controller blocks **[D]**

`/arm-io/error-handler` `reg` (add `0x200000000`):

| Raw | Physical | Size | Block |
|---:|---:|---:|---|
| `0x0` | `0x200000000` | `0x1000` | **AMCC** (INTSTS `+0x708`, AFE address `+0x720`, AFE status `+0x724`, source/reason `+0x728`, CTRR begin `+0x7e4`, end `+0x7e8`, **lock `+0x7ec`**) |
| `0x200000` | `0x200200000` | `0x100000` | AMCX |
| `0xd00000` | `0x200d00000` | `0x13000` | CP/CCU0/DT0 |
| `0xd20000` | `0x200d20000` | `0x1000` | CCU0 CSR |
| `0xd90000` | `0x200d90000` | `0x1000` | DT0 |
| `0xe20000` | `0x200e20000` | `0x1000` | CCU1 CSR |
| `0xe90000` | `0x200e90000` | `0x1000` | DT1 |

### 4.3 PMGR **[D]**

| Raw | Physical | Size |
|---:|---:|---:|
| `0x0e000000` | `0x20e000000` | `0x100000` |
| `0x10200000` | `0x210200000` | `0x100000` |
| `0x10004000` | `0x210004000` | `0x1000` |
| `0x0e308000` | `0x20e308000` | `0x1000` |
| `0x0cb00000` | `0x20cb00000` | `0x1000` |
| `0x0f000000` | `0x20f000000` | `0x9000` |

The CPU nodes expose `function-enable_core` -> PMGR `"Core"` with args `1`
(CPU0) and `2` (CPU1) **[D]**. The PMGR `DEBUG` ps-reg measured by lane 3 is
`0x210280008` (inside `0x210200000`) **[M]**. The PMGR is the CPU power/reset
side of the warm-jump control, but it does **not** supply the reset PC; RVBAR
does (section 6).

### 4.4 AOP/PMP/SIO blocks **[D]**

| Engine | Physical | Size |
|---|---:|---:|
| AOP control/mailbox | `0x210800000` | `0x1c000` |
| AOP wrapper/SRAM | `0x210e00000` | `0xa0000` (nub `region-base=0x210e00000`, `region-size=0xa0000`) |
| AOP small windows | `0x210000500`, `0x210000408` | `0x100`, `0x8` |
| PMP AKF | `0x20e300000` | `0x20000` |
| PMP SRAM | `0x20e500000` | `0x20000` |
| PMP control | `0x20e400000` | `0x10000` |
| SIO | `0x20ae00000` | `0x10000` |

The AOP identity word at `0x210800008` reads `0x10e00000` **[M]** — it names
the wrapper base `0x210e00000`. This is the cheapest MMIO identity target in
the whole SoC and the natural first SIO discriminator.

---

## 5. Requester identity: what is measured, and what the records can say

### 5.1 Measured result table

| Master / context | Target | Result | Evidence |
|---|---|---|---|
| CPU1 protected EL1 | EDITR `0x202210084` (w32) | **accepted**, EDSCR.ERR only | **[M]** mode 49 |
| PMP/AOP retained payload | EDITR `0x202210084` (w32) | **accepted**, EDSCR.ERR only | **[M]** `179704358486561-editr-nop` |
| PMP retained payload | AOP identity `0x210800008` (r32) | **`0x10e00000`** | **[M]** `PMP-MMIO-IDENTITY-PROOF.txt` |
| PMP retained payload | CPU0 EDSCR `0x202210088` (r32) | **`0x02013c02`** | **[M]** `PMP-EDSCR-PROOF.txt` |
| PMP retained payload | CPU0 RVBAR low `0x202050000` (r32) | **`0x049f0001`** awake / **`0x033e8001`** at P0 | **[M]** mode 36 / mode 39 |
| PMP retained payload | AOP SRAM `0x210ed8300` (w32) | **rejected `status=0x13`**, original word intact | **[M]** mode 45 |
| Fender/GFX (AttrIdx1 Device) | EDITR `0x202210084` (w32) | **rejected** by L2C: `addr map hole/size mis-match from snoop` | **[M]** mode 55 |
| Fender/GFX (cached) | EDITR `0x202210080` (16 B writeback) | **rejected** `bad size` | **[M]** mode 55 |
| Fender/GFX | AMCC-protected DRAM `0x804a14100` | **AMCC Error**, `MCCAFERRLOG[0]=0x04a14100` | **[M]** mode 54 |

### 5.2 What the error record cannot distinguish

The `AppleARM64ErrorHandler` L2C record decodes exactly three requester values
(`0=cpu0, 1=snoop, 2=cpu1`; `>=3` prints `UNKNOWN`) **[B]**, lane 6. Every
external master — PMP, AOP, GFX, ISP, SIO — is `snoop` in that field. The
record cannot name the master. Master attribution comes from the controlled
flight provenance. The AMCC `+0x728` agent-ID byte is finer (the sibling
master/firewall audit decodes `0x88` as the IODAP; "ignored" means non-fatal,
not accepted) but has never been measured for an A7IOP **[B/M]**.

Consequence: the PMP's accepted EDSCR/RVBAR reads prove that *some* A7IOP
control port is admitted. They do **not** prove that every A7IOP instance is
admitted. The per-target filters are separate: PMP->AOP SRAM is rejected even
though PMP->CPU-private is accepted. There is no single "IOP class" permission
bit that settles SmartIO.

### 5.3 The three-class model

The measured data supports three classes, not one **[M]/[I]**:

1. **CPU-complex port** (CPU0/CPU1/AP): admitted to EDITR and RVBAR.
2. **IOP control port** (PMP, AOP): admitted to CPU-private PIO (EDSCR, RVBAR),
   and to the AOP wrapper/identity; but per-target AKF still applies (PMP->AOP
   SRAM rejected).
3. **External accelerator port** (GFX/Fender, likely ISP/AVE): blocked at the
   L2C PIO map for CPU-private, and subject to AMCC for protected DRAM.

SmartIO's core is an A7IOP V2 control processor, so if the hardware classifies
by IP block it belongs to class 2. If Apple classifies by instance/role (audio
IOP is not a power-management IOP), it belongs to class 3. That is the 50/50
that the first flight must break.

---

## 6. Reachability of each target from a SmartIO-originating transaction

### 6.1 The two SmartIO masters

- **Core path:** ARM core -> firmware LPAE MMU -> 36-bit PA -> low remap
  (only affects PA < `0x89000`) -> AP bus. This is the path the firmware uses
  for its host descriptor/general maps and the path a patched firmware would
  use for MMIO. It is the path lane 4's mapper analysis describes.
- **DMA path:** shim DMA -> `{addr_lo, addr_hi, length}` -> AP bus. This path
  is designed for peripheral FIFOs and DRAM. Its shim has its own AXI error
  log; whether it can issue Device transactions to MMIO is untested **[O]**.

Both paths require the SIO *core* domain (`ps_sio_p`, gate 90) to be powered
and the core to be executing. The top `ps_sio` domain (gate 92) is always-on
and keeps the wrapper/mailbox AP-accessible, but it does not execute firmware.
That is why the read ladder in section 8 is meaningful only in an awake window
where `CPU_CONTROL.RUN=1`, and why the sibling RUN/gate sampler is the right
pre-test for the S2R/CPU0-reset window **[D][S]**.

The core path is the better bet for a CPU-private access: it is the same kind
of A7IOP control processor that the PMP/AOP use for their accepted accesses.

### 6.2 Target-by-target

| Target | Path | Reach estimate | Why |
|---|---|---:|---|
| SIO own block `0x20ae00000` | core / AP | **~100%** | The AP already programs it; the firmware must use its mailbox. |
| AP DRAM (ordinary) | core + DMA | **~95%** | Audio DMA/descriptor traffic is the device's normal function; Linux driver uses raw PAs **[B]**. |
| AP peripheral MMIO, AOP identity `0x210800008` | core | **~65%** | Standard peripheral decode; no CPU-private PIO map. The AOP wrapper is not an AKF-protected SRAM. Main risk is a per-master peripheral firewall. |
| PMGR `0x20e000000`/`0x210200000` | core | **~55%** | PMGR is a normal peripheral block; PMP/AOP access it by design. SIO has no role there, so a per-master firewall is plausible. |
| CPU-private PIO `0x202050000`, `0x202210000`, `0x202f50000` | core | **~45%** | The only gate is the L2C PIO map. PMP/AOP are admitted; GFX is not; SIO is untested. The IP-class argument raises it above GFX; the role argument lowers it below PMP. |
| CPU0 RVBAR **read** | core | **~45%** | Same gate as above; address `0x202050000` is proven reachable from PMP. A rejected read risks an L2C PIO panic (like GFX mode 55). |
| AMCC `0x200000000` | core | **~30%** | Memory-controller block, not CPU-private; no measured A7IOP access. The AP reads it. May be secure-only. |
| AOP SRAM `0x210e00000` | core/DMA | **~50%** reach, **~12%** write | PMP's write was rejected `0x13`; the AOP AKF is a per-master filter. The AP can write its own firmware; a third IOP is not obviously allowed. |
| PMP SRAM `0x20e500000` | core/DMA | **~50%** reach, **~35%** write | The AP writes PMP SRAM through the AKF; a sibling IOP may or may not. |
| CPU0 EDITR `0x202210084` | core | **~45%** reach, **<2%** useful | Even if admitted, the A10 core refuses the instruction transfer: EDSCR goes `0x03053d13 -> 0x03053d53`, ITE stays 1, only ERR sets **[M]**. |

### 6.3 Why the RVBAR lock, not the fabric, is the dominant blocker

RVBAR is the CPU reset-vector base. XNU's own source makes the ownership exact
**[B]**:

- `third_party/xnu-8796.141.3/osfmk/arm64/start.s`: "On reset, both RVBAR_EL1
  and VBAR_EL1 point here" (the `LowResetVectorBase` page), and the comment
  before `_start`: "so that iBoot can compute the reset vector position to set
  IORVBAR using only the kernel entry point. Reset vector =
  (`__start` & ~0xfff)".
- `third_party/xnu-8796.141.3/iokit/IOKit/IOPMGR.h`:
  `enableCPUCore(cpu_id, entry_pa)` — "Physical address to use as the reset
  vector on the secondary CPU. Not all platforms will honor this parameter; on
  Apple Silicon RVBAR_EL1 is programmed by iBoot."
- `third_party/xnu-8796.141.3/osfmk/arm64/cpu.c`: `cpu_start()` sets
  `cpu_data_ptr->cpu_reset_handler = start_cpu_paddr` and calls
  `PE_cpu_start(cpu_data_ptr->cpu_id, NULL, NULL)` — it passes no entry
  address.

`CPU1-WARM-CONTINUITY-DESIGN.md` records the A9 CPU1 value
`0x10200087bbe4001`: high word `0x01020008`, low word `0x7bbe4001` (lock bit 1,
base `0x87bbe4000`), and states that a normal m1n1 PMGR start "correctly fails
because the locked base differs from m1n1 `_vectors_start`" **[M]**. That is
the PMGR start of the design's powered-down CPU1 case, and its RVBAR still held
XNU's locked base. The A10 PMP's earliest retained-reset read is `0x033e8001`
(lock 1) **[M]**. The awake reference is `0x049f0001` (lock 1) **[M]**. No
measured state has ever shown the lock clear.

The sibling `swarm2-data-only-m1n1-minimum-20261213.md` narrows the window even
further from the exact 18A8395 reset vector: `LowResetVectorBase` VA
`0xfffffff007138000`, reset entry `+0x400`, KTRR lock at `+0x468`, a 26-
instruction window whose only pre-lock memory inputs are a writable `__DATA`
`cbz` flag (spin or continue) and the read-only `_rorgn_begin/end` cells
**[B][M]**. The per-CPU continuation is read after the lock. So even a
perfectly-timed IORVBAR write must land in a window that has no other writable
control pointer.

So even a SmartIO write that the fabric admits would be ignored while the lock
is set. The only way the write matters is a genuinely different unlock event:
a cold power-on reset (too early: the SIO firmware is not loaded yet), or an
unmeasured PMGR power-gate behavior on A10 (the A9 evidence says the lock/base
survive). This is the central negative result of this lane.

### 6.4 AMCC lock route

AMCC is at `0x200000000`, 4 KiB, with CTRR begin/end at `+0x7e4/+0x7e8` and
lock at `+0x7ec` **[B]**. The measured lock is `0x1` awake and after S2R
**[M]**. The event-7 stream contains no write to `0x2000007ec` **[M]**. The
AMCC handler never writes the configuration registers; it only W1Cs
`INTSTS +0x708` **[B]**. The sibling `swarm2-master-firewall-audit-20261213.md`
decodes the special agent ID at `+0x728`: `0x88` is the IODAP, and "ignored"
means non-fatal, not accepted. Every other agent, including GFX/Fender, reaches
the same address-based rejection. That is consistent with a ROM/hardware lock,
but it is not a measured write refusal. If a SmartIO write could clear it, the
minimum redirect becomes: clear AMCC lock (4 bytes) -> patch the locked
reset-vector page (which is now AMCC-writable) -> PMGR-start CPU0. The
probability is low because the AMCC block is a memory-controller config
aperture, not a normal peripheral, and no A7IOP has been measured writing it.

### 6.5 AOP/PMP SRAM route

The AOP SRAM write from PMP was rejected with `status=0x13` and the original
word stayed exact **[M]**. The PMP SRAM is writable by the AP through its AKF
(the PMP exploit does it), but a third IOP's write is not measured. Even if a
SmartIO write were accepted, the payoff is indirect: the AOP/PMP retained
dispatch that could write RVBAR is already measured too late (`already-locked`)
**[M]**. A patched AOP/PMP that polls RVBAR continuously is not better than a
patched SmartIO doing the same, and both are blocked by the same lock.

---

## 7. The minimum pre-lock redirect write

### 7.1 RVBAR encoding

Measured values **[M]**:

```text
CPU0 awake:            0x01020008_049f0001   base 0x8_049f0000, lock 1
CPU0 P0 retained:      low 0x033e8001        base 0x8_033e8000, lock 1
CPU1 (A9):             0x01020008_7bbe4001   base 0x8_7bbe4000, lock 1
```

The high word `0x01020008` contains the PA bits `0x8` (the 0x8_00000000 DRAM
window) plus control bits (`0x01020000`). For any m1n1 vector base in
`0x8_00000000..0x8_ffffffff`, the high word does not need to change.

### 7.2 The write

```text
w32 0x202050000 = (m1n1_vectors_pa & 0xfffffffe) | 1
```

That is **one 32-bit store, 4 bytes**. It installs the m1n1 vector base and sets
the lock in the same transaction. If the high word is also cleared by the
reset event, add:

```text
w32 0x202050004 = 0x01020008
```

for a total of 8 bytes. The write must happen after the RVBAR lock clears and
before the core fetches from RVBAR (the PMGR CPU start). The reset vector code
at the base is then m1n1's, so the KTRR-locking XNU reset vector never runs and
the core starts with KTRR clear. This is the exact mechanism the CPU1 design
describes ("normal m1n1 PMGR start fails because the locked base differs from
m1n1 `_vectors_start`") **[M]**.

### 7.3 Why it is still low probability

- Every measured RVBAR read is locked, including the earliest PMP retained
  dispatch and the post-S2R AOP sampler (23,421 reads, `entry-unlocked=0`,
  `return-unlocked=0`) **[M]**.
- The A9 powered-down CPU1 + PMGR start retained XNU's locked base **[M]**.
- XNU does not own the write: `IOPMGR.h` says RVBAR is iBoot-programmed, and
  `cpu.c` passes no entry to `PE_cpu_start` **[B]**.
- The A10 reset vector's only writable pre-lock input is the `__DATA` `cbz`
  flag, which can only spin or continue; the `_rorgn_begin/end` cells are
  read-only and the per-CPU continuation is read after the KTRR lock **[M]**
  (lanes 5/7/8; `swarm2-data-only-m1n1-minimum-20261213.md`).
- The RVBAR page itself is inside the AMCC range (`0x8037b0000`, AMCC index
  `0xdec`, `covered=yes`) **[M]**.
- The sibling SIO sleep/reset lane shows the SIO core is very likely unpowered
  and not executing in the S2R window, and in the CPU0-only-reset variant it
  has no trigger; its overall SmartIO-redirect estimate is **1–2%**
  **[B][M][I]**.

An external writer therefore needs a lock-clear event that no measurement has
produced. The SmartIO's autonomy does not create that event; it only lets a
master be present when it happens. That is worth one read discriminator, not a
write flight on its own. The residual untested corner is a retained `RUN` /
`REMAP_ENABLE` across the SIO core gate; the sibling lane's RUN/gate sampler is
the right way to close it, not a write flight.

### 7.4 The other minimum writes (for completeness)

| Route | Minimum write | Effect | Blocker |
|---|---|---|---|
| RVBAR | `w32 0x202050000 = vec\|1` | redirect the CPU reset fetch | lock set in every measured state |
| AMCC unlock | `w32 0x2000007ec = 0` | make the reset-vector page writable, then patch it | AMCC config presumed ROM-locked; no A7IOP write measured |
| CPU hold | `w64 0x202f500b0 = 0xf` | halt all four physical cores (hold, not redirect) | not a redirect by itself |
| PMGR core | PMGR `"Core"` function write | power/reset CPU0 (creates the window) | not a redirect; needs RVBAR/AMCC |
| AOP/PMP SRAM | multi-word code patch | indirect writer | PMP->AOP write rejected `0x13`; timing already measured too late |
| EDITR | `w32 0x202210084 = instr` | instruction injection | A10 core refuses: `EDSCR.ERR`, ITE stays 1 |

---

## 8. Benign read targets and the discriminator ladder

All of these are read-only. The first is genuinely low risk; the CPU-private
reads carry a panic risk because the L2C PIO error path is fatal (the GFX
mode-55 flight panicked on exactly that error).

### D1 — AOP wrapper identity (the smallest discriminator)

```text
SIO core maps PA 0x210800000 as Device (AttrIdx0, 0x603 leaf) and reads
0x210800008; expected 0x10e00000.
```

- Why it is first: it tests SmartIO -> AP peripheral MMIO without touching the
  CPU-private PIO map. The PMP already proved the value and the address **[M]**.
- Failure mode: a normal bus error or an AOP-side error, not necessarily an AP
  panic. The shim's AXI log may or may not capture it **[I]**.
- Pass meaning: SmartIO is a real MMIO requester. Only then is D2 justified.

### D2 — CPU0 EDSCR

```text
read 0x202210088; expected 0x02013c02 (running) or 0x03053d13 (held state L).
```

- This is the first CPU-private PIO access. It is exactly the PMP's proven
  target **[M]**. If it is rejected, the L2C PIO map does not admit SmartIO and
  the whole CPU-private write family is closed for this requester.
- Risk: a rejection panics (L2C PIO error). Fly supervised.

### D3 — CPU0 RVBAR low

```text
read 0x202050000; expected 0x049f0001 awake, 0x033e8001 at P0.
```

- Same gate as D2, but the exact warm-jump target. A pass plus D2 proves the
  address decode and the master admission, not the lock state.

### D4 — reversible lock test (only after D3)

```text
r32 0x202050000 -> cur
w32 0x202050000 = cur & 0xfffffffe   (same base, lock bit cleared)
r32 0x202050000 -> if bit0 == 0 the write was accepted (lock was clear)
w32 0x202050000 = cur                (restore the base and the lock)
```

- This is the decisive lock-state test, not a redirect: the base is unchanged,
  so a CPU reset during the test still starts at XNU's vector. A readback of 0
  is the only positive. A readback of 1 means either that the lock is set or
  that the write ignored the clear bit; it does not by itself distinguish those
  two, so one positive is worth more than many negatives.
- Only a pass here justifies writing an m1n1 vector.

### D5 — AMCC status read (optional, lower priority)

```text
read 0x200000708 (AMCC INTSTS) or the AMCC ID/status word; do not write.
```

- Tests the memory-controller aperture. The address is outside the CPU-private
  PIO map; a rejection may be a normal bus error. It is not a redirect test.

---

## 9. Ranked targets and probabilities

Engineering priors, not measured success rates. "Reach" is the probability that
a SmartIO-originating transaction is admitted; "end-to-end" includes the lock
and timing conditions.

| # | Target | Why it matters | Reach | End-to-end | Smallest test |
|---|---|---|---:|---:|---|
| 1 | **CPU-private read** (`0x202210088` / `0x202050000`) | Settles whether a third A7IOP inherits the PMP/AOP PIO admission; gates every write below | **45%** | n/a (diagnostic) | D2/D3 |
| 2 | **AMCC lock `0x2000007ec`** | If writable, unlocks the reset-vector page; then a normal AP patch + PMGR start redirects CPU0 | **30%** reach, **~10%** writable | **~3%** | D5 read, then a single `w32 0` |
| 3 | **CPU0 RVBAR `0x202050000`** | Direct redirect of the reset fetch; minimum write is 4 bytes | **45%** | **~1–2%** | D3 then D4 |
| 4 | **PMGR/ACC CPU0 hold** (`0x202f500b0`, PMGR `"Core"`) | Creates/holds the pre-lock window; not a redirect alone | **40–55%** | **~3%** combined with #2/#3 | read p-state/halt, then same-value write |
| 5 | **AOP/PMP SRAM** | Indirect writer into the always-on controller | **50%** reach, **12–35%** write | **~2–3%** | read identity, then a reversible word |
| 6 | **EDITR `0x202210084`** | Instruction transfer to set DLR/PC | **45%** | **<1%** | do not fly: the A10 core refuses |

Notes:

- Row 1 is the only row I would fly now. It changes the probability of every
  other row and has no write risk beyond the CPU-private read panic risk.
- Row 3's reach is the same as row 1; its end-to-end is lower because of the
  lock and because the sibling sleep/reset lane puts the SIO execution
  probability in the window at ~5–10%. If D4 shows the lock clear and a
  retained-RUN sampler shows the core executing, row 3 jumps to the top
  (~80% conditional).
- Row 2's end-to-end assumes the AMCC lock is writable at all; if the AMCC
  handler's read-only behavior reflects a hardware lock, the row is 0.
- Row 4's PMGR reach is higher than the CPU-private reach because PMGR is a
  normal peripheral block, but it does not redirect by itself.
- Row 5's write probability is deliberately wide: PMP->AOP was rejected, but
  the SIO is a different port; the AP can write the PMP SRAM, so the AKF is not
  uniformly hostile to non-AP masters.
- Row 6 is included only to close it: the A10 core sets `EDSCR.ERR` and never
  consumes the instruction from three independent requesters **[M]**.

---

## 10. What would change the verdict

1. **D1 pass + D2 pass.** SmartIO is a CPU-private-capable IOP. Then D4 is the
   only question that matters, and the RVBAR write becomes a real candidate.
2. **D4 shows the lock clear on an A10 CPU0 warm reset or power-gate.** The
   RVBAR route reopens with a 4-byte write; the A9 evidence is then not
   representative of A10's PMGR core power path.
3. **A measured AMCC config write from any A7IOP.** Row 2 becomes the best
   route; the minimum write is one 32-bit store, and the reset-vector patch is
   ordinary DRAM work the AP already has.
4. **A measured SmartIO write to AOP SRAM.** Reopens the indirect writer route,
   but only if the AOP/PMP retained timing can be moved earlier; the current
   P0 measurement says the lock is already set at the earliest dispatch.
5. **A new RVBAR unlock mechanism** (a PMGR register, a debug authentication
   path, a cold-reset window) would change the whole picture. Nothing in this
   lane found one.

What would **not** change it:

- Another GFX/Fender descriptor, AttrIdx, width, or cache variant (lane 6).
- Another EDITR instruction or adjacent debug register through Fender (lane 3/6).
- Another PMP-at-P0 RVBAR mapping (the lock is measured at P0).
- Treating the L2C `snoop` requester field as a master identity; it is coarse.
- Assuming the A7IOP IP block alone grants CPU-private access; the PMP->AOP
  SRAM rejection proves per-target filters exist.

---

## 11. Evidence index

- `docs/kpp/A10-WARM-JUMP-LEDGER.md` — measured PMP/AOP/Fender results, the
  closed routes, and the state at 2026-12-13.
- `docs/kpp/research/lane6-fabric-l2-requester-20261213.md` — L2C/AMCC decode,
  the descriptor-identical differential, the master-port conclusion.
- `docs/kpp/experiments/a10-debug-fabric-aliases-lane3-20261213.md` — live
  `0x202210000` ED block, `0x202240000` halt wrapper, aliases, `cpu_halt`.
- `docs/kpp/experiments/a10-pmp-retained-resume-20261210.md` — PMP/SIO ADT
  tables, the SmartIO firmware mapper surface, the SIO suspend lifecycle.
- `docs/kpp/experiments/a10-pmp-postwake-mmio-20261210.md` — PMP Device
  descriptor `0x10800447/0x00600002` for `0x210800000`, the AOP identity read
  design, and the bus-policy uncertainty.
- `docs/kpp/CPU1-WARM-CONTINUITY-DESIGN.md` — CPU1 RVBAR `0x10200087bbe4001`,
  the PMGR-start failure with a locked base, and the no-RVBAR-write rule.
- `docs/kpp/research/swarm2-sio-sleep-reset-20261213.md` — exact SIO
  sleep/wake path, `ps_sio` vs `ps_sio_p` domains, the S2R execution result,
  and the decisive RUN/gate sampler. This lane's 1–2% overall estimate is the
  one used in section 9.
- `docs/kpp/research/swarm2-master-firewall-audit-20261213.md` — AMCC agent ID
  `0x88` = IODAP; "ignored" = non-fatal, not accepted; the hard-wired
  master-port + separate-firewall model.
- `docs/kpp/research/swarm2-other-iop-route-20261213.md` — the five A7IOP
  members (AOP, PMP, SEP, SIO, GFX), and the conclusion that no other
  coprocessor outranks the SmartIO discriminator.
- `docs/kpp/research/swarm2-data-only-m1n1-minimum-20261213.md` — the exact
  26-instruction pre-lock window and the irreducible missing primitive: one
  accepted pre-lock IORVBAR write (bit 0 clear) or an equivalent branch input
  inside `LowResetVectorBase`.
- `third_party/xnu-8796.141.3/osfmk/arm64/start.s` (`LowResetVectorBase`,
  iBoot/IORVBAR comment), `iokit/IOKit/IOPMGR.h` (`enableCPUCore(entry_pa)`
  not honored on Apple Silicon), `osfmk/arm64/cpu.c`
  (`PE_cpu_start(cpu_id, NULL, NULL)`) — the source proof that RVBAR is
  iBoot-owned and not OS-writable.
- `build/kpp/a10-aop-trigon/logs/PMP-MMIO-IDENTITY-PROOF.txt` — `identity=0x10e00000`.
- `build/kpp/a10-aop-trigon/logs/PMP-EDSCR-PROOF.txt` — `edscr=0x02013c02`.
- `build/kpp/a10-aop-trigon/logs/179698963014940-pmp-iorvbar-check/...mode-36...` —
  `value=0x049f0001`, awake reference match.
- `build/kpp/a10-aop-trigon/logs/179709457575790-pmp-p0-iorvbar-check/...mode-39...` —
  `value=0x033e8001`, `lock-bit=1`, `timing=already-locked`.
- `build/kpp/a10-aop-trigon/logs/179708608417495-pmp-locked-aop-check/...mode-45...` —
  `status=0x13`, original AOP SRAM word intact.
- `build/firmware/private/IODeviceTree.txt` — live A9 `sio@AE00000` corroboration.
- `build/kc/iphone7/dt/d101.json` — stock D101 SIO/AOP/PMP/PMGR/error-handler
  and CPU nodes.
- Exact SmartIO firmware: SHA-256
  `12c9de73040d8f39ecc0156361536b80f57595549cd9c6b5e70085b85a6d4fdb`,
  size `0x88060`; mapper `0x1738/0x18a6`, MMU setup `0x3c94`
  (`MAIR0=0x4ffff404`, `TTBCR=0x80800102`, `TTBR0=0xd000`).
- Sibling Ghidra `:8795` build: SHA-256
  `408adbb05e75469cbd9c4d94624fd116ae58be5f87cf40b5e495242a83140bcb`;
  mapper `FUN_00001744/FUN_000018c8`, shim error log `FUN_0000220e`.

---

## 12. Bottom line for the orchestrator

Do **not** add SmartIO to the candidate list as a redirect mechanism yet. Add it
as the cheapest requester-class discriminator the program has left:

1. Patch the AP-writable SmartIO firmware (or use its opcode-3 mapper) to map
   `0x210800000` as Device and read `0x210800008`.
2. If and only if it returns `0x10e00000`, read CPU0 EDSCR `0x202210088`.
3. If and only if that returns a valid EDSCR, read CPU0 RVBAR low
   `0x202050000` and run the reversible lock test D4.
4. Only a clear lock justifies the 4-byte RVBAR write and a PMGR CPU0 start.

This is complementary to, not a replacement for, the sibling sleep/reset
lane's decisive RUN/gate sampler (`0x20ae00044` bit 4, `0x20ae00038`, and the
PMGR `ps_sio`/`ps_sio_p` gates). Run that sampler before or with the MMIO
ladder: if the SIO core is not executing in the window, the write ladder has no
actor even if every read passes. The two lanes agree on the bottom line:
SmartIO is a promising *read* engine and a possible *writer only if* the
retained-RUN corner exists; it is not the autonomous pre-KTRR actor. The
measured locks (RVBAR, AMCC, AOP AKF) and the A10 core's EDITR refusal are the
reasons the warm jump remains `OPEN`, not the absence of a requester that can
reach the addresses.
