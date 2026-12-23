# Lane 10 — Non-A7IOP media/DMA requesters and fabric topology (A10/T8010)

Date: 2026-12-23. Research only: no device, source, build, ledger edit, new
service, or subagent. Target: iPhone9,3 / D101AP / T8010 / iOS 14.1 18A8395.

Artifacts verified for this report:

- Exact kernelcache `build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`,
  SHA-256 `ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419`.
  Shared Ghidra `:8784` `get_program_info` reports the same SHA-256, image base
  `fffffff00564c000`, max `fffffff007d0bfff`.
- Exact D101 ADT `build/adt-dl-t8010/d101.json` = `build/kc/iphone7/dt/d101.json`,
  SHA-256 `c8316317b47550789b7be08e4d7015e81933595728554b2b624487874036f8b2`.
- Reversed A10 Linux tree `build/orchard-pr2/cs/a10-pr/` (DTS, PMGR, DART,
  ISP/AVE/VXD, ADBE, ANS/NVMe/NVMMU, USB-complex drivers).
- `build/firmware/private/IODeviceTree.txt` is live J71t (A9 iPad5), not D101.
  `build/video/AppleD5500.anno.txt` belongs to kernel version 22.6.0 with
  different addresses (AppleD5500 string offset `0x5560...`, not exact
  `0x5876d60`); neither was used as exact-target evidence.

Tags: **[O]** already measured in the ledger; **[B]** exact target
kernelcache/ADT; **[S]** A10 driver/source; **[I]** inference; **[U]** unknown
or unmeasured.

## Result

No non-A7IOP requester is **observed or proven** to have authority beyond
AP/Fender/SmartIO/AOP/PMP. ISP, AVE, VXD, display, USB and AES each lack at
least one required edge in a complete chain to m1n1 and Linux with MMU on.

One genuinely distinct, untested candidate remains: **APCIE port 0 / ANS NVMe
using the NVMMU FlatDMA TCB's raw physical-page list to write CTRR-protected
DRAM** (Candidate 1). Its geometry is not a DART/SID change, not a CPU-private
PIO read, and not another EDITR attempt. The missing edge is specifically
whether the APCIE/NVMe physical requester is admitted by AMCC to write
protected DRAM. There is no evidence it is; if AMCC rejects all non-IODAP
ports (lane 01) the candidate is dead without a flight.

## Candidate 1 — ANS/NVMe NVMMU FlatDMA raw-PFN write over the APCIE port

### Evidence

- Exact D101 ADT **[B]**: `apcie@610000000` has `#ports = 4`; `nvme-mmu0@601004000`
  (`nvme-mmu,t8010`) has `virtual-base = 0x40000000`,
  `sart-virtual-base = 0xbc000000`, `sart-region = 0`, `sgl-entries = 256`,
  `tags = 64`; `dart-apcie0@601008000` has `vm-size = 0x3c000000`,
  `vm-offset = 0x800000080000000`, `dart-options = 7`.
  Linux D101 `iommu-map` routes PCIe RID `0x100` through `pcie0_dart0`.
- Exact 18A8395 kernelcache **[B]**: contains `AppleANS3NVMeController`
  (string `fffffff005bda801`) and `AppleNVMeMMU` (string `fffffff005bcd1f7`).
  The `AppleNVMeMMU` start/configuration body at `fffffff0069c684c` references
  the `AppleNVMeMMU:%d ...` strings and allocates/maps the TCB, SGL and
  scratch-page regions; `sart-region` and `sart-virtual-base` are read there.
- A10 Linux port of that structure **[S]**:
  `drivers/pci/controller/pcie-apple-h9p.c:306-348, 2050-2061, 2280-2314`
  defines 0x80-byte TCB entries with fields `FLAGS`, `NPAGES`, `PAGE0`, `SGL`;
  `FLATDMA_BASE = 0x40000000`, stride 8 MiB, SGL up to 256 entries. It writes
  each page as `pages[i] >> 12` into the SGL and `pages[0] >> 12` into
  `TCB_PAGE0` (`:2288, :2304`), and returns IOVA
  `0x40000000 + tag*8 MiB` (`:2314`).
  `drivers/nvme/host/pci-apple-ans.c:624,648` obtains the page list with
  `page_to_phys(...)` (raw physical pages, not DART IOVAs) and sets
  `NVME_CMD_APPLE_ANS_FLATDMA` with `prp1 = flatdma + offs` (`:784-801`).
  `include/linux/apple-ans.h:12-22` gives 4 KiB pages and 256-page records.
- Consequence **[S]/[I]**: a normal NVMe read command (controller writes host
  memory) with the FlatDMA flag can be directed to any 4 KiB physical page by
  choosing the TCB's 32-bit page number, and can write a 512 B/4 KiB block
  whose contents come from a chosen disk LBA. It needs no external device, no
  malicious controller firmware and no DART map; the transaction leaves on
  the APCIE port. Whether NVMMU hardware accepts a PFN outside RAM is **[U]**:
  no bound check appears in the driver or ADT, but hardware may filter it.

### Why existing negatives do not already falsify it

- Ledger mode 54 measured AMCC rejecting the **GFX/Fender** requester
  (`MCCAFERRLOG[0]=0x804a14100`), not APCIE/NVMe **[O]**.
- Modes 55 and 66 were the **L2 CPU-private PIO aperture** and SmartIO/AP
  requesters **[O]**; they do not measure a 512 B block write to protected DRAM.
- AOP/PMP reaching EDITR and receiving `EDSCR.ERR` is a **core-side** debug
  refusal **[O]**; this candidate does not use EDITR or read CPU-private state.
- DART/TCR/SID observations do not settle this: the FlatDMA TCB contains raw
  physical page numbers, and the physical requester is still the fixed APCIE
  port.

### Complete chain if the missing edge exists

1. Existing jailbroken AP (CPU1) stages m1n1 in retained ordinary DRAM **[O]**.
2. AP programs a free NVMMU tag/TCB so one 4 KiB page maps to the CPU0 reset
   vector page at PA `0x8037b0000` (entry at `+0x400`; ledger/CPU0 IORVBAR
   evidence), and issues an NVMe read whose 512 B block patches the entry to
   branch to the staged m1n1 before the KTRR lock stores at `+0x45c..+0x468`.
3. AP performs required cache visibility/flush and triggers the existing CPU0
   reset/CWRR path (lanes 05/08 own the trigger and patch contract).
4. CPU0 executes the patched reset vector while KTRR is still clear; m1n1 runs
   and boots Linux. Because the lock sequence was skipped, subsequent Linux
   MMU-on execution is not blocked by KTRR; this is not an MMU-off-only entry.
5. The write is completed before any sleep; NVMe need not survive sleep.

### Strongest objection / falsifier

AMCC appears to be an address firewall with no known per-port admission field
other than the special IODAP agent; it very likely rejects APCIE writes exactly
as it rejected Fender. That would falsify the candidate. Also possible **[U]**:
NVMMU masks or rejects non-DRAM PFNs before the fabric, so the request never
reaches AMCC; or the PCIe write arrives with transaction size/ordering the
AMCC path rejects. If lane 01/lane 02 establish AMCC rejects every non-IODAP
port structurally, this candidate collapses without a flight.

### Smallest decisive test SPECIFICATION (not code, not an action to run now)

- Preconditions: system awake, CPU0 quiescent or at a safe point; identify a
  verified-unused 512 B block in the post-image padding inside the live AMCC
  range `[0x802dd4000,0x804f04000]` (mode-63 result; e.g. after `__LAST`,
  never live code/pointers). Pre-read and preserve the original 512 B; prepare
  a disk LBA with a distinct sentinel; secure a free NVMMU tag/TCB and the
  exact restore sequence.
- Control: use the same TCB/NVMe read path to write the sentinel to an
  ordinary DRAM scratch page and read it back, proving TCB/FlatDMA works.
- Target test: repeat with the TCB page list pointing at the protected padding
  page, one 512 B NVMe read. Observe: controller completion, AP readback,
  AMCC interrupt/panic and `MCCAFERRLOG0`.
- Positive only if the sentinel appears in protected padding without an AMCC
  error; then restore the original 512 B and TCB/registers. Negative if AMCC
  rejects/panics or the block is unchanged with no error. The latter closes
  the APCIE/NVMe port question.

### Implementation unknowns

Exact hardware treatment of non-DRAM TCB PFNs; safe tag/TCB ownership in live
iOS; quiescing live storage I/O; whether the reset-vector page can be modified
coherently and seen by CPU0 reset instruction fetch; exact 512 B patch layout
(lane 08); NVMMU/DART/SART restore path. No implementation is proposed here.

## Grounded negatives for the other non-A7IOP classes

- **ISP** **[B]/[S]**: D101 `isp` (`0x205b00000/0x140000`, `dart-isp` at
  `0x205b28000` + SMMU `0x205b2c000`) is an AArch64 firmware CPU whose DART
  maps a 0x70000000-byte window; `t8010_isp.c:6-24, 1435-1583` and the existing
  package show normal iOS maps PMGR/AOP MMIO through its DART; its own
  `dart-isp` power gate is 32 under the ISP power domains **[B]**. It can issue
  4 B Device PIO if powered, but it is off in sleep and is a media/snoop port;
  another CPU-private PIO admission only tests the same L2 gate and cannot
  cure the measured core-side `EDSCR.ERR` refusal. No m1n1/Linux chain.
- **AVE** **[B]/[S]**: D101 `ave` (`0x207d00000/0x300000`, CPU `0x207c80000`,
  PMGR `0x20e088000/0x4000`, `dart-ave` at `0x207c30000`) has an ARM32
  firmware behind `dart-ave`; `ave_hw.c:1258-1307` maps the PMGR page through
  DART with `dma_map_resource`, proving MMIO precedent, but `ps_venc_sys` is
  off in sleep, and its port class is media/snoop with no special authority.
  Same ceiling as ISP; not a complete route.
- **VXD** **[B]/[S]**: exact `AppleD5500::initialize_gart` body at
  `fffffff0064edff0` writes `(PA >> 8 & 0xfffffff0) | 1` (`0x1020` MTX GART
  directory, 4 KiB pages, 40-bit PA). No Device/AttrIdx or cache attribute
  bits exist in the entry; `ps_vdec0` is off in sleep; the GART has no observed
  MMIO mapping and the META core is not a 4 B Device-PIO master. A firmware
  patch cannot manufacture a Device transaction class through this GART.
- **Display** **[B]/[S]**: exact D101 `disp0` (`0x206200000/0x9000`, eight
  more windows) and `dart-disp0`/SMMU (`0x206304000`, `0x206300000`,
  `bypass-address=0x80000000800`), with FE/BE marked always-on in
  `t8010-pmgr.dtsi`. Linux `adbe_drv.c:9-38, 1257-1324` shows the pipe only
  fetches plane bases/strides; there is no writeback engine. The DART error
  reflector (`apple-dart.c:74-86, 838-846`) is a page-number target to which a
  faulting transaction is redirected (direction/requester of that master), not
  a new write master. Display cannot write memory; not a candidate.
- **USB** **[B]/[S]**: exact D101 `usb-complex` (`0x20c900000/0xa0`, no
  `iommu-parent`; 48-byte `usb_widget` contains offsets `0x1c/0x3c/0x5c` and
  values `0x8/0/0x8`). Linux `apple-usbcomplex.c:19-25, 92-157` and
  `t8010.dtsi:669-731` show a 32-bit USB DMA address remapped by an
  AP-writable upper nibble (DRAM base value `0x8`, enable bit 8), and
  `apple-a7-wlan-hcd.h:68-91` enforces `DMA_BIT_MASK(32)` with
  `dma-ranges` to DRAM. AP can change that nibble to target SoC MMIO addresses,
  but DWC2/EHCI/OHCI only execute payload DMA on USB bus packets from a host or
  device; untethered there is no peer and descriptor/status writeback targets
  only the controller's own descriptors. No autonomous write; not always-on in
  sleep. No complete chain.
- **AES** **[B]/[S]**: D101 `aes@20a108000` (`0x4000`) plus `0x2102d0000`
  window has no `iommu-parent`, no power gate (only `AES0-CLK` clock gate), and
  PMGR `aes-domain-hack=1`. Exact kernelcache `AppleS8000AES` bodies at
  `fffffff006870d18` (`_configureAES`), `fffffff006871784` (command
  submitter), `fffffff006871b50` (16-byte descriptor builder) and
  `fffffff0068720a4` (FIFO writer) show a linear source/destination DMA
  descriptor with 40-bit physical addresses (`word0 = 0x50000000 | flags |
  length[23:0]`, `word1 = dest[39:32] | src[39:32]<<16`, `word2=src[31:0]`,
  `word3=dest[31:0]`). This is a distinct AP-triggerable port with no DART, but
  it is a block-cipher engine (16 B blocks; content is cryptographically
  transformed under key policy), not a general 4 B Device-PIO master; crypto
  attacks/key extraction are out of scope. It has no demonstrated AMCC/L2
  authority and cannot fix the core-side EDITR refusal. No candidate; if a
  second independent port-authority check is ever wanted, only a harmless
  protected-padding DMA write with no crypto weakening would qualify.
- **Other media/DMA blocks** **[B]/[S]**: scaler and JPEG0/1 are separate DART
  media masters but share the same 36-bit DART, media/snoop class, and sleep
  gating; audio MCA/PDM DMA masters are SIO/AOP (not independent ports).
  `dart-*` registers translate addresses only: S5L8960X DART is 4 KiB, 36-bit
  output, 4 streams with per-stream enable only; `bypass-address` (`+0x2c`)
  adds an upper address byte for untranslated streams, it does not alter the
  physical requester. No non-A7IOP block exposes a requester-ID/SID field.

## Contradictions and open uncertainty

- Prior swarm-2 text described the NVMe/PCIe inbound window as DRAM-only.
  That is **not a D101 hardware property** in the evidence: `nvme-mmu0` TCBs
  hold raw 32-bit PFNs (`page_to_phys` in the Linux port) and SART has
  AP-writable `VA_BASE/VA_END/PA_BASE` registers. Hardware enforcement of a
  DRAM-only range is unmeasured **[U]**.
- Prior wording that the DART error reflector is a fixed fault-record write is
  unsupported by the A10 driver; it is described as the target of redirected
  faulting transactions. Whether hardware could ever expose a distinct
  reflector requester is unknown, but no evidence supports one.
- `dapf`/SID/VMID authority is not present in D101 ADT/A10 DART code, and the
  measured Fender/SmartIO/AP failures do not prove every untested non-A7IOP
  port behaves identically. They do prove that reads/admission alone are not a
  redirect.
- I did not re-open lane 01 AMCC policy semantics or lane 02 A7IOP
  permissions; Candidate 1 depends on those lanes' findings.

## Result for orchestrator

No non-A7IOP requester has demonstrated authority or a complete warm-entry
chain. The only new mechanism worth a bounded look is Candidate 1: ANS/NVMe
NVMMU FlatDMA raw-PFN TCB can write arbitrary 4 KiB physical pages through the
APCIE port; its decisive unknown is AMCC admission of that port, and a single
harmless protected-padding write tests it. ISP/AVE/VXD/display/USB/AES are
grounded negatives for a complete chain; do not open general requester flights
for them.
