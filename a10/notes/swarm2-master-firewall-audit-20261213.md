# Swarm 2 — A10 system-wide bus-master / requester / firewall audit

Date: 2026-12-13. Research only: no device action, no source edits, no ledger edits.

Target: iPhone9,3 / D101AP / T8010 (A10) / iOS 14.1 18A8395.
Exact kernelcache: `build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`,
SHA-256 `ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419`.

Evidence tags: **[M]** device measurement already recorded in the ledger;
**[B]** exact binary (shared Ghidra or checked-in firmware/source); **[D]** local
device tree or live ADT; **[P]** public architecture text; **[I]** inference,
explicitly not measured.

---

## 0. Verdict

**(a) AMCC/KTRR-protected DRAM after lock.** No normal post-iOS hardware or
security domain is *proven* able to write it. The exact AMCC handler shows one
special requester only: agent ID `0x88`, the IODAP. Its errors are logged as
`AMCC Error from IODAP (ignored)` and cleared; “ignored” means **non-fatal, not
accepted**. Every other agent, including GFX/Fender, reaches the same
address-based rejection. The AMCC lock at `0x2000007ec` is `1` before and after
sleep, and the live event-7 stream contains no write to it **[M]**. The
remaining untested possibility is the always-on IOP class (AOP/PMP) and the
SmartIO shim: their ports are trusted for the CPU-private PIO aperture, and it
is not yet measured whether that trust extends to the CTRR write allowlist.
That is a residual hypothesis, not a measured route.

**(b) CPU-private control surfaces for a pre-lock redirect.** The AOP and PMP
*do* reach the CPU0 debug block and IORVBAR; that is measured. But the core
refuses the instruction transfer in the reset-derived states (`EDSCR.ERR`), the
IORVBAR lock bit is already set at the earliest retained point, and the reset
vector itself is AMCC-covered. GFX/Fender is separately blocked at the L2 PIO
decode for EDITR and at AMCC for protected DRAM. PMGR reset/start is writable
by the AP and almost certainly by the IOPs, but a reset does not change the
locked IORVBAR and the fixed reset vector has no writable pre-lock branch
target. CTI can trigger and halt, not set PC. DTR/DLR require a working EDITR.
Cache/debug fill cannot defeat the KTRR physical-fetch rule. The only remaining
post-iOS redirect candidate is a debug entry that works on a genuinely busy
core (the lane-3 C1/C4 family), not a new bus master.

**Overall.** The A10’s separation is not “privileged code can write anything”;
it is **hard-wired master port + separate firewalls**. A coprocessor
compromise gives that coprocessor’s port, not another master’s. The only
software remap of requester identity is the APCIE RID→SID table, and it only
maps PCIe requester IDs to DART streams; it cannot create a non-PCIe port.
No writable DAPF and no SID/VMID remap exist on T8010.

---

## 1. What was audited and how

Local evidence used:

- D101 ADT: `build/adt-dl-t8010/d101.json` / `.txt`
  (SHA-256 `c8316317…36f8b2` / `72a18ce6…c12568`), plus the live J71t
  `IODeviceTree.txt` for the real MMIO aperture and the live PMGR/PMP/SIO/ISP
  addresses.
- Linux A10 port: `build/orchard-pr2/cs/a10-pr/arch/arm64/boot/dts/apple/t8010*.dtsi`
  and the matching drivers under `drivers/soc/apple`, `drivers/iommu`,
  `drivers/pci/controller`, `drivers/pmdomain/apple`, `drivers/dma`.
- Shared Ghidra `:8784`, exact 18A8395 kernelcache: AMCC handler
  `FUN_fffffff006d43830`, `AppleT8010PlatformErrorHandler::start` references,
  `AppleEmbeddedPCIE::start` `FUN_fffffff006798778`.
- Shared Ghidra `:8795`, exact T8010 SmartIO firmware
  (`build/iphone7-logs/fw-d101/lib/firmware/apple/t8010-smartio.bin`,
  SHA-256 `408adbb0…140bcb`): LPAE mapper around `FUN_00001744`.
- Exact 18A8395 iBoot `build/firmware/iphone7/iboot-18A8395/iboot18.elf`
  (SHA-256 `f8d2bf0b…8a8d72bb`): strings `amcc`, `ctrr-a`, `ctrr-b`, `ctrr-c`,
  `chosen/lock-regs`.
- Measured modes 53–55 and the PMP/AOP receipts in
  `docs/kpp/A10-WARM-JUMP-LEDGER.md`.

Address convention: A10 SoC MMIO is at the `0x2_00000000` aperture, DRAM at
`0x8_00000000`. The D101 ADT mixes low offsets (e.g. PMGR `0xE000000`) with
already-offset values (e.g. CPU private `0x202010000`); every address below is
the live A10 address, matching the live `IODeviceTree.txt` and the Linux DTS.

---

## 2. Requester identity vs code privilege

This distinction is the whole audit, so it is stated once, precisely.

### 2.1 Definitions

- **Requester identity** is the physical master port that emits the
  transaction on the SoC fabric. It is a property of the port, not of the
  instruction, exception level, secure state, page table or DART stream.
- **Code privilege** is the exception level / security state of the core that
  executes the load or store (AP EL0/EL1/EL3, IOP USR/SVC, secure/non-secure).
  It controls what that core may *execute and address*, not which port the
  transaction leaves on.
- **IOMMU/DART** translates an IOVA to a PA for a stream. It does not rewrite
  the requester identity seen by the downstream firewall, and on T8010 it has
  no SID/VMID field that would let software select another port.
- **Bridge** routes or translates a transaction (SIO remap, DART, GART,
  NVMMU/SART, PCIe root complex). A bridge can change *where* a transaction
  goes; it does not change *who* issued it, except where the bridge itself
  synthesises a new requester ID (PCIe RID→SID).
- **Firewall** admits or rejects a transaction by port/agent and address. The
  A10 firewalls found are AMCC/CTRR (DRAM), the L2C PIO aperture (CPU-private
  PIO), and the APCIE RID→SID check (PCIe requester). DAPF is absent.

### 2.2 The measured proof that the port, not the descriptor, is the gate

Mode 55 and the PMP/AOP EDITR flights form a descriptor-identical
differential **[M]**:

| | PMP/AOP accepted | Fender refused |
|---|---|---|
| instruction | 32-bit store | 32-bit store |
| address | `0x202210084` | `0x202210084` |
| AttrIdx | 1 = Device-nGnRE | 1 = Device-nGnRE |
| AP bits | bit6=1, bit7=0 | bit6=1, bit7=0 |
| CPU0 state | L | L |
| result | accepted; `EDSCR.ERR` | L2 `addr map hole/size mis-match` |

Width, mask, memory type, page permissions and cacheability are identical.
The remaining variable is the physical master port. The L2C record itself
decodes requester `1` as the coarse `snoop` ingress and cannot name GFX; the
GFX attribution comes from the controlled flight’s provenance. This result is
the reason “compromise a coprocessor and run at EL1” cannot be assumed to
confer the CPU’s port.

### 2.3 What a coprocessor compromise actually buys

It buys **that coprocessor’s port and whatever that port is allowed to reach**.
It does not buy:

- the CPU complex port (AP EL1 already has it and still cannot execute private
  DRAM after KTRR);
- the IODAP/debug port (only the physical DAP has it);
- a different DART stream (the stream is selected by the port; PCIe is the
  only RID-selectable case, and the RID→SID table is AP-programmed);
- a firewall exemption (no writable DAPF; AMCC lock is sticky; the L2C PIO
  aperture has no writable map).

It can buy:

- a different **translation** for its own traffic (SIO LPAE, GFX/VXD GART,
  NVMMU/SART, DART TTBR if the block is mapped to it);
- a different **routing** through a bridge it can program (SIO remap window,
  PMGR CPU reset, PMGR SBR bridge settings);
- a different **requester class** only if the bridge synthesises one (PCIe
  RID→SID) or if the port itself is on a different allowlist (IOP vs external
  accelerator).

The audit therefore asks, for each domain: *which port does its code run on,
and which firewalls list that port?* — not *what privilege does its code have?*

---

## 3. System-wide master inventory

Addresses are the live A10 addresses. “Code exec” means attacker-controlled
code can run on that master post-jailbreak, not merely that the master is
programmable.

| Domain | Block / base | Port / translation | Code exec | Always-on / sleep | Measured state |
|---|---|---|---:|---|---|
| AP EL0 | CPU complex | CPU complex | yes (user) | yes | no MMIO; cannot reach firewalls |
| AP EL1 | CPU complex | CPU complex | yes (kernel) | yes | reaches EDITR; `EDSCR.ERR` in L; cannot write CTRR |
| GFX / Fender | SGX `0x201000000`; Fender `0x201D00000`; gfx-kf `0x201D20000` | GFX external port; own MMU, no DART | partial: data-only store proven; full reload feasible | no (parked) | mode 53 ordinary DRAM write; mode 54 AMCC reject; mode 55 L2 PIO reject |
| SmartIO / SIO | A7IOP `0x20AE00000`; shim `0x20A000000` | SIO CPU port + shim DMA; no DART; firmware LPAE | feasible (host-loaded ARMv7) | SIO always-on | lane-4 mapper found; AOP identity read is the next gate |
| AOP | `0x210800000`; SRAM `0x210E00000`; control `0x210000500` | AOP IOP port; no DART; 44-bit DMA | **yes, proven** | yes | reads wrapper/EDSCR/IORVBAR; EDITR accepted, `ERR`; event-7 locked |
| PMP | `0x20E300000`/`0x20E500000`/`0x20E400000` | PMP IOP port; LPAE | **yes, proven** | retained across sleep | reads wrapper/EDSCR/IORVBAR; EDITR accepted, `ERR`; P0 IORVBAR locked |
| ISP | `0x205B00000`; DART `0x205B28000`/`0x205B2C000`; CPU wrapper `0x205C00000` | ISP port; DART 4 streams | feasible (host-loaded AArch64) | no (ISP_SYS off) | normal iOS maps PMGR `0x20E084000`; no CPU-private mapping |
| Display | `0x206200000`; DART `0x206304000` | display port; DART 4 streams | no CPU | no | framebuffer reader; no write/redirect path found |
| AES | `0x20A108000`; `0x2102D0000` | AES DMA port; no DART | no | possibly on | fixed-function; user client exists |
| AVE | core `0x207D00000`; CPU `0x207C80000`; DART `0x207C30000`; PMGR `0x20E088000` | AVE port; DART 1 stream | feasible (host-loaded ARM32) | no | normal driver maps PMGR page; no CPU-private mapping |
| VXD | `0x208100000`; `0x208130000` | VXD port; own GART, no DART | feasible (unsigned META) | no | 40-bit GART; no observed MMIO mapping |
| ANS / NVMe | APCIE port0 `0x801000000`; NVMMU `0x801004000`; DART0 `0x801008000` | PCIe port; NVMMU/SART + DART | no AP-loadable code | no | DART/SART constrained |
| USB | `0x20C900000` | USB port; no DART | no | may be on for charging | DMA descriptors only |
| SEP | `0x20DA00000` | SEP secure port | excluded | yes | excluded reference; own secure memory |
| BootROM / iBoot | boot chain | boot chain | yes with bootrom/iBoot patch | before XNU | writes AMCC/CTRR/IORVBAR |
| Secure monitor / DAP | EL3 / SWD | debug port | hardware only | yes | IODAP agent `0x88`; DAP not system-mapped |

---

## 4. Firewalls and bridges: exact registers, and who can write them

### 4.1 AMCC / CTRR — the DRAM firewall

Base: `0x200000000` (the first `error-handler` range; the `mcc` node covers
`0x200000000..0x200300000`). The exact 18A8395 handler is
`FUN_fffffff006d43830` on Ghidra `:8784` **[B]**.

Handler-observed register layout (offsets from `0x200000000`):

| Offset | Role | Notes |
|---:|---|---|
| `+0x708` | `AMCC_IRERRDBG_INTSTS` | bit21 single-bit ECC, bit22 multi-bit ECC; other bits = transaction error |
| `+0x714/+0x718` | tag-parity logs | printed on the long path |
| `+0x71c` | MCC data/error log | printed |
| `+0x720` | fault address, 37 bits | compared against CTRR |
| `+0x724` | status/command fingerprint | handler checks bits 16–22 set, bit24 clear, `0x3f00 == 0xc00` |
| `+0x728` | **agent ID**, low 8 bits | `0x88` = IODAP; the only special value |
| `+0x730/+0x734` | `MCCAFERRLOG0/1` | printed; mode 54 saw `0x04a14100` here |
| `+0x7e4/+0x7e8` | CTRR begin/end | begin `<<14`; end `*0x4000 + 0x4000`; 16 KiB granularity |
| `+0x7ec` | AMCC lock | bit0; measured `0x1` before/after sleep |

Exact handler behaviour **[B]**:

1. If `INTSTS` bit22/bit21 is set, it is an ECC path.
2. Otherwise it reads `+0x728 & 0xff`.
3. If that is `0x88`, it logs `AMCC Error from IODAP (ignored)` plus the long
   register dump and returns after clearing `INTSTS`. **The access still
   failed.**
4. For every other agent it checks the status fingerprint and the fault
   address. If the address is inside the CTRR-A range, it increments a
   counter and returns (an expected KTRR hit). If it is outside CTRR-A, it
   panics with `AMCC Error` and the register dump.

The iBoot exact image contains `amcc`, `ctrr-a`, `ctrr-b`, `ctrr-c` and
`chosen/lock-regs` strings **[B]**. The kernel handler models only CTRR-A
(`amcc-ctrr-a`). Mode 54’s target `0x804a14100` is outside the measured
CTRR-A range `[0x801cb8000, 0x803de8000]`, which is consistent with the
handler taking the panic path instead of the “expected hit” counter path; the
AMCC nevertheless rejected the write, as the `MCCAFERRLOG[0]=0x04a14100`
address match proves **[M]**. The existence of B/C does not create a writable
window; it only explains the handler’s panic consistent with the evidence
**[I]**.

Measured facts:

- GFX/Fender write to the protected range: `AMCC Error!`,
  `MCCAFERRLOG[0]=0x04a14100`, panicked task `Trigon` **[M]** (mode 54).
- AMCC lock `0x2000007ec`: `0x1` immediately before sleep and `0x1` after
  wake **[M]** (mode 50).
- Live event-7 command inventory: 643 commands, no destination write to
  `0x2000007ec` **[M]**.
- The reset vector at PA `0x8037b0000` is inside CTRR-A (index `0xdec`,
  raw `0x72e..0xf7a`) **[M]**.

Who can write AMCC config/CTRR? The boot chain is the writer of the ranges
and the lock before XNU (the `chosen/lock-regs` node and the `ctrr-a/b/c`
strings; the exact iBoot write sequence was not re-reversed here) **[B][I]**.
After that the lock is sticky; no AP or coprocessor software path is known to
clear it. The only special requester in the handler is the IODAP, and its
“ignored” path is an error-reporting policy, not an admission. The exact
agent-ID encoding for the AOP/PMP/SIO ports is not known; only `0x88` is
special-cased. The AOP/PMP/SIO ports have not been tested against the CTRR
allowlist; that is the residual hypothesis in §8.

### 4.2 L2C PIO aperture — the CPU-private PIO firewall

The exact 14.1 kernel’s `AppleARM64ErrorHandler` decodes
`L2C <kind> error<reason> from <requester>: … addr=… cmd=…` **[B]**. The
requester field is `(ADR >> 56) & 7` with the table
`0 = cpu0, 1 = snoop, 2 = cpu1, >=3 = UNKNOWN`; all external masters,
including the PMP/AOP and GFX, decode as `snoop` (1) or `UNKNOWN`.

Measured records:

- PMP/AOP 4-byte store to `0x202210084`: accepted; `EDSCR.ERR` **[M]**.
- CPU1 protected EL1 store to the same address: accepted; `EDSCR.ERR` **[M]**.
- Fender 4-byte Device store to the same address: L2 record
  `addr=0x202210084`, `cmd=0x8`, `INF=0x4903`, byte mask `0x3`,
  `L2C PIO error (addr map hole/size mis-match) from snoop` **[M]**.
- Fender 16-byte cached writeback: `bad size` **[M]**.

The descriptor-identical differential in §2.2 proves the aperture is gated by
master port. No writable aperture-map register was found in the kernel; the
kernel only reads/clears the `s3_3_c15_c8/c9/c10` IMPDEF status registers
**[B]**. Lane 6’s H6 (a writable aperture map at `s3_3_c15_c11..c15`) is
unexplored but would only add a port the PMP/AOP already has; it would not
repair the core-side `EDSCR.ERR`.

### 4.3 DAPF

`has-dapf` and `AppleDAPF` strings exist in the generic kernel, but the D101
device tree has no `dapf` node or property, and the live J71t tree has none
**[B][D]**. There is no per-master address filter software to program on this
SoC.

### 4.4 APCIE RID→SID — the only software requester-ID remap

Exact Linux A10 driver **[B]**:

```
PORT_RID2SID            0x00828
PORT_RID2SID_VALID      BIT(31)
PORT_RID2SID_SID_SHIFT  16
PORT_RID2SID_BUS_SHIFT  8
PORT_RID2SID_DEV_SHIFT  3
PORT_RID2SID_FUNC_SHIFT 0
PORT_INT_RID2SID_MAPERR 22
```

Entry = `VALID | (sid << 16) | (bus << 8) | (dev << 3) | func`. The AP writes
one entry per enumerated PCIe function. An unmapped RID raises
`PORT_INT_RID2SID_MAPERR`. This is a **requester-identity check for PCIe**:
a device that forges another function’s RID is either mapped to that
function’s DART stream or rejected. It does not create a non-PCIe port, and
the port base is root-complex MMIO, not device BAR space.

The `no-l1-config-access`/`no-l2-config-access` DT properties are consumed by
`AppleEmbeddedPCIE::start` **[B]**; they gate config-space access, not a
memory firewall. No writable APCIE memory firewall was found in the Linux
driver or the kernelcache.

### 4.5 DART / SMMU — translation, not identity

T8010 DARTs are `dart,s5l8960x` **[D][B]**:

- 4 streams maximum (`DART_S5L8960X_MAX_STREAMS 4`);
- packed TCR at `+0x0c`, 8 bits per stream;
- TTBR at `+0x40 + 4 * (stream * 4 + index)`;
- stream command at `+0x00`, `SID << 8 | select`;
- the display/ISP SMMU front-end mirrors only the per-stream enable bit at
  `+0x0c`; there is no SID/VMID remap field.

A DART stream is selected by the master’s port (or, for PCIe, by RID→SID).
Reprogramming a DART changes the IOVA→PA map for that stream; it does not
change the port or add a new requester. The AP programs the DARTs; the
coprocessor firmware cannot write them unless the AP maps the DART page into
that firmware’s address space, which normal iOS does not.

DART instances: ISP `0x205B28000` (+SMMU `0x205B2C000`, 4 streams),
AVE `0x207C30000` (+SMMU `0x207C20000`, 1 stream), display `0x206304000`
(+`0x206300000`, 4 streams), JPEG0 `0x207B04000`, JPEG1 `0x207B0C000`,
APCIE0 `0x801008000`, APCIE2 `0x803008000`, APCIE3 `0x804008000`.

### 4.6 PMGR: CPU reset/start, AOP debug gate, and SBR bridge settings

Main PMGR: `0x20E000000`, size `0x8C000`. State register layout
(`drivers/pmdomain/apple/pmgr-pwrstate.c`) **[B]**:

```
bit31   RESET (assert = 1)
bit28   AUTO_ENABLE
bits27:24 PS_AUTO
bits19:16 PS_MIN
bit11   PARENT_OFF
bit10   DEV_DISABLE
bit9    WAS_CLKGATED
bit8    WAS_PWRGATED
bits7:4 PS_ACTUAL
bits3:0 PS_TARGET
0xf = on, 0x4 = clock-gate, 0x0 = power-gate
```

Exact CPU/IOP state registers **[D]**:

| Device | Address | Notes |
|---|---:|---|
| CPU0 | `0x20E080000` | `apple,always-on`; reset bit31 |
| CPU1 | `0x20E080008` | `apple,always-on`; reset bit31 |
| SIO_BUSIF | `0x20E080160` | child of SIO_P |
| SIO_P | `0x20E080168` | |
| SIO | `0x20E080170` | `apple,always-on` |
| PMP | `0x20E0802F0` | |
| PMS_SRAM | `0x20E0802F8` | |
| ISP_SYS | `0x20E0802D0` | |
| GFX | `0x20E080328` | |
| VENC_SYS | `0x20E080310` | |
| VDEC0 | `0x20E080300` | |
| PCIE | `0x20E080318` | |
| SEP | `0x20E080400` | `apple,always-on` (locked on) |

AOP PMGR mini: `0x210200000`, size `0x84000`. Its own state registers:

| Device | Address | Notes |
|---|---:|---|
| AOP | `0x210280000` | `apple,always-on` |
| DEBUG | `0x210280008` | CPU debug power gate; the lane-3 C5 knob |
| AOP_GPIO | `0x210280010` | |
| AOP_CPU | `0x210280048` | |
| AOP_FILTER | `0x210280050` | |
| AOP_BUSIF | `0x210280058` | |

The PMGR also exposes the SBR/fabric bridge settings. The D101 ADT has
`#bridges = 14`, `bridge-reg-index = 10`, and `bridge-settings-6/7/8/9/12`
as offset/value pairs. The offsets are `0x00..0x54` and the values are
QoS/ordering/credit-style constants (e.g. `0x334`, `0x6450`, `0x3030`), not
address filters **[I]**. The PMGR `reg` array’s index 10 is `0x7000000`, the
likely SBR/fabric page, but the ADT does not name the bridge base explicitly
**[I]**. A coprocessor with PMGR access can change QoS but, on the evidence
available, not the requester admission list. This is a **bridge config**, not
a firewall.

### 4.7 SIO: remap bridge, shim DMA, and the LPAE mapper

SIO A7IOP wrapper `0x20AE00000`; shim `0x20A000000` **[D][B]**.

Wrapper registers (V2 layout):

| Offset | Role |
|---:|---|
| `+0x08/+0x10` | AP remap low/high (the AP buffer the SIO sees) |
| `+0x18/+0x20` | IOP remap low/high |
| `+0x28/+0x30` | remap size low/high |
| `+0x38` | remap enable |
| `+0x44` | CPU control; bit4 `CPU_RUN` |
| `+0x4000` | mailbox |

The Linux driver maps a coherent AP buffer into the SIO (`remap_ap = dma`,
`remap_enable = 1`) and starts the SIO CPU. The firmware is
`apple/t8010-smartio.bin`; the CPU starts at 0.

The exact SmartIO firmware has its own AArch32 LPAE mapper **[B]**:
the ledger’s `FUN_00001738` entry / Ghidra’s `FUN_00001744` body builds 4 KiB
tables at firmware VA `0xd000`/`0xe000`; the
physical page number is `(param_3 >> 12) | (param_4 << 20)`, and the
descriptor low/high are `flags | pfn << 12` and `flags | pfn >> 20`. Setup
opcode 3 passes a 32-bit page number (`value = dma >> 12` in the Linux
setup commands), so pages above 4 GiB are representable. The mapper is the
gate for a firmware-originated read/write of any PA the SIO port can reach.

The shim DMA descriptors (Linux `apple-sio-dma.c`) are 64-bit
`{addr lo, addr hi, length}` segments in the shared descriptor ring; the
driver fills them with DMA addresses. The SIO has no DART and
`dma_set_mask_and_coherent(64)`, so on the Linux model the address is a
physical address. This is a **host-driven DMA path with the SIO shim port**,
independent of the SIO CPU’s LPAE. Lane 4 calls ordinary SIO DMA
“peripheral-bound”; that is true for the peripheral side, but the memory side
is still a DRAM address. The iOS `AppleSmartIODMA` descriptor convention is
not independently confirmed here, so the first test should use the firmware’s
opcode-3 LPAE path (R1/R2) and only then the raw shim descriptor. Whether the
shim’s port is on the AMCC write allowlist is untested.

### 4.8 Other translation bridges

- **NVMMU/SART** at `0x801004000` (APCIE port0) translates NVMe IOVAs; the
  AP programs it. It is not a requester identity.
- **VXD GART** is a two-level, 40-bit GART inside the VXD block
  (`0x208100000`); no DART. The VXD firmware/driver can map PAs.
- **GFX MMU** is Fender’s own page table in the GFX window; the AP can
  poison its lines (mode 53) and Fender consumes them. This is a translation
  bridge controlled by Fender, not an AP firewall.
- **AES and USB** have no DART; their DMA descriptors carry physical
  addresses. They are host-programmed; a kernel attacker can in principle
  choose the address, but the port is still AES/USB.
- **Display DART** translates framebuffer reads; no display write path to
  CPU-private state was found.

---

## 5. Domain-by-domain audit

### 5.1 AP EL0 / EL1

- Identity: CPU complex port. EL0 has no MMIO; EL1 can map PMGR, the CPU
  debug block, the AMCC and ordinary DRAM.
- (a) EL1 can write ordinary DRAM but not the CTRR range. The KTRR/AMCC lock
  is set; the AMCC handler’s only non-fatal agent is IODAP. EL1 cannot clear
  the lock. **No.**
- (b) EL1 reaches EDITR (mode 49) and gets `EDSCR.ERR`; it can write
  IORVBAR but the lock bit is set; it can assert PMGR CPU reset, but the
  reset vector is fixed and AMCC-covered. **Reached, not sufficient.**
- The AP is the best *driver* of other masters’ DMA engines (SIO shim, DARTs,
  GARTs), but the transaction carries the driven master’s port.

### 5.2 GFX / Fender

- Identity: GFX external accelerator port; no DART; own MMU.
- (a) Mode 54: AMCC rejects the exact protected-range store; the address in
  `MCCAFERRLOG[0]` matches. **No, measured.**
- (b) Mode 55: the exact 4-byte Device PIO to `0x202210084` is rejected at
  the L2 PIO decode before EDITR. **No, measured.**
- Code exec: mode 51 proved a data-only Fender store; mode 53 proved an
  arbitrary ordinary-DRAM write through a poisoned PTE + literal. A full
  firmware reload/patch is feasible (host-loaded image, `restore_image`
  model), but it does not change the port’s firewall status.
- Do not run another GFX requester/instruction/width/adjacent-register
  variant.

### 5.3 SmartIO / SIO

- Identity: SIO CPU port + shim DMA port; no DART; firmware LPAE.
- (a) Untested. The shim DMA descriptor is a 64-bit physical address; the
  firmware opcode-3 LPAE can map a chosen PA. The SIO is always-on. This is
  the cleanest host-driven test of the IOP/external port against AMCC.
- (b) Untested. The lane-4 next flight is a firmware-originated read of the
  AOP wrapper identity `0x210800008` (expected `0x10e00000`) through the
  opcode-3 36-bit LPAE path. Only if that passes should a CPU0 IORVBAR or
  EDSCR read be attempted. Even if the read passes, the core-side EDITR
  refusal remains.
- Code exec: host-loaded ARMv7 firmware, `CPU_RUN`, remap window; a
  jailbroken AP can reload a custom image. This is the easiest IOP code-exec
  path after the AOP/PMP, but it is not needed for the shim-DMA (a) test.

### 5.4 AOP

- Identity: AOP IOP port; no DART; 44-bit DMA; always-on.
- (a) Untested. The AOP code exec is proven; its DMA/`EC0p` path can address
  AP DRAM with the AOP port. The missing test is a harmless write to the
  CTRR range followed by an AP readback.
- (b) Measured: reads AOP wrapper `0x10e00000`, CPU0 EDSCR `0x02013c02`,
  CPU0 IORVBAR `0x049f0001`; writes EDITR accepted but `EDSCR.ERR`; the
  event-7 callback always reads a locked vector; event-7 data is in locked
  AOP SRAM and different-value writes are rejected. **Reached, locked.**
- Code exec: proven via the Trigon veneer (`0x010665e8`, target
  `0x01000848`, deep/return LR `0x01064a8b`/`0x01064ac7`).
- The AOP cannot change the locked event-7 word even with code exec **[M]**.

### 5.5 PMP

- Identity: PMP IOP port; LPAE; retained across sleep.
- (a) Untested. PMP code exec is proven; its LPAE mapper can install a
  temporary Device PTE for a chosen PA. The missing test is a harmless
  CTRR-range write/readback.
- (b) Measured: reads AOP wrapper/EDSCR/IORVBAR; EDITR accepted but
  `EDSCR.ERR`; the earliest P0 retained dispatch reads IORVBAR
  `0x033e8001` (lock=1). **Reached, locked.**
- Code exec: proven via the retained resume (`0x01012800` VA /
  `0x20e512800` PA; saved-context pointer `0x01017384`; resume
  `0x01000968`).

### 5.6 ISP

- Identity: ISP port behind `dart-isp` (4 streams); AArch64 firmware;
  ISP_SYS off in sleep.
- Normal iOS maps PMGR `0x20E084000` and the AOP interrupt page through the
  ISP DART; this proves DART-to-MMIO routing, not CPU-private admission.
- (a) Untested. The AP can program a DART leaf for a CTRR-range PA and have
  the ISP firmware write it; the port is still ISP.
- (b) Untested. A DART leaf for CPU0 IORVBAR/EDSCR is the read
  discriminator. The core-side refusal applies if it reaches EDITR.
- Code exec: host-loaded AArch64 firmware; replace the image before start.
  The blocker is the AppleH9CamIn power/quiescence lease, not the payload.

### 5.7 Display

- Identity: display port behind `dart-disp0` (4 streams). The display pipe
  reads framebuffers; no CPU/firmware code-exec path was found.
- (a) No write primitive found; the DART is read-oriented. **No evidence.**
- (b) No EDITR/PMGR path; display cannot redirect a core. **No.**
- A display DART leaf could be pointed at DRAM, but the display does not
  write it in a controllable way.

### 5.8 AES

- Identity: AES DMA port; no DART; fixed-function. `IOAESAccelerator` has a
  user client with an FDR-key entitlement; `performAES` prepares
  plainText/cipherText descriptors.
- (a) Untested and low probability. A kernel attacker can in principle
  supply a descriptor whose destination is a CTRR-range PA; whether the AES
  port is AMCC-exempt is unknown and unlikely (fixed-function crypto is not
  a kernel-text writer). **~2–5%.**
- (b) No code exec; cannot touch IORVBAR/EDITR/PMGR.

### 5.9 AVE / VXD

- AVE: ARM32 host-loaded firmware; `dart-ave` (1 stream); normal driver maps
  PMGR `0x20E088000`; no CPU-private mapping. Code exec feasible. (a)/(b)
  untested; external accelerator port likely treated like GFX. **~3–8%.**
- VXD: unsigned META firmware; own 40-bit GART; no DART; no observed MMIO
  mapping. Code exec feasible. (a)/(b) untested; GART can express the
  target PAs, but the port policy is unknown. **~3–8%.**

### 5.10 ANS / NVMe

- Identity: APCIE port0 → `nvme-mmu0`/SART + `dart-apcie0`; PCIe RID→SID.
- The AP controls the SART/DART; the NVMe controller cannot reprogram them.
  No AP-loadable controller firmware path was found.
- (a) A malicious NVMe device could DMA only to its mapped IOVA; the port is
  PCIe. **Low, <3%.**
- (b) No path to IORVBAR/EDITR/PMGR. **No.**

### 5.11 USB

- Identity: USB complex `0x20C900000`; no DART; DMA descriptors from the
  driver. No controller code-exec path was found.
- (a) A kernel attacker can forge a DMA address; the port is USB. **Low,
  <2%.**
- (b) No path to CPU-private/PMGR. **No.**

### 5.12 SEP (excluded reference)

- Identity: SEP secure port `0x20DA00000`; own secure memory/xART. SEP is
  deliberately out of scope. It is the one domain with a documented secure
  memory path, but it is not a candidate for this post-iOS warm-jump and is
  not analysed further.

### 5.13 BootROM / iBoot

- The boot chain is the only domain that legitimately writes the AMCC CTRR
  ranges, the lock, and IORVBAR before KTRR locks. The exact iBoot image has
  `amcc`, `ctrr-a`, `ctrr-b`, `ctrr-c`, `chosen/lock-regs`.
- A BootROM (checkm8) or iBoot patch can set IORVBAR to the retained m1n1
  entry and/or leave the lock clear. This is a **boot-chain** workstream,
  not a post-iOS bus-master route; it has the highest probability if the
  owner allows the boot-firmware patch, but it does not answer “which
  domain can write after lock” (it writes before the lock).
- The event-7 pre-lock arrangement is the same class: it requires writing the
  AOP SRAM before `AOP_SRAM_LOCK_SET`, which only the boot chain or an
  early-boot AP can do.

### 5.14 Secure monitor / manufacturing debug

- The EL3 secure monitor is the only software domain above EL1. The kernel’s
  SMC uses are power/charging/AOP SMC services, not a general “write AMCC /
  IORVBAR” service; no such SMC was found.
- The manufacturing debug path is the DAP/IODAP. The DAP APB-AP is at
  `0xc2010000`/`0xc2110000` only through SWD; there is no system-mapped
  alias. `effective-production-status-ap` gates CoreSight; on the D101 unit
  it is 0, so CoreSight is enabled, but the DAP itself is still physical.
- The IODAP agent ID `0x88` is the only AMCC special case; it is a debug
  port, not software-reachable. A hardware debugger can write protected
  memory/CPU debug; from software, this domain is **not available**.

---

## 6. Exact smallest read discriminators

Reads are safe; a read that returns the expected value proves the master’s
port reaches the target **block**, not that a write is admitted. The ladder
is: identity → PMGR → CPU-private → write.

| # | Master | Read | Expected | What it proves | Risk |
|---|---|---|---|---|---|
| R1 | SIO firmware (opcode-3 LPAE) | AOP wrapper identity `0x210800008` | `0x10e00000` | SIO LPAE maps a peripheral PA and the SIO port is admitted to the AOP page | none (read) |
| R2 | SIO firmware | CPU0 IORVBAR low `0x202050000` | `0x…0001` (locked) | SIO port reaches CPU-private PIO | none |
| R3 | SIO firmware | CPU0 EDSCR `0x202210088` | `0x02013c02` awake / `0x03053d13` held | SIO reaches the debug block | none |
| R4 | ISP firmware (DART leaf) | AOP identity `0x210800008` | `0x10e00000` | ISP DART + port reach external MMIO | none |
| R5 | ISP firmware | CPU0 IORVBAR `0x202050000` | `0x…0001` | ISP port reaches CPU-private PIO | none |
| R6 | AVE firmware (DART leaf) | PMGR `0x20E088000` | driver-known | AVE DART maps PMGR (already normal) | none |
| R7 | AVE firmware | AOP identity / CPU0 IORVBAR | as above | AVE port admission | none |
| R8 | VXD firmware (GART) | AOP identity / PMGR page | as above | VXD GART maps external PA and port admission | none |
| R9 | GFX/Fender | AOP identity via init mapping | `0x10e00000` | GFX external MMIO mapping | already largely proven |
| R10 | PMP | AOP wrapper/EDSCR/IORVBAR | measured | PMP port reaches CPU-private | none; already done |
| R11 | AOP | AOP wrapper/EDSCR/IORVBAR | measured | AOP port reaches CPU-private | none; already done |
| R12 | AP EL1 | AMCC lock `0x2000007ec` | `0x1` | lock state | none |
| R13 | AP EL1 | PMGR CPU0 state `0x20E080000` | on/reset bits | PMGR state | none |
| R14 | AP EL1 | APCIE RID2SID entry `0x801000828` | valid+SID+RID | PCIe RID map | none |
| R15 | AP EL1 | SIO remap `0x20AE00000+0x08..0x38` | driver values | SIO bridge state | none |

The **write** discriminator, only after the corresponding read passes:

- SIO/AOP/PMP/ISP/AVE/VXD: 32-bit write to a harmless, non-executed word
  inside the CTRR range (e.g. the `__LAST+0x100` padding used in mode 54),
  followed by an AP readback and exact restoration. This is the only way to
  prove (a). Do not point it at live code or `__pinst`.
- CPU debug: the lane-3 self-verifying EDITR probe
  (`msr dbgdtr_el0, x0` → read DTR, `movz` → read DTR, restore), not a bare
  `nop`.
- PMGR: a read/compare of `0x20E080000` is enough; a reset write is a
  destructive test and should not be the first discriminator.

---

## 7. How to gain code execution in promising masters

| Master | Current state | Exact path |
|---|---|---|
| AOP | **Proven** | Trigon veneer `0x010665e8`, target `0x01000848`, deep/return LR `0x01064a8b`/`0x01064ac7`; bounded callback in the power-state transition; no reset needed |
| PMP | **Proven** | Retained resume at VA `0x01012800` / PA `0x20e512800`; saved-context pointer `0x01017384`; resume `0x01000968`; tail-chain Apple’s restore |
| SIO | Feasible, not flown | Host-loaded `t8010-smartio.bin`; A7IOP wrapper `0x20AE00000`; `CPU_RUN` bit4 at `+0x44`; remap AP buffer at `+0x08..0x38`; reset via `ps_sio`/`ps_sio_p`/`ps_sio_busif` if needed. The image is host-loaded ARMv7; a jailbroken AP can patch the remap buffer before `CPU_RUN` |
| ISP | Feasible, not flown | Host-loaded AArch64 image behind `dart-isp`; CPU wrapper `0x205C00000`, control `0x205C00044` (`0x30` start); `AppleH9CamIn` maps `0x20E084000`; replace the image before start; the blocker is the camera power/quiescence lease |
| GFX | Feasible, partly proven | Host-loaded ARM32 RTBuddy; window/Fender `0x201D00000`; `restore_image` zero/copy model; Fender run `+0x2048`, power `+0x1000`; mode 51/53 already prove a data-only store and an arbitrary ordinary-DRAM write; a full firmware reload is the code-exec route |
| AVE | Feasible, not flown | Host-loaded ARM32 `ave-t8010.bin`; CPU `0x207C80000`; DART `0x207C30000`; reset `ps_venc_sys`; replace the image |
| VXD | Feasible, not flown | Unsigned META firmware; `0x208100000`; own 40-bit GART; reset `ps_vdec0`; replace the image |
| ANS/NVMe | No AP-loadable code | NVMMU/SART + DART0; no independent requester path |
| USB/display/AES | No code exec | Fixed-function or no CPU; DMA only |

The AOP/PMP are already code-executable; their limitation is hardware policy,
not code execution. SIO is the next IOP code-exec target because it is
always-on and its firmware is host-loaded. ISP/GFX/AVE/VXD are useful only
for pre-sleep preparation; they lose power in deep sleep.

---

## 8. Ranked routes and probabilities

Probabilities are engineering priors, not measured success rates, and are not
independent. “Post-iOS” means from a jailbroken/EL1 iOS without a boot-chain
patch.

### 8.1 (a) AMCC/KTRR-protected DRAM write after lock

| Rank | Route | Mechanism | Decisive gate | P |
|---:|---|---|---|---:|
| 1 | SIO shim DMA (opcode-3 LPAE is the read gate) | AP drives the SIO shim with a 64-bit physical descriptor; or the SIO CPU maps a PA through the firmware LPAE | SIO port on the AMCC write allowlist; harmless CTRR-range write lands | 10–18% |
| 2 | AOP DMA / `EC0p` | Proven AOP code exec sets the AOP DMA address; AOP port writes the CTRR range | AOP port on the AMCC write allowlist | 8–15% |
| 3 | PMP LPAE | Proven PMP code exec installs a Device PTE for the CTRR range and writes | PMP port on the AMCC write allowlist | 8–15% |
| 4 | ISP/AVE/VXD DART/GART | Firmware maps the CTRR range and writes | External accelerator port admitted to CTRR | 3–8% |
| 5 | AES/USB/display/ANS DMA | Host-programmed descriptor to the CTRR range | Fixed-function port admitted to CTRR | 2–5% |
| 6 | PCIe RID impersonation | Forged RID maps to another PCIe stream | Only PCIe streams; no non-PCIe port | <2% |
| — | BootROM/iBoot/IODAP | Writes before lock or via hardware debug | Requires boot-chain patch or physical DAP | 100% with access; not post-iOS |
| — | GFX/Fender | Mode 54 | Rejected at AMCC | **closed [M]** |
| — | SEP | Excluded | — | excluded |

The combined probability that some *normal post-iOS* domain can write the
CTRR range is **≈15–25%**, and it rests almost entirely on the untested IOP
allowlist (SIO/AOP/PMP). The measured evidence (AMCC handler’s only special
agent is IODAP; GFX rejected; lock sticky) makes “none” the better prior.

Ranking caveat: the AOP and PMP are the *more mature* code-execution targets
(proven), and their DMA/LPAE write tests are no harder than the SIO shim
test. The SIO is ranked first only because the shim-DMA test needs no new
code execution and the SIO is always-on. If the iOS SIO descriptor convention
cannot be confirmed quickly, run the AOP or PMP CTRR-range write first; the
hardware question is identical (is this IOP port on the AMCC write allowlist?)
and the AOP/PMP vehicles already exist.

### 8.2 (b) CPU-private control for a pre-lock redirect

| Rank | Route | Mechanism | Decisive gate | P |
|---:|---|---|---|---:|
| 1 | Busy-core halt/breakpoint + EDITR (lane 3 C1/C4) | Halt a genuinely busy core (not state L/R), then the self-verifying EDITR probe; if it consumes, inject `msr dlr_el0` and restart | A10 ED unit executes an instruction on a busy-core halt, or a pre-lock breakpoint at `0xfffffff00713845c` fires | 15–25% |
| 2 | SIO requester to CPU-private | Lane-4 AOP identity read → CPU0 IORVBAR/EDSCR read → EDITR | SIO port admitted to CPU-private; core still must execute the instruction | 8–15% |
| 3 | ISP/AVE/VXD requester | DART/GART leaf to CPU0 IORVBAR/EDSCR then EDITR | External accelerator port admitted to CPU-private | 4–10% |
| 4 | PMGR reset/start + IORVBAR | IOP asserts CPU0 reset, then writes IORVBAR before the vector | IORVBAR lock must clear on reset; measured locked at P0 | <5% |
| 5 | CTI/cross-trigger | Trigger/halt only | No PC-set mechanism | <2% |
| 6 | DTR/DLR without EDITR | Architectural: DLR is only accessible by injected MRS/MSR | No memory-mapped DLR | **closed** |
| 7 | Cache/debug fill | Fill a protected line with attacker bytes | KTRR physical-fetch rule; line cannot be dirtied | **closed [M]** |
| 8 | Post-lock private DRAM execution | PTE/PXN/APRR variants | KTRR rejects the physical fetch | **closed [M]** |
| — | AOP/PMP EDITR in L/R | Already measured | `EDSCR.ERR`; IORVBAR locked | **closed [M]** |
| — | GFX/Fender EDITR | Mode 55 | L2 PIO reject | **closed [M]** |
| — | Boot-chain iBoot patch | Set IORVBAR/AMCC before lock | Boot-firmware patch allowed | 85–95% with access; different workstream |

The combined probability of a post-iOS (b) redirect is **≈20–30%**, with the
busy-core debug test carrying most of it. The fabric is not the blocker for
the AOP/PMP; the core/unit is. A new bus master only helps if it reaches the
debug block **and** the core executes the transfer, which the PMP/AOP already
fail.

### 8.3 What the audit changes

1. The AMCC is an **address firewall with one debug exception**, not a
   per-master policy that a coprocessor can be promoted into. “AMCC Error from
   IODAP (ignored)” must not be read as “IODAP writes succeed.”
2. The L2C PIO aperture is a **separate** firewall from the AMCC. The AOP/PMP
   are on the PIO allowlist; that does not imply CTRR write authority.
3. The only software requester-ID remap is APCIE RID→SID, and it is
   PCIe-only, AP-programmed, and error-checked.
4. The IOP class (AOP/PMP/SIO) is the only untested (a) family; the SIO shim
   DMA is the cheapest test because it needs no code exec.
5. The remaining (b) work is a core-state/debug-entry problem, not a
   bus-master problem: busy-core halt/breakpoint, then EDITR.

---

## 9. Matrix

Legend: **NO [M]** measured negative; **NO [B]** closed by binary/architecture;
**LOCKED [M]** reached but lock/refusal measured; **OPEN** untested;
**N/A** no mechanism; **EXCL** excluded.

### 9.1 (a) AMCC/KTRR-protected DRAM write after lock

| Domain | Port identity | Translation | AMCC write verdict | Evidence |
|---|---|---|---|---|
| AP EL0 | CPU complex | CPU MMU | NO | no MMIO; KTRR/AMCC |
| AP EL1 | CPU complex | CPU MMU | NO [M] | lock set; KTRR |
| GFX/Fender | GFX external | own MMU | **NO [M]** | mode 54 |
| SIO CPU | SIO IOP | firmware LPAE | OPEN | lane-4 path |
| SIO shim | SIO shim DMA | none (PA) | OPEN | host-driven descriptor |
| AOP | AOP IOP | none/DMA | OPEN | code exec proven; write untested |
| PMP | PMP IOP | LPAE | OPEN | code exec proven; write untested |
| ISP | ISP | DART 4 | OPEN (low) | external port likely blocked |
| Display | display | DART 4 | N/A | no write path |
| AES | AES | none | OPEN (low) | fixed-function |
| AVE | AVE | DART 1 | OPEN (low) | external port |
| VXD | VXD | GART | OPEN (low) | external port |
| ANS/NVMe | PCIe | NVMMU/SART+DART | NO (low) | PCIe port; no code exec |
| USB | USB | none | OPEN (very low) | DMA only |
| SEP | SEP | secure | EXCL | out of scope |
| BootROM/iBoot | boot | none | **YES before lock** | boot-chain only |
| IODAP/DAP | debug | DAP | error ignored, not accepted | hardware only |

### 9.2 (b) CPU-private control surfaces

| Domain | IORVBAR | PMGR reset/start | EDITR/DTR/DLR | CTI | Cache/debug fill | Verdict |
|---|---|---|---|---|---|---|
| AP EL0 | no | no | no | no | no | NO |
| AP EL1 | LOCKED [M] | writable, no redirect | accepted → `ERR` [M] | no redirect | closed [M] | NO |
| GFX/Fender | blocked | writable? no redirect | L2 reject [M] | no | closed | **NO [M]** |
| SIO | OPEN | writable? | OPEN | no | closed | OPEN (low) |
| AOP | LOCKED [M] | writable? no redirect | accepted → `ERR` [M] | no redirect | closed | **LOCKED [M]** |
| PMP | LOCKED [M] | writable? no redirect | accepted → `ERR` [M] | no redirect | closed | **LOCKED [M]** |
| ISP | OPEN (low) | writable? | OPEN (low) | no | closed | OPEN (low) |
| Display | no | no | no | no | no | NO |
| AES | no | no | no | no | no | NO |
| AVE | OPEN (low) | writable? | OPEN (low) | no | closed | OPEN (low) |
| VXD | OPEN (low) | writable? | OPEN (low) | no | closed | OPEN (low) |
| ANS/NVMe | no | no | no | no | no | NO |
| USB | no | no | no | no | no | NO |
| SEP | EXCL | EXCL | EXCL | EXCL | EXCL | EXCL |
| BootROM/iBoot | **YES before lock** | yes | n/a | n/a | n/a | boot-chain only |
| Secure monitor/DAP | hardware only | hardware only | hardware only | hardware only | hardware only | hardware only |

### 9.3 Ranked summary

| Rank | Route | Question | P |
|---:|---|---|---:|
| 1 | Boot-chain iBoot patch (if allowed) | (a)+(b) before lock | 85–95% with access |
| 2 | Busy-core halt/breakpoint + EDITR | (b) post-iOS | 15–25% |
| 3 | SIO shim DMA (opcode-3 LPAE read gate) | (a) post-iOS | 10–18% |
| 4 | AOP DMA/`EC0p` | (a) post-iOS | 8–15% |
| 5 | PMP LPAE | (a) post-iOS | 8–15% |
| 6 | SIO requester to CPU-private | (b) post-iOS | 8–15% |
| 7 | ISP/AVE/VXD requester | (a)/(b) post-iOS | 3–10% |
| 8 | PMGR reset/start + IORVBAR | (b) post-iOS | <5% |
| 9 | AES/USB/display/ANS DMA | (a) post-iOS | 2–5% |
| 10 | PCIe RID impersonation | (a)/(b) | <2% |
| — | Cache/debug fill; post-lock private DRAM | (b) | closed |

The single best post-iOS experiment remains the lane-3 busy-core debug test:
it is the only route that can produce a pre-lock PC redirect without a new
fabric/firewall assumption. The single best (a) experiment is the SIO
shim-DMA/opcode-3 harmless CTRR-range write, because it needs no new code
execution and directly tests the only untested IOP allowlist hypothesis.

---

## 10. Closed / do not reopen

- GFX/Fender → AMCC-protected DRAM (mode 54, `MCCAFERRLOG` address match).
- GFX/Fender → CPU0 EDITR (mode 55, L2 PIO reject).
- PMP/AOP late IORVBAR writes (P0 read `0x033e8001`, lock=1).
- Event-7 edit after `AOP_SRAM_LOCK_SET` (AP and AOP different-value writes
  rejected; ordinary AOP code exec cannot change it).
- Post-lock private-DRAM execution (KTRR physical-fetch rule; PTE/PXN/APRR
  variants).
- Direct EDITR in the A10 reset-derived states L/R (`EDSCR.ERR`).
- DLR/PC by address without EDITR (architectural).
- CTI as a redirect (trigger/halt only).
- DAPF/SID/VMID spoofing (no DAPF node; no SID/VMID remap).
- AMCC lock open after sleep (`0x2000007ec` = 1 before/after).
- “AMCC Error from IODAP (ignored)” as an admission proof.

---

## 11. Artifacts consulted

- `docs/kpp/A10-WARM-JUMP-LEDGER.md` — modes 50/53/54/55, PMP/AOP receipts,
  AMCC lock, reset vector.
- `docs/kpp/research/lane6-fabric-l2-requester-20261213.md` — L2C decoder,
  descriptor-identical differential, DAPF/DART/AMCC negatives.
- `docs/kpp/experiments/a10-debug-fabric-aliases-lane3-20261213.md` — ED
  geometry, aliases, CTI, DAP, C1/C4.
- `docs/kpp/experiments/a10-aop-sleep-entry-20261210.md` — event-7 slots,
  AOP code exec, IORVBAR lock.
- `docs/kpp/experiments/a10-pmp-postwake-mmio-20261210.md` — PMP code exec,
  LPAE, MMIO probabilities.
- `docs/kpp/experiments/a10-coprocessor-warm-jump-20261210.md` — prior
  matrix and falsified items.
- `docs/kpp/experiments/a10-isp-foreign-requester-20261210.md`,
  `a10-gfx-foreign-requester-20261210.md` — ISP/GFX requester ladders.
- `docs/kpp/experiments/a10-el1-editr-rop-20261212.md` — protected-EL1 EDITR
  receipt (mode 49).
- `build/adt-dl-t8010/d101.json` / `.txt` — D101 ADT.
- `build/firmware/private/IODeviceTree.txt` — live J71t MMIO aperture.
- `build/orchard-pr2/cs/a10-pr/arch/arm64/boot/dts/apple/t8010*.dtsi` and
  `drivers/{soc/apple,iommu,pci/controller,pmdomain/apple,dma}` — exact
  PMGR/DART/APCIE/SIO/ISP/AVE/VXD register layouts.
- Ghidra `:8784` — exact 18A8395 kernelcache: AMCC handler
  `FUN_fffffff006d43830`; `AppleEmbeddedPCIE::start`
  `FUN_fffffff006798778`.
- Ghidra `:8795` — exact T8010 SmartIO firmware: LPAE mapper
  `FUN_00001744`; `:8796` — exact 18A8395 iBoot strings
  (`amcc`, `ctrr-a/b/c`, `chosen/lock-regs`).
- Artifact hashes: kernelcache `ee5f45bd…d58419`; D101 JSON
  `c8316317…36f8b2`; iBoot `f8d2bf0b…8a8d72bb`; SmartIO
  `408adbb0…140bcb`.

---

### Final statement

The A10 does not have a single “privileged bus master” that can write
everything. It has **separate firewalls keyed to hard-wired ports**:

- the AMCC/CTRR rejects protected DRAM writes from every normal agent;
  the IODAP’s errors are ignored, not accepted;
- the L2C PIO aperture admits the CPU complex and the AOP/PMP IOP class to
  CPU-private PIO, but the A10 core then refuses the EDITR instruction in the
  states we can create;
- GFX/Fender is explicitly excluded from both;
- the only software requester-ID remap is APCIE RID→SID, and it is PCIe-only.

The remaining post-iOS path is therefore a **core/debug-entry** problem
(busy-core halt or pre-lock breakpoint, then EDITR), not a hunt for a more
privileged bus master. The remaining (a) path is the untested IOP/external
allowlist, with the SIO shim DMA as the cheapest harmless discriminator.
Everything else is either measured closed or requires the boot chain or the
physical debug port.
