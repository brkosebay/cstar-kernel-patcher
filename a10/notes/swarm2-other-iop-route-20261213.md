# Swarm 2 lane — other coprocessor / requester routes vs SmartIO (A10/T8010, 18A8395)

Date: 2026-12-13. Research only: no device access, no source or ledger edits, no
flight. Target: iPhone9,3 / D101AP / T8010 / iOS 14.1 18A8395
(kernelcache `597E91FD-B237-853B-BAE5-E2E6DEBD2289`,
`build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`).

Inputs read first: `AGENTS.md`, `docs/kpp/A10-WARM-JUMP-LEDGER.md` (state at
2026-12-13, including the swarm block), `docs/kpp/research/lane6-fabric-l2-requester-20261213.md`,
`docs/kpp/research/lane7-historical-a10-primitives-20261213.md`,
`docs/kpp/experiments/a10-isp-foreign-requester-20261210.md`,
`docs/kpp/experiments/a10-gfx-foreign-requester-20261210.md`,
`docs/kpp/experiments/a10-ktrr-locked-20261126.md`,
`docs/kpp/experiments/a10-el1-editr-rop-20261212.md`,
`docs/kpp/experiments/a10-debug-inbound-20261127.md`.
Local evidence: the T8010 Linux drivers and DTs in
`build/orchard-pr2/cs/touchid-iossafe/`, the D101 ADT
`build/adt-dl-t8010/d101.json`, the checked-in firmware under
`build/iphone7-logs/fw-d101/lib/firmware/apple/`, and shared Ghidra `:8784`
(exact 18A8395 kernelcache) and `:8795` (T8010 SmartIO firmware).

Evidence tags: **[M]** device measurement already in the ledger; **[B]** read in
a binary (exact kernelcache, checked-in firmware, or the checked-in
driver that is a direct port of the exact kext); **[D]** device tree / ADT;
**[S]** offline source or proof in this workspace; **[I]** inference,
explicitly not measured; **[U]** live gate not yet measured.

## 0. Verdict

**No other coprocessor or requester is stronger or earlier than SmartIO on the
axis that matters: a 4-byte Device PIO from a port that is live during the CPU0
hold. This lane found no new route that outranks the existing SmartIO
discriminator, and no new route that can produce the pre-KTRR CPU0 redirect on
its own (confidence ~85%).**

Three facts decide it:

1. **The A10 A7IOP family has exactly five members: AOP, PMP, SEP, SIO and
   GFX** [D]. AOP/PMP are measured-closed; SEP is out of scope; GFX/Fender is
   measured-closed (AMCC for locked DRAM, L2 map for the CPU0 debug page). SIO
   is the only remaining A7IOP, and it is always-on [D]. Every other candidate
   in this lane (ISP, AVE, VXD,
   AES, display, ANS/NVMe, audio) is a media or peripheral master, not an
   A7IOP, and does not share the AOP/PMP/SIO port class.
2. **The requester's identity is not the warm-jump bottleneck.** The pre-KTRR
   window has no writable control pointer: the reset vector locks KTRR at
   `+0x468` before it reads the per-CPU continuation; the only pre-lock memory
   inputs are a writable `__DATA` `cbz` flag (spin or continue, never steer)
   and the read-only `_rorgn_begin/end` cells [B]. The reset-vector page is
   inside AMCC [M]. IORVBAR is already locked before the AP can sample it
   (`0x033e8001`) [M]. EDITR accepts the PMP/AOP write and still sets
   `EDSCR.ERR` (`0x03053d13 -> 0x03053d53`); the core, not the port, refuses
   the instruction [M]. A new port can at best reproduce the PMP/AOP result.
3. **The only new masters that can issue the right transaction (a 4-byte
   Device PIO) are the ISP and AVE, and both are DART-bound media ports that
   are powered off in sleep.** They are expected to hit the same L2
   master-port gate that rejected Fender's corrected 4-byte Device write
   [M][I]. The other candidates are the wrong size (AES, VXD), read-only
   (display), DRAM-only (ANS/NVMe), or not independent masters (audio, which
   is SmartIO or AOP).

The recommendation is therefore: **keep the ledger's SmartIO flight as the
single requester flight; do not open a second requester front for the warm
jump.** If the orchestrator wants one cheap distinct discriminator anyway, the
ISP 4-byte Device write to the AOP wrapper identity (or CPU0 IORVBAR) is the
cheapest, with a materially lower probability than SmartIO. VXD, display,
ANS/NVMe and audio should not be flown.

The split is explicit: the ISP is the only non-A7IOP master that is *stronger*
in transaction capability (a real 4-byte Device PIO, with a normal-iOS MMIO
precedent), but it is not *earlier* — it is off during the hold. The AES may be
*earlier* (no power gate, programmable from CPU1), but it is not *stronger* —
its smallest transfer is a 16-byte block, which is the L2 `bad size` class.
No candidate is both, and none changes §1.1–1.4.

## 1. What a requester must actually beat

These are the exact, already-measured constraints. A candidate that does not
change one of them cannot change the outcome.

### 1.1 The pre-lock window is 26 instructions and has no control pointer

From lane 7 [B], the exact 18A8395 reset vector is at
`LowResetVectorBase` VA `0xfffffff007138000` (file offset `0x134000`); reset
entry is `+0x400`, and the KTRR lock is:

```text
+0x45c  msr  s3_4_c15_c2_3, x17   ; KTRR_LOWER_EL1
+0x460  msr  s3_4_c15_c2_4, x19   ; KTRR_UPPER_EL1
+0x464  mov  x17, #1
+0x468  msr  s3_4_c15_c2_2, x17   ; KTRR_LOCK_EL1  <-- window ends
```

The only pre-lock memory inputs are:

- a writable `__DATA` word at `0xfffffff0077d0000 + 0xe98`, read by a `cbz`
  that either spins or continues;
- `_rorgn_begin` / `_rorgn_end` at `0xfffffff0070e3000 + 0xb20/0xb28`, in
  `__DATA_CONST`, read-only and AMCC-protected.

The per-CPU continuation is read **after** the lock (at `+0x4b0`), and the
vector validates it to one of two protected handlers. A requester that writes
the `__DATA` flag can only choose "hang" or "continue"; a requester that writes
the reset-vector page hits AMCC; a requester that writes `_rorgn_*` cannot.

### 1.2 IORVBAR is locked before the earliest AP-observable window

The PMP retained controller at P0 read CPU0 IORVBAR as `0x033e8001`
(lock bit 1, `timing=already-locked`) [M]. The live event-7 inventory parsed
643 commands and found no AMCC-destination write [M]; the AOP entry/return
callback always read a locked vector (`0x03640001`) [M]; the post-sleep AMCC
lock read `0x1 -> 0x1` [M]. There is no measured pre-lock IORVBAR write
window for any requester.

### 1.3 EDITR refuses the instruction after admission; the port is not the blocker

The PMP/AOP-originated EDITR write was admitted by the fabric and set
`EDSCR.ERR` (`0x03053d13 -> 0x03053d53`); the A10 exposes no separate
system-memory DLR, so halt/restart alone can only resume at the stopped PC
[M]. Fender's corrected 4-byte Device write reached the L2 and was rejected
before EDITR (`addr=0x202210084`, `cmd=0x8`, `INF=0x4903`,
`addr map hole/size mis-match`, requester field `snoop`) [M]. The two cases
prove the separation:

| Case | Fabric | Core | Result |
|---|---|---|---|
| PMP/AOP 4-byte Device write to EDITR | admitted (no L2 record) | `EDSCR.ERR` | no instruction |
| Fender 4-byte Device write to EDITR | rejected at L2 (reason 0) | never reached | no instruction |
| Fender 16-byte cached write to EDITR | rejected at L2 (reason 2, bad size) | never reached | no instruction |

A new port can only move a transaction from the second row to the first. It
cannot move the first row to "instruction executed."

### 1.4 AMCC rejects locked-range writes by address, not by master

Mode 54 changed only the Fender leaf PA to a locked-range word and got
`AMCC Error!`, with `MCCAFERRLOG[0]=0x04a14100` matching the target PA
`0x804a14100` [M]. The AMCC handler has no requester field and no per-master
policy; the range registers are read-only after iBoot [B]. A new master with a
locked-range destination is rejected the same way.

### 1.5 Consequence

A requester is useful only if it can do one of:

- write a **pre-lock control input** — none exists (1.1);
- write **IORVBAR before it locks** — no measured window (1.2);
- inject an **EDITR instruction** — the core refuses after admission (1.3);
- write the **AMCC/KTRR range** — address-rejected (1.4).

None of the candidates in this lane changes (1.1)–(1.4). That is why the lane
returns a negative even though several candidates can reach interesting MMIO.

## 2. The A7IOP family is the real dividing line

The D101 ADT lists exactly five `iop` roles [D]:

| Role | Node | Compatible | Base (D101) | PMGR retention | Status |
|---|---|---|---:|---|---|
| AOP | `arm-io/aop` | `iop,t8010` | `0x210800000` | always-on | measured-closed |
| PMP | `arm-io/pmp` | `iop-pmp,s8000` | `0x20e300000` | retained | measured-closed |
| SEP | `arm-io/sep` | `iop,t8010` | `0x20da00000` | always-on | out of scope |
| SIO | `arm-io/sio` | `iop,t8010` | `0x20ae00000` | `ps_sio` always-on [D] | **only open A7IOP** |
| GFX | `arm-io/gfx-kf` | `iop-gfx,t8010` | `0x201d20000` | not always-on | measured-closed |

The SIO is an A7IOP core with its own firmware (`t8010-smartio.bin`), its own
mailbox/nub (`iop-nub,sio`) and the same `iop-version = 1` as the AOP/PMP. It
is the DMA master for the always-on peripherals and audio (see §4.8). Its
`ps_sio` power state is `apple,always-on; /* Core device */` [D].

The GFX is also an A7IOP, but its port was rejected. That is important: being
an A7IOP is necessary, not sufficient. The SIO's case rests on its **role and
power domain**, not on the `iop` compatible alone: SIO is the only A7IOP whose
PMGR state is both always-on and not already measured-closed. That is the
hypothesis the existing SmartIO flight tests.

The non-A7IOP candidates do not share that port class:

- ISP: a private ARM64 CPU behind `dart-isp`;
- AVE: a private ARM32 CPU behind `dart-ave`;
- VXD: an Imagination META core with its own GART, no DART;
- AES: a crypto DMA engine, not a CPU;
- display: a scanout engine behind `dart-disp0`;
- ANS/NVMe: a PCIe endpoint behind the NVMe MMU/SART and `dart-apcie0`;
- audio MCA/PDM: peripherals whose DMA master is the SIO;
- scaler/MSR: a media engine behind `dart-scaler`.

## 3. Candidate matrix

All addresses are the D101 ADT values, with the parent `arm-io` base applied
(`+0x2_00000000` where the ADT stores a 32-bit offset). "4B PIO" means the
master can issue the 4-byte Device access class that the L2 PIO aperture
already accepted from the PMP.

| Block | Base (D101) | CPU / firmware | FW from AP DRAM | Translation / max PA | Transaction class | Sleep | Port class | Timing vs CPU0 hold | Verdict |
|---|---|---|---:|---|---|---|---|---|---|
| SIO (SmartIO) | `0x20ae00000` | A7IOP, own FW | yes | own LPAE, 36-bit+ | 4B/8B/16B, Device modes 0–5 | always-on | A7IOP/core | can act during hold | **only open A7IOP** |
| ISP | `0x205b00000` | ARM64, own FW | yes | `dart-isp`, 36-bit, 4 KiB, 4 streams | 4B/8B/16B, Device possible | off (`isp_sys`) | media/snoop | needs AP power-on; not retained | second flight only |
| AVE | `0x207d00000` | ARM32, own FW | yes | `dart-ave`, 36-bit, 4 KiB | 4B/8B/16B, Device possible | off (`venc_sys`) | media/snoop | needs AP power-on; not retained | not recommended |
| VXD | `0x208100000` | META, own FW | yes (raw) | own GART, 40-bit, 4 KiB | 16B+ Normal writes [I] | off (`vdec0`) | media/snoop | needs AP power-on; not retained | do not fly |
| AES | `0x20a108000` | crypto DMA | no FW | none, 40-bit DMA | 16B DMA writes | no power gate | crypto/secure [I] | can act during hold [I] | wrong size |
| Display | `0x206200000` | scanout engine | no FW | `dart-disp0`, 36-bit | 16B+ reads | always-on | display | can act | read-only |
| ANS/NVMe | `0x601004000` | NVMe controller | no | NVMMU/SART, 32-bit IOVA | 4B/8B/16B, DRAM-only | shutdown | PCIe | after wake | do not fly |
| Audio MCA/PDM | `0x20a0a0000` | peripheral | no | SIO channels | SIO's | gated | SIO client | same as SIO | no distinct master |
| Scaler/MSR | `0x207900000` | media engine | no FW | `dart-scaler`, 36-bit | 16B+ Normal | off (`msr`) | media/snoop | after wake | do not fly |

## 4. Candidate detail

### 4.1 SIO / SmartIO (baseline, not re-proposed)

The exact D101 `sio` node is `iop,t8010 iop,s8000`, role `SIO`,
`reg = 0x20ae00000 + 0x10000`, PMGR state `ps_sio` `apple,always-on` [D].
The checked-in firmware is
`build/iphone7-logs/fw-d101/lib/firmware/apple/t8010-smartio.bin`,
SHA-256 `408adbb05e75469cbd9c4d94624fd116ae58be5f87cf40b5e495242a83140bcb`
[S]. The Ghidra `:8795` decompile confirms the lane-4 mapper:

```c
/* FUN_00001744: build 8-byte L2/L3 entries at 0xd000 / 0xe000
 * (lane 4 cites the same code as FUN_00001738/FUN_000018a6; the shared
 * project's current function boundaries are 0x1744/0x1688) */
uVar5 = param_3 >> 0xc | param_4 << 0x14;   /* low page | high page << 20 */
...
*puVar8     = uVar6 & 0x68d | uVar5 << 0xc;
puVar8[1]   = uVar3 | uVar5 >> 0x14;
```

`param_5` selects the descriptor mode: cases 0–5 produce `0x603`, `0x68b`,
`0x60b`, `0x68f`, `0x60f`, `0x607`, i.e. the mapper can emit Device and
cacheable attributes, not just Normal memory [B]. The lane-4 setup opcode 3
passes the 32-bit page number as `low = data << 12`, `high = data >> 20`; the
result covers PAs above 4 GiB, including `0x2_0205_0000` and `0x2_1080_0008`
[S]. The setup caller is `FUN_00001688`, which passes `param_4/param_5` and
the mode `param_6` into the mapper [B].

This is the only candidate that is an A7IOP, always-on, DART-less, and able to
issue a 4-byte Device transaction. The ledger's exact next work item 6 is the
correct next flight: map the AOP wrapper page through the existing opcode-3
path, issue one firmware read of `0x210800008`, expect `0x10e00000`, and return
the value through ordinary shared DRAM. No write and no CPU-private target
until that read passes. This lane does not re-propose it; it confirms it is the
only one left.

### 4.2 ISP

Exact D101 nodes [D]:

- `isp@205b00000`: reg `0x205b00000/0x140000`, `iommu-parent = dart-isp`,
  4 streams, 12 PMGR gates (`isp_sys`, sensor, rsts, vis, be, pearl, dprx);
- `dart-isp@205b28000`: `dart,t8010 dart,s5l8960x`, reg
  `0x205b28000/0x4000` and `0x205b2c000/0x4000`, 4 KiB pages, 36-bit PA,
  4 streams; both DART and ISP_SYS go off in sleep.

The Linux `t8010_isp.c` describes the A10 ISP as an ARM64 CPU that boots
Apple's firmware from DRAM through an eight-scratch-register handshake and
rings, with a 256 MB DART window and the firmware at its base [S]. The existing
proof package (`a10-isp-foreign-requester-20261210.md`) already established:

- the old T8010 DART is 36-bit, 4 KiB, 4 streams; a writable leaf is `PA | 3`,
  a read-only leaf `PA | 0x83`;
- `AppleH9CamIn` already maps the PMGR page `0x20e084000/0x4000` through the
  ISP DART, and the AOP motion path maps a dynamically supplied AOP interrupt
  page through the same mapper — normal iOS routes ISP transactions to SoC
  MMIO [B];
- the ISP, DART and SMMU lose power in sleep, so the ISP cannot be the
  post-sleep controller [B].

The ISP can issue a 4-byte Device store if the payload's stage-1 page
tables mark the target as Device-nGnRE; the DART then translates the IPA to a
36-bit PA. That is the right transaction class. The open question is the **port**:
the ISP is a media master, not an A7IOP, and the L2 PIO aperture is gated by
master port [M]. The expected result is the same `addr map hole/size
mis-match` that Fender's 4-byte Device write received, not admission. The
existing proof package's stage 2/3 ladder is already the cheapest test; a
4-byte write payload is a small delta to it. This is the cheapest distinct
alternative worth listing, and it is **not earlier** than SmartIO: the ISP is
off during the CPU0 hold.

### 4.3 AVE

Exact D101 nodes [D]:

- `ave@207d00000`: the ADT lists four windows, `0x207d00000/0x300000`,
  `0x207c80000/0x80000`, `0x207cc0000/0x1000`, and PMGR
  `0x20e088000/0x4000`; `iommu-parent = dart-ave`; 7 PMGR gates under
  `venc_sys`;
- `dart-ave@207c30000`: `dart,t8010 dart,s5l8960x`, 4 KiB, 36-bit, 4 streams;
  `venc_sys` is under `media`, not always-on.

The Linux `ave_hw.c` confirms the firmware is an ARM32 CPU booted from a DMA
window, and that the driver maps the PMGR page `0x20e088000/0x4000` through
`dart-ave` with `dma_map_resource()` and passes the resulting IOVA to the
firmware (`put_unaligned_le32(lower_32_bits(hw->pmgr_iova), cmd + 0x1c)`)
[S]. That is the same normal-iOS MMIO precedent as the ISP, but the AVE is
less mature, ARM32, and off in sleep. Its port is a media port. A 4-byte Device
write is possible; the probability of admission is lower than the ISP's. The
D101 firmware bundle does not contain `ave-t8010.bin`, so this lane did not
inspect the exact AVE firmware bytes; that is a gap, not a result.

### 4.4 VXD

Exact D101 nodes [D]:

- `vxd@208100000`: reg `0x208100000/0x30000` and `0x208130000/0x1000`,
  `vxd,t8010 vxd,s5l8920x`, `vxd-version = 10`, no `iommu-parent`;
- `ps_vdec0` is under `ps_media`, not always-on.

The Linux `apple-vxd-gart.c` is a direct port of the exact AppleD5500 kext
[S]:

- 1024-entry directory, one entry per 4 MiB of 32-bit device VA;
- 1024-entry page tables, 4 KiB pages;
- PTE `((PA >> 8) & 0xfffffff0) | 1`, i.e. a **40-bit** physical address;
- directory programmed through `MTX_MMU_DIR_ADR` (offset `0x1020`) as
  `PA >> 8`;
- `vxd-deva.bin` (97,944 bytes, SHA-256
  `bf5167652e81540471aaca141943fd33d71c3990c137f145471305f5f5ade83b`) is a raw
  META image loaded by the AP into a DMA buffer; the MTX boots from it with no
  signature check in the driver path [B][S].

The VXD is therefore a strong **ordinary-DRAM** writer: a decoded picture can
be pointed at a GART-mapped PA, and the GART is AP-programmed. But the GART
PTE has no memory-type/AttrIdx field, and the driver's only PTE bits are the
PA and `valid`; the core's AXI attributes are fixed, and the pixel path is a
Normal-memory write (16 bytes or larger) [I]. A Normal 16-byte write to the CPU0
debug page is exactly the class the L2 rejected as `bad size` (Fender
AttrIdx2 record F) [M]. A firmware patch cannot add a Device attribute because
the attribute is not in the GART. The VXD is not a 4-byte Device-PIO master and
cannot reach EDITR/IORVBAR as a PIO. It is also off in sleep. Do not fly it for
this purpose.

### 4.5 AES

Exact D101 node [D]:

- `aes@20a108000`: reg `0x20a108000/0x4000` and `0x2102d0000/0x4000`,
  `aes,s8000`, `aes-version = 2`, one IRQ, **no `iommu-parent`**, only clock
  gate `AES0-CLK` (PMGR index 89), no power-gate; PMGR `aes-domain-hack = 1`.

The exact 18A8395 kernelcache contains `AppleS8000AESAccelerator` and the
`IOAESAccelerator` command path [B]. `performAESQuantum` obtains source and
destination physical segments and `_configureAES` writes a 4-word command to
the AES FIFO. The DMA descriptor at `FUN_fffffff006871b50` is:

```text
word0 = 0x50000000 | (flags) | length[23:0]
word1 = dest[39:32] | (src[39:32] << 16)
word2 = src[31:0]
word3 = dest[31:0]
```

(`0x50000000` opcode; the flags are the two low bits of the operation index,
passed as `param_2`/`param_3`; the FIFO is at the mapped base `+0x100` or
`+0x200`, selected by the driver's secure-mode flag at object `+0x120`.) This
is a genuine **40-bit source and destination DMA**, not a DART translation, and
it is programmed by a simple 32-bit command FIFO. The engine is a crypto block,
not an A7IOP; the AP-side FIFO is the non-secure one, and the secure FIFO is
the FDR/SEP path [I].

The weakness is the transfer size. AES operates on 16-byte blocks and the
driver's smallest test length is 16 bytes. A 16-byte write to the CPU0 debug
page is the `bad size` class (reason 2), independent of the master, unless the
AES port is a special DMA port with a wider aperture. A 16-byte write to a
read-only CPU-private register (e.g. CPU0 IORVBAR) is a safe discriminator: if
the port is blocked, the L2 logs the address; if it is admitted, the locked
register ignores it. But even admission would not give a 4-byte EDITR write.
The AES is also not an A7IOP and its port class is unproven. It is a low-value
optional discriminator, not a route.

### 4.6 Display

Exact D101 nodes [D]:

- `disp0@206200000`: reg `0x206200000/0x9000` plus eight more windows
  (`0x20620c000`, `0x206400000`, `0x206430000`, `0x206470000`,
  `0x2064b0000`, `0x2064f0000`, `0x206530000`, `0x2067c0000`);
  `iommu-parent = dart-disp0`; `ps_disp0_fe` and `ps_disp0_be` are
  `apple,always-on` and `apple,manual-pm` [D];
- `dart-disp0@206304000`: `dart,t8010`, reg `0x206304000` and `0x206300000`,
  `bypass-address = 0x80000000800`,
  `error-reflector = 0x20fffc000`, `fetch-config = 0x000e0303`,
  `diag-config = 0x00000100`.

The Linux `adbe_drv.c` confirms the display pipe's plane base is a scanout
**read** address; with the DART in bypass the base is the low 32 bits of the
bus address, and with translation the DART maps the scanout. There is one
XRGB8888 primary plane and an overlay; there is no writeback path [S]. The
display can read an arbitrary 36-bit PA through the DART (a read oracle), but
it cannot write one. The DART error reflector is a fixed-address write of a
fault record; it is not a controllable data write and it is at
`0x20fffc000`, outside the CPU-private aperture. The display is always-on but
read-only. It is not a candidate.

### 4.7 ANS / NVMe

Exact D101 nodes [D]:

- `apcie@610000000`: `apcie,t8010`, `#ports = 4`; the `ranges` maps a
  1 GiB PCIe window at CPU `0x7_c0000000`; the `iommu-map` routes SID `0x100`
  (the NVMe) through `pcie0_dart0`;
- `nvme-mmu0@601004000`: `nvme-mmu,t8010 nvme-mmu,s8000`,
  `virtual-base = 0x40000000`, `sart-virtual-base = 0xbc000000`,
  `sart-region = 0`, `sgl-entries = 256`, `tags = 64`; the PCIe DART
  `dart-apcie0` is at `0x601008000`;
- the `bus@20c000000` `dma-ranges` is
  `<0x0 0x00000000 0x8 0x00000000 0x1 0x00000000>`: PCIe DMA is confined to
  the 4 GiB at `0x8_00000000` (DRAM) [D].

The NVMe controller's PRPs are 64-bit, but its IOVA is translated by the
NVMMU/SART into the PCIe DRAM window; there is no path to the CPU-private
`0x2_02xx_xxxx` aperture, and the NVMe is shut down for sleep [I]. The SART is a
32-bit filter, the NVMMU virtual base is 32-bit, and the PCIe inbound window is
DRAM-only. This is not a general MMIO requester. Do not fly it.

### 4.8 Audio IOPs

The D101 audio blocks are `mca0..mca4` and `pdm` [D]:

- `mca0@20a0a0000`, `mca1@20a0a4000`, `mca2@20a0a8000`, `mca4@20a0b0000`;
- `pdm@20a0b4000` (`reg` `0x20a0b4000/0x1000`, `0x20a120000/0x4000`,
  `0x20a124000/0x4000`);
- every one of them declares `dmas = <&sio ...>`; the DMA master is the SIO,
  not the MCA/PDM [D].

The AOP audio path (`aop-audio`, `aop-i2s-switch`) is part of the AOP, which is
measured-closed. So "audio IOP" is not a distinct requester: it is either the
SIO (the candidate already under test) or the AOP (closed). It adds no new
port. The MCA/PDM blocks are clock/power-gated peripherals.

### 4.9 Scaler / MSR (not in the requested list, but the last media master)

`scaler0@207900000` (`reg` `0x207900000/0x4000`, `0x20790a000/0x200`,
`iommu-parent = dart-scaler`, `hardware-version = 6`) and
`dart-scaler@207908000` (`reg` `0x207908000/0x2000`, `0x207904000/0x4000`)
are a media scaler/rotator behind a 36-bit DART [D]. `ps_msr` is under
`ps_media`, not always-on. It is a Normal-memory writeback engine [I], not a
4-byte Device PIO master, and it is off in sleep. Same verdict as VXD: do not
fly.

### 4.10 What is not a requester

- The AES second window `0x2102d0000` is a key/secure window; it is not a
  second DMA master.
- `dwi@20e200000` is a display/backlight interface, not a DMA master.
- `mcc`, `amcc`, `aic`, `sbr`, `dcs*` are fabric/memory/interrupt blocks with
  no general programmable requester.
- The PCIe root complex can issue config transactions, not arbitrary memory
  writes; the inbound window is DRAM-only.

## 5. Ranking, probability and minimum flight

Probabilities are engineering priors before the first live discriminator, not
measured success rates and not independent. "P(port)" is the chance that the
L2 PIO aperture admits a CPU-private transaction from this master; "P(end)"
is the chance that the route contributes to the pre-KTRR CPU0 redirect, which
is much lower because of §1.

| Rank | Route | P(port) | P(end) | Minimum flight | Recommendation |
|---:|---|---:|---:|---|---|
| 1 | **SIO / SmartIO** | 25–40% | 3–8% | Ledger item 6: map `0x210800008` through opcode 3, one firmware read, expect `0x10e00000`, return via shared DRAM | **fly; only open A7IOP** |
| 2 | ISP 4-byte Device write | 10–20% | 2–5% | Existing ISP package + `str w` payload to `0x210800008` or `0x202050000`; writable Device leaf; watch L2 record | second flight only |
| 3 | AVE 4-byte Device write | 8–15% | 1–4% | AVE firmware store to the same targets; PMGR-page mapping is the precedent | not recommended |
| 4 | AES 16-byte DMA | 3–8% | <2% | `0x50000000` descriptor, source DRAM, dest CPU0 IORVBAR; watch for `bad size` | optional discriminator only |
| 5 | VXD 40-bit GART | 2–5% | <1% | decode a 1×1 picture to a GART-mapped CPU-private page | do not fly |
| 6 | Display DART | <2% | <1% | scanout read of a CPU-private page (read-only) | do not fly |
| 7 | ANS/NVMe | <1% | <1% | PRP to a CPU-private address | do not fly |
| 8 | Audio MCA/PDM | 0% distinct | 0% | none; it is SIO or AOP | do not fly |
| 9 | Scaler/MSR | 2–5% | <1% | DART-mapped writeback to a CPU-private page | do not fly |

Why the P(end) column is low even for rank 1: a passing port test only moves a
transaction into the same class as the PMP/AOP, and §1.2–1.4 already show that
class cannot redirect CPU0. The SmartIO flight is worth doing to close the last
requester-path unknown, not because it is expected to produce the warm jump.

### 5.1 The SmartIO minimum flight (unchanged, for reference)

The exact minimum is the ledger's item 6. The firmware's existing opcode-3
mapper is used to map the AOP wrapper page at `0x210800008`; the payload issues
one firmware-originated read and writes the result to ordinary shared DRAM.
Expected value `0x10e00000`; a mismatch or an abort is a clean negative. No
write and no CPU-private target until this read passes; only then a CPU-private
read or same-value write test. The existing `a10-pmp-postwake-mmio-20261210.md`
and the lane-4 summary are the design basis.

### 5.2 The ISP minimum flight (the only distinct alternative)

This is a small delta to the existing `scripts/kpp/a10-isp-*` package:

1. Keep the existing ISP heartbeat and AOP identity **read** stages as gates.
2. Add a 4-byte `str w` payload; map the target page as a writable Device leaf
   (`PA | 3` in the DART) and set the ISP firmware's stage-1 page to
   Device-nGnRE.
3. First target `0x210800008` (AOP wrapper identity, read-only). Read it back
   from the AP; it must remain `0x10e00000`.
4. If the L2 logs a PIO record with `addr=0x210800008`, `cmd=0x8`, reason 0,
   the port is blocked; stop. If no record, the write was admitted (or the
   read-only target ignored it); then repeat once at `0x202050000` (CPU0
   IORVBAR, locked) and watch for the same record.
5. Do not target EDITR on this flight. Even admission is expected to produce
   `EDSCR.ERR`, and the point is the port, not the instruction.

The risk is low because both targets are read-only/locked. The cost is the
AppleH9CamIn power/quiescence lease already identified in the ISP proof
package. The probability is lower than SmartIO because the ISP is a media port
and is off during the CPU0 hold.

### 5.3 The AES minimum flight (optional, low value)

Program the AP-side AES FIFO with a raw AES-128 key and a 16-byte ECB
descriptor:

```text
word0 = 0x50000000 | 0x10          ; 16-byte transfer
word1 = dest[39:32] | (src[39:32] << 16)
word2 = src[31:0]
word3 = dest[31:0]
```

source = a DRAM page with the plaintext chosen to produce a known ciphertext;
dest = a DRAM page first (prove the engine), then `0x202050000` (CPU0 IORVBAR,
locked) or `0x210800000` (AOP wrapper). The 16-byte write is expected to be
rejected as `bad size` (reason 2) before the port check, exactly like the
Fender AttrIdx2 record. A clean negative closes the AES route. Do not use the
secure FIFO; it is the FDR/SEP path, not AP-reachable.

## 6. What would change the verdict

The negative is strong but not metaphysical. It changes only with new
hardware evidence:

- a per-port L2 PIO aperture-map register, or a `dapf`/firewall property on
  D101 that admits a media port (the current D101 ADT has no `dapf` node [D]);
- a 4-byte (not 16-byte) DMA mode in the AES engine;
- a memory-type/AttrIdx field in the VXD GART PTE (the current format has
  none);
- a display writeback/DPB path (the current pipe is scanout-read only);
- an NVMe/NVMMU or PCIe inbound bypass to MMIO (the current window is DRAM
  only);
- a new always-on A7IOP, or a new pre-lock data input in the reset vector that
  lane 7/8 did not see.

Absent one of those, another requester flight cannot produce the warm jump,
and the orchestrator should spend the next device cycle on the SmartIO
discriminator or on lane 7's demoted-boot route, not on a second requester
front.

## 7. Artifacts consulted

- `docs/kpp/A10-WARM-JUMP-LEDGER.md` (status, measured PMP/AOP, exact next
  work, flight log)
- `docs/kpp/research/lane6-fabric-l2-requester-20261213.md` (L2 record
  decoder, descriptor-identical differential, master-port gate)
- `docs/kpp/research/lane7-historical-a10-primitives-20261213.md` (exact
  reset vector, KTRR lock, pre-lock inputs)
- `docs/kpp/experiments/a10-isp-foreign-requester-20261210.md`,
  `a10-gfx-foreign-requester-20261210.md`,
  `a10-ktrr-locked-20261126.md`, `a10-el1-editr-rop-20261212.md`,
  `a10-debug-inbound-20261127.md`, `a10-pmp-postwake-mmio-20261210.md`
- D101 ADT: `build/adt-dl-t8010/d101.json` (also
  `build/kc/iphone7/dt/d101.json`)
- Linux T8010 tree: `build/orchard-pr2/cs/touchid-iossafe/`
  - `arch/arm64/boot/dts/apple/t8010.dtsi`, `t8010-pmgr.dtsi`,
    `t8010-7.dtsi`
  - `drivers/media/platform/apple/isp/t8010_isp.c`
  - `drivers/media/platform/apple/ave/{ave_hw.c,ave_drv.c}`
  - `drivers/media/platform/apple/vxd/{apple-vxd-gart.c,apple-vxd-fw.c,apple-vxd-core.c}`
  - `drivers/gpu/drm/adbe/adbe_drv.c`
  - `drivers/iommu/apple-dart.c`
  - `sound/soc/apple/mca.c`
- Firmware: `build/iphone7-logs/fw-d101/lib/firmware/apple/`
  (`t8010-smartio.bin` SHA-256 `408adbb0…`, `vxd-deva.bin` SHA-256
  `bf516765…`, `gfx-t8010.bin`, `aop-t8010.bin`). The D101 bundle does not
  contain `isp-t8010.bin` or `ave-t8010.bin`; those were not inspected here.
- Shared Ghidra: `:8784` exact 18A8395 kernelcache (`AppleS8000AESAccelerator`,
  `IOAESAccelerator`, `performAESQuantum`/`_configureAES`, the AES DMA
  descriptor at `0xfffffff006871b50`); `:8795` T8010 SmartIO firmware
  (`FUN_00001744` mapper, `FUN_00001688` setup). The exact kernelcache's
  AppleD5500-code region was not fully defined in the shared project, so the
  VXD evidence is the checked-in Linux driver (a direct AppleD5500 port) and
  the checked-in firmware, not a fresh kernelcache decompile.
