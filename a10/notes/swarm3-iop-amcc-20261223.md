# Swarm 3 lane 02 — AOP / PMP / SmartIO authority over AMCC-protected DRAM (2026-12-23)

**Subsequent device result:** the orchestrator implemented C1 as mode 67 and
measured AOP-core rejection at AMCC on two boots, with exact fault-address
matches and an ordinary-DRAM positive control. See
[the mode-67 flight record](../experiments/a10-aop-amcc-write-20261223.md).
The report's AOP-unmeasured status and proposed test below are historical;
PMP/SmartIO remain unmeasured separately. No bypass was found.

Target: iPhone9,3 / D101AP / Apple T8010 (A10), iOS 14.1 build 18A8395.
Exact kernelcache: `build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`,
SHA-256 `ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419` (verified on
shared Ghidra `:8784`, image base `fffffff00564c000`). Also verified `:8777` iBoot
`cffb13287da7c89acfed841e0354176ddb7ef606a1aa555e3908840200f9f471`, exact AOP Ghidra `:8775`
`build/iphone7-aop/aop-t8010-d101-18A8395.elf` (`57daf4d249289e688a5d959e72e28c59bfd348ee701a738f0508c51f78d303a2`),
and sibling SmartIO Ghidra `:8795` (`408adbb0…`, **not** the exact 18A8395 image `12c9de73…`;
used only for decompiled mapper logic, with exact-image receipts below).

Evidence labels: **[M]** measured receipt, **[B]** exact binary/Ghidra or firmware hash,
**[S]** local driver source, **[D]** DTS/ADT, **[I]** inference, **[U]** unknown/unmeasured.
Scope owned here: requester authority and test semantics. Lane 01 owns AMCC controller
registers; lane 07 owns MMU/KTRR translation semantics. No build, source edit, device action,
or probability estimate is in this report.

## 0. Verdict — bounded negative, one unmeasured permission

**[M]/[B] No existing measurement shows an AOP-, PMP-, or SmartIO-originated write can
change AMCC-protected DRAM.** Fender/GFX mode 54 rejected one protected-range store from the
GFX external port; it did not test the AOP, PMP, or SmartIO port. Every measured IOP failure since then is a
different protection:

- PMP mode 45 wrote a different value to locked AOP SRAM (AKF/lock rejection, status `0x13`),
  not DRAM;
- SmartIO event-7 / `LOCK_SET` / `LOCK_RANGE` stores were silently ignored (reconfiguration
  SRAM one-way lock), not DRAM;
- SmartIO CPU0 IORVBAR and CWRR-EDITR writes were rejected by the **L2C PIO aperture**
  (`addr map hole/size mis-match`), not AMCC;
- AOP/PMP/SmartIO reads of the AOP wrapper, CPU0 EDSCR, IORVBAR, and event-7 SRAM prove
  read admission only;
- AOP mode 41 and Fender mode 53 wrote **ordinary DRAM outside** the AMCC-protected range.

The remaining question is narrow and genuinely unmeasured: **can a proven IOP physical port
originate a different-value write to a known-zero inert word inside the live AMCC-protected
range, and have an independent AP view observe the changed value?** AOP is the smallest test
vehicle because its 36-bit LPAE Normal-memory different-value write to ordinary DRAM, cache
clean, AP/AOP readback, and exact restore are already measured (mode 41). SmartIO and PMP are
alternative ports for the same single permission hypothesis, not separate candidates.

**Bounded negative:** no complete route to m1n1/Linux follows from existing evidence. A
positive result from the discriminator below would only establish protected-DRAM write
authority; the required edge to m1n1/Linux is still a controlled KTRR-compatible execution
transition (Section 4.4). Zeroing the `ctrr_begin` bound cell hangs the reset vector; it does
not skip KTRR lock.

## 1. Requester topology: what is distinct from CPU stores

All addresses are live AP physical addresses; D101 `sio` (`0x20ae00000` a7iop + `0x20a000000`
shim), `aop` (`0x210800000` akf + `0x210e00000` sram), and PMP (`0x20e300000` AKF /
`0x20e500000` SRAM) are separate blocks in the stock DTS
(`build/orchard-pr2/cs/a10-pr/arch/arm64/boot/dts/apple/t8010.dtsi:599-613,1049-1056`;
D101 ADT facts in `docs/kpp/research/swarm2-other-iop-route-20261213.md:156-169`).

| Port / domain | Distinct from CPU complex? | Exact evidence | What remains unproved |
|---|---|---|---|
| CPU complex (AP EL2 absent, EL1) | reference port | CPU EL1 writes ordinary DRAM; KTRR/AMCC block private-DRAM post-lock fetch (`ESR 0x8600000f`). AMCC error handler is below. | CPU stores to protected DRAM are rejected by AMCC (not an allowlist test). |
| AOP A7IOP core | **yes** [M] | Own wrapper/SRAM; proven AOP reads of CPU0 EDSCR/IORVBAR and AOP wrapper; mode 41 AOP-shell store to ordinary DRAM at PA `0x87e068000`, AP+AOP observed and restored (`build/kpp/a10-aop-trigon/logs/179700463711936-dram-witness/Documents/a10-warm-lab-mode-41-179700463711936.log:2-38`). | AOP write to AMCC-protected DRAM never issued. |
| AOP EC0p / “AOP DMA” | **not shown to be a second master** [B]/[U] | `EC0p` is a bootarg carrying `ext_le = cpu_to_le64(aop->ext_dma)`, the coherent DRAM PA of the external firmware segment (`build/orchard-linux-sparse/drivers/soc/apple/aop.c:413-431`; orchestration comment `build/orchard-pr2/cs/a10-pr/drivers/soc/apple/aop.c:496-497,674`). AOP firmware maps and accesses AP DRAM through its own LPAE pages. Mode 41's store uses the AOP core load/store shell, not a separate DMA engine (`third_party/Trigon/Trigon/Exploit/aop.c:495-528`, `a10_aop_test.c:2417-2525`). | No local evidence of a distinct programmable AOP DMA requester/port; treat “AOP DMA” as the same AOP port until proven otherwise. |
| PMP A7IOP retained core | **yes** [M] | Own ARM32 core/SRAM/LPAE; mode 36/39/45 issued Device reads and a different-value write from retained PMP context (`build/kpp/a10-aop-trigon/logs/PMP-MMIO-IDENTITY-PROOF.txt`, `.../PMP-EDSCR-PROOF.txt`, `179709457575790-pmp-p0-iorvbar-check/...mode-39...log`, `179708608417495-pmp-locked-aop-check/...mode-45...log`). | Only Device MMIO/SRAM paths measured; no PMP ordinary-DRAM store or protected-DRAM write measured. |
| SmartIO A7IOP core | **yes** [M] | Exact 18A8395 firmware image (`12c9de73…`, page-truncated mapping `0x88000`) runs controlled endpoint-1 hook; reads AOP wrapper `0x10e00000`, CPU0 EDSCR `0x2013c02`, IORVBAR `0x3e80001`, event-7 SRAM `0x3708001` (`179717493319390-sio-identity/...`, `179717710221620-...`, `179717794158416-...`, `179718167560947-...`). Core stores to its own DRAM firmware buffer/receipt page with `DCCIMVAC` also work. | Writes to CPU-private PIO rejected at L2C; SRAM/recfg writes ignored; no AMCC-range target measured. |
| SmartIO shim (`0x20a000000`) | **identity unknown** [B]/[D]/[U] | Separate `shim` reg window (`t8010.dtsi:599-603`; sibling firmware shim error block at VA `0x0a000004…`, Ghidra `:8795` `FUN_0000220e`). Linux DMA driver submits op 5/6 firmware commands whose segment records are raw 64-bit physical addresses (`lower_32_bits(addr)`, `upper_32_bits(addr)`, 4 KiB split; `build/orchard-pr2/cs/a10-pr/drivers/dma/apple-sio-dma.c:11-20,145-158`), with 64-bit DMA mask (`:790`). Directions are only `DMA_MEM_TO_DEV` or `DMA_DEV_TO_MEM` (`:213-216,808`), i.e. peripheral-bound, not memory-to-memory. | Whether shim AXI transactions use the SIO core port or a separate physical port is not exposed in local DT/driver/FW; a chosen-data write into DRAM requires a controllable peripheral source and channel setup. It is not a proven distinct master or a smallest arbitrary-write path. |

### 1.1 AMCC error handler: what a panic does and does not prove

Exact 18A8395 kernelcache Ghidra `:8784`, `FUN_fffffff006d43830` (`0xfffffff006d43830`):

- reads `AMCC_IRERRDBG_INTSTS = +0x708`; handles ECC bits 21/22 separately;
- reads agent ID byte `[+0x728] & 0xff`; **only `0x88` (IODAP)** takes the print
  `AMCC Error from IODAP (ignored)` path and returns after clearing `INTSTS` — “ignored” is
  error-reporting policy, **not** write admission;
- for agent IDs `< 2` only, checks `[+0x724]` status fingerprint and whether fault address
  `[+0x720] & 0xfffffffff` lies in `[(+0x7e4)<<14 | 0x800000000,
  (+0x7e8)*0x4000+0x4000 | 0x800000000)`; if all match, increments
  `DAT_fffffff007a51968` and returns without panic;
- every other non-IODAP case calls the panic helper with `AMCC Error!` and prints
  `INTSTS`, `MCCTAGPARLOG`, `MCCDATERRLOG`, `MCCAFERRLOG[0..2]`, `RNKCFG` (strings at
  `0xfffffff005c8f904`, `0xfffffff005c8f9e1`).

Mode 54 panic ([M], `build/kpp/a10-aop-trigon/logs/179710774079614-gfx-amcc-cookie/crashreports/panic-full-2026-12-12-213604.000.ips`):
`AMCC_IRERRDBG_INTSTS=0x1800000`, `MCCAFERRLOG[0]=0x04a14100` matching target PA
`0x804a14100` (`panicString`, boot kernel slide `0x212a4000`; target was the verified `__LAST+0x100`
zero-padding word inside live `rorgn`). This proves **the controlled Fender transaction was
rejected by AMCC at that address**. It does **not** prove which check triggered the fatal path:
the panic record prints neither `+0x728` agent ID nor `+0x724`, and the handler has a
non-fatal `<2` + fingerprint + in-range branch. Whether Fender's agent ID is `>=2`, or its
fingerprint failed, is **[U]**. Do not assign Fender an agent ID from this panic.

Consequences for test semantics: a panic with matching `MCCAFERRLOG` proves an AMCC rejection
(the kernel's decision to panic is error policy, not the allowlist); **no panic does not prove
acceptance** (the write may be dropped before AMCC, may sit in a cache, may never have issued,
or may have taken the non-fatal counter path); **unchanged memory with no panic is not an AMCC
verdict by itself**.

### 1.2 Requester-ID evidence below AMCC does not transfer to AMCC

- PMP/AOP and AP/CPU1 were both admitted to CPU0 EDITR/EDSCR/IORVBAR reads; Fender was rejected
  at the L2C PIO map by master port (`docs/kpp/research/swarm2-master-firewall-audit-20261213.md:106-125`).
- SmartIO mode 66 L2C panic encodes the same address verdict but different requester/info fields
  from AP/CPU1 mode 65: SmartIO `L2C_ERR_STS/ADR/INF=0x10001ffc00000200/0x108810202210084/0x8903`
  (`179718959062496-cwrr-sio-editr/postcheck/panic-full-2026-12-13-202019.000.ips`);
  AP/CPU1 `…0x108800202210084/0x2103` (`179718785539128-cwrr-editr/crashreports/panic-full-2026-12-13-195122.000.ips`).
- This proves SmartIO is a distinct fabric ingress from AP/CPU1. It does **not** reveal any
  AMCC write allowlist bit; L2C PIO, AMCC/CTRR, and per-IOP SRAM/AKF are separate filters.

## 2. Exact mapping/cache receipts and ARM32 36-bit LPAE

A10 DRAM starts at `0x8_00000000`; PA bit 35 is set. ARMv7 LPAE page descriptors carry
`PA[31:12]` in the low word and `PA[39:32]` (for this 36-bit SoC, `PA[35:32]`) in the high
word low byte; attribute index selects MAIR0. All three IOPs can express this; none of the
existing receipts below is an AMCC-range write.

### 2.1 AOP (exact image and measured ordinary-DRAM write)

- Exact bundle `build/firmware/iphone7/aop-18A8395/t8010aop.bundle`
  SHA-256 `77dbb38a060949bd7745846143b733aafb455d6ca5a89b8075022d16c366fdcc`;
  extracted image SHA-256 `7c399b42e9c63e33f438c86d7feb17e6c500930343bff16b7daf036f642ced19`
  (pinned in `scripts/kpp/check-aop-table-geometry.py:30-37`); Ghidra `:8775` ELF SHA-256
  `57daf4d2…`.
- Ghidra `:8775` `FUN_01000060` sets `MAIR0=0x4ff404ff` (Attr0=0xff Normal WB,
  Attr1=0x04 Device), `TTBCR=0x80800307` (`EAE=1`, `EPD1=1`, `T0SZ=7`, 16-entry compact root,
  32 MiB VA); raw constants at VA `0x010003c8/0x010003cc` verified by read:
  `ff04f44f 07038080`. Reset mapping descriptors use low `0x403` and high `0x600000`.
  Mode 41 receipt confirms `root=0x1077f80`, `root[8]=0x60000000077403`, `TTBR1 disabled`
  (`179700463711936-dram-witness/...mode-41...log:3-5`).
- Mode 41 (**[M]**, exact log lines 30-38): AP installs the two free AOP leaves as
  `PA|0x403` (`NORMAL_PAGE_DESCRIPTOR=0x403`, `PTE_ADDRESS_MASK=0x000000fffffff000`,
  `a10_aop_test.c:72-74,1809-1819`), shell PTE maps the AP shared DRAM page, target PTE maps
  PA `0x87e068000` (high nibble 8) at AOP VA `0x010df000`; AOP executes from shared DRAM,
  writes marker `0x41a0f00d` over cookie `0xa10d0041` at offset `0x100`, AP and AOP both read
  back the marker, restore cookie, then restore exact zero baseline; result 0, no reboot.
- Cache contract: AOP base shell command 3 performs `DSB; DCCMVAC; DSB; ISB` after the store
  (`third_party/Trigon/Trigon/Exploit/aop.c:61-77` base shell command 3; documented in
  `docs/kpp/experiments/a10-cpu1-idle-debug-bridge-20261211.md:258-265`); AP uses `DMB SY;
  sys_dcache_flush; DMB SY` around handoff/read (`a10_aop_test.c:1082-1088`). Target
  `0x87e068000` lies in PurpleGfxMem/VRAM (`0x87d1d4000..0x87e0d4000`), outside XNU-managed
  DRAM and far above the measured AMCC/CTRR range (`[0x802dd4000,0x804f04000]` in mode 63,
  `docs/kpp/A10-WARM-JUMP-LEDGER.md:1319-1338`), so mode 41 is an ordinary-DRAM control only.
- Exact mode-41 artifact hash is not recorded in its plist/log (plist records build, boot ID,
  result 0); do not attribute a later app hash to it.

### 2.2 PMP (exact payload and Device/SRAM receipts; no DRAM store yet)

- Exact firmware `build/kpp/a10-pmp-retained/fw/apple/pmp-t8010.bin`, SHA-256
  `ea865a0500244b1ba5c3cde1dfc520cc1f494319e5b1a3e95aab37873341b68f`; source
  `scripts/kpp/a10-pmp-locked-aop-write.S`.
- Reset-built compact TTBR0 root live `0x011f8f80`, self-mapped L3 `0x01015000`, free PTE at
  `0x010150f0` for temp VA `0x0101e000` (`PMP_TEMP_VA`); mode 26 cache receipt:
  `root=0x11f8f80 root[8]=0x15403 child=0x1015000 spare-pte=0:0`
  (`179698710469841-pmp-cache-check/...mode-26...log`); mode 39 live `ttbcr=0x80800307`
  (`179709457575790-pmp-p0-iorvbar-check/...mode-39...log`). Ghidra-derived PMP MMU
  function addresses and live metadata are in
  `docs/kpp/experiments/a10-pmp-postwake-mmio-20261210.md:120-197`.
- Exact Device descriptor used for AOP wrapper and EDSCR/IORVBAR reads: low `0x10800447`,
  high `0x00600002` (AttrIdx1 = MAIR0 byte 0x04 Device-nGnRE, AF, XN/PXN; payload
  `PMP_AOP_DESC_LOW/HIGH` and `PMP-MMIO-IDENTITY-PROOF.txt` identity `0x10e00000`).
- Mode 45 (**[M]**, log `179708608417495-pmp-locked-aop-check/...mode-45...log`): PMP maps
  AOP SRAM PA `0x210ed8300` with Device descriptor (`0x10ed8447/0x00600002`), snapshots
  `original=0xb125e0a4`, writes different marker `0x102fbafe` (`original ^ 0xa10a5a5a`),
  reads back `original=0xb125e0a4` after store, unmaps/clears PTE, status `0x13`
  (`STATUS_MMIO_COMPLETE` = blocked path), original and zero PTE proved. This proves PMP can
  map an arbitrary 36-bit PA and retire a different-value Device store whose target ignores
  it; it does **not** test AMCC DRAM. `original` varies with boot/unused slot (mode 41 showed
  different bytes), so only per-test snapshot/restore is meaningful.
- PMP cache maintenance in the payload: `DCCMVAC` on state/context lines, `DSB`, PTE write
  readback and `TLBI` (`mcr p15,0,VA,c8,c6,1`), Device target store with `DSB`; no target
  Normal-WB line clean exists because no Normal DRAM target was mapped. A DRAM mapping would
  need Normal Attr0 descriptor low `(PA&~0xfff)|0x403`, high `0x00600008` (PA high nibble 8)
  and an explicit `DCCMVAC` of the target line before AP readback; untested.

### 2.3 SmartIO (exact firmware and read/write receipts)

- Exact D101 firmware extracted from the exact kernelcache: size `0x88060`, SHA-256
  `12c9de73040d8f39ecc0156361536b80f57595549cd9c6b5e70085b85a6d4fdb` (see
  `docs/kpp/research/swarm2-sio-payload-20261213.md:55-84`). `:8795` serves sibling
  `408adbb05e75469cbd9c4d94624fd116ae58be5f87cf40b5e495242a83140bcb`; its mapper is
  Ghidra `FUN_00001744` and wrapper `FUN_000018c8`; exact image addresses are
  `0x1738`/`0x18a6` (same logic, shifted layout; do not mix addresses).
- Ghidra `:8795` `FUN_00001744`: `uVar5 = (pa_low >> 12) | (pa_high << 20)`;
  low descriptor `desc & 0x68d | (uVar5 << 12)`, high `0x400000 | (uVar5 >> 20)` (XN +
  PA[35:32]); mode switch emits `0x603` (Attr0 Device), `0x60b` (Attr2 Normal WB), etc.
  Exact firmware constants from exact-image extraction: `MAIR0=0x4ffff404` (Attr0=0x04
  Device, Attr1=0xf4 Normal, Attr2=0xff Normal WB), `TTBCR=0x80800102`, `TTBR0=0xd000`
  (`docs/kpp/research/swarm2-sio-fabric-20261213.md:197-240`);
  endpoint-1 live table is at `0x2d000` for VA `0x03e00000`.
- Mode 57 exact-image hook writes the PTE directly at `0x2d000`:
  `addw r1,r1,#0x603`; `orr r2,r2,#0x400000`; `strd r1,r2,[r0]`;
  `mcr p15,0,r0,c7,c14,1` (clean PTE line); `dsb sy`; then one 32-bit transaction
  (`scripts/kpp/a10-sio-identity.S:28-54`; exact disassembly
  `build/kpp/a10-sio-identity/disassembly.txt`). For PA `0x210800000`, PFN
  `0x210800` gives low `0x10800603`, high `0x400002`; for a DRAM PA `0x8_04a14100`, low
  `0x04a14603`, high `0x400008` (Device) or low `0x04a1460b` (Normal WB Attr2).
- Exact mode 57 receipts (`12c9de73…` firmware backing; Fender publishes 68-byte hook at
  `0x8052c755e`/similar; fresh cache-inhibited receipt alias `0x86f00`):
  - identity `0x10e00000`: `179717493319390-sio-identity/...log`;
  - EDSCR `0x02013c02`: `179717710221620-...log`;
  - IORVBAR low `0x03e80001`, lock bit 1: `179717794158416-...log`;
  - event-7 source at `0x210edeff0` read `0x03708001`: `179718167560947-...log`;
  - **IORVBAR same-value write** panicked at L2C PIO: `addr=0x202050000`,
    `cmd=0x8`, `L2C_ERR_STS/ADR/INF=0x10001ffc00000200/0x108000202050000/0x8903`
    (`post-reboot-evidence-179717878628544/crashreports/panic-full-2026-12-13-171843.000.ips`);
  - **event-7 different-value store** `V-1` read back `V` all three times
    (`original=changed=restored=0x03a58001`, `reached=1 admitted=0 ignored=1`;
    `179718368676577-sio-identity/...log`);
  - **LOCK_SET** store of 0 read back `1/1/1` (`179718484875273-sio-recfg-lock/...log`);
  - **LOCK_RANGE** subtract store read back `0x37fb3600` three times
    (`179718549222359-sio-recfg-range/...log`);
  - **CWRR-EDITR** store from SmartIO rejected at L2C PIO at `0x202210084`, cmd `0x8`,
    requester/info `0x108810202210084/0x8903`
    (`179718959062496-cwrr-sio-editr/postcheck/panic-full-2026-12-13-202019.000.ips`).
- SmartIO core **does** write ordinary DRAM: the hook writes the receipt into its own
  `dma_alloc_coherent` firmware backing (PA `firmware+0x86f00`) through the stock Normal-WB
  data pages and performs `DCCIMVAC`/`DSB`; AP reads via a fresh cache-inhibited alias
  (`mode-57` logs, lines 9-19). That proves the core store/cache path to its own buffer, not
  an arbitrary protected DRAM PA and not the shim port. All SmartIO failures above are at
  other filters; none is an AMCC DRAM result.

## 3. Why existing negatives do not already falsify (and must not be overread)

| Existing negative | Protection actually tested | Why not an AMCC DRAM answer |
|---|---|---|
| Fender mode 54 (`AMCC Error`, `MCCAFERRLOG0=0x04a14100`) [M] | AMCC/CTRR protected-range write from **GFX external port** | Different physical port; AOP/PMP/SIO not exercised. |
| PMP mode 45 (`status=0x13`, original intact) [M] | Locked AOP SRAM / AKF per-target lock | SRAM is not DRAM; same readback unchanged cannot be transferred to AMCC. |
| SmartIO IORVBAR same-value write (L2C PIO panic) [M] | CPU-private PIO aperture | Rejected before IORVBAR lock; L2C is not AMCC. |
| SmartIO EDITR in CWRR (L2C PIO panic) [M] | L2C PIO aperture and core debug state | Same; core/EDITR not AMCC. |
| SmartIO event-7 / LOCK_SET / LOCK_RANGE unchanged readback [M] | Reconfiguration SRAM one-way lock (silent ignore) | Different SRAM/hardware lock; not DRAM or AMCC. |
| AOP/PMP/SmartIO CPU-private reads pass [M] | Read admission through L2C/fabric | Read access never implies write admission. |
| AOP mode 41 / Fender mode 53 ordinary-DRAM writes [M] | Ordinary DRAM outside protected range | Proves store/cache mechanics only. |
| Mode 66 SmartIO editr; mode 64/60 lock timing; mode 63 range [M] | Debug state, IORVBAR timing, range geometry | No requester write to AMCC-protected DRAM. |

## 4. Candidate C1 (single permission discriminator, not a complete route)

**Name:** AOP-port different-value write to an inert zero word inside the live
AMCC-protected DRAM range, using the exact mode-41 AOP ordinary-DRAM write/cache path.
**Status:** [U] unflown; specification only. All prior measurements remain as above.
**Artifact/evidence binding:** target kernelcache `ee5f45…` (18A8395 iPhone9,3); AOP bundle
`77dbb38a…` / image `7c399b42…` / Ghidra ELF `57daf4d2…`; mode-41 receipt
`build/kpp/a10-aop-trigon/logs/179700463711936-dram-witness/Documents/a10-warm-lab-mode-41-179700463711936.log`
(boot ID `1796993414.266173`, result 0); AMCC handler `FUN_fffffff006d43830`; mode-54 target
`unslid VA 0xfffffff007770100` (`__LAST+0x100`), target PA from live slide. No test artifact
exists yet; no hash is fabricated.

### 4.1 Existing primitives that make AOP the smallest vehicle

1. [M] Trigon/libkrw arbitrary ordinary-DRAM access + CPU0 reset/ROP harness;
   [M] AOP code execution from AP shared DRAM and AOP shell command 3 arbitrary
   32-bit physical write (mode 41), including an exact different-value marker, AP+AOP
   readback, and zero restore.
2. [B] AOP 36-bit LPAE mapping: Normal `0x403` leaf with high word PA[35:32] already used for
   PA `0x87e068000` (mode 41) and `PA|0x403` in Trigon (`aop.c:460-461,495-528`); the
   protected range also lies in PA high nibble `8`.
3. [S/B] AOP shell `DSB; DCCMVAC; DSB; ISB` and AP `DMB; sys_dcache_flush; DMB` cache
   protocol already proven for a different-value ordinary-DRAM store.
4. [M] AOP port reaches CPU-private read paths (EDSCR/IORVBAR) and its retained/AOP callbacks
   run; no AOP write to AMCC-protected DRAM has ever been issued.

### 4.2 Smallest decisive test specification (no code/device action)

All checks fail-closed; no controller-register writes (lane 01 owns AMCC registers).

1. Same boot validation: exact build/device/kernel identity and slide; read live nonzero
   protected bound cells at `0xfffffff0070e3b20/28` and live AMCC range/lock read-only;
   select the mode-54 inert zero word `phys(__LAST+0x100)` only if it is inside the live
   AMCC-protected range and `[rorgn_begin,rorgn_end]`, and its containing 64-byte line is
   verified all-zero/inert (Normal-WB writeback may emit a full line). Record its position
   relative to the CPU range separately: `__LAST` is outside `[ctrr_begin,ctrr_end]` on this
   target, so requiring CPU-range membership would make this discriminator impossible.
   This is an AMCC write-permission test, not a CPU fetch test. Record target PA and its
   low 32 bits; require address uniqueness in the protected range for panic-log matching.
2. Preserve mode-41 hook geometry: validate exact AOP firmware/hashes, zero free PTE pair,
   `root=0x01077f80`, `TTBCR=0x80800307`; install shell/target leaves, target VA `0x010df000`,
   target descriptor `(target_pa & 0x000000fffffff000) | 0x403` (AOP Attr0 Normal WB; high
   word carries PA[35:32]=8); clean/verify PTE lines and TLB; do not alter Arm64/AP code.
3. **Same-boot ordinary-DRAM positive control:** using the identical AOP hook and shell, write
   a distinct marker to the already-proven PurpleGfxMem witness page (`gMappingBase+AP_PAGE_SIZE`,
   outside AMCC), clean, read back through AP fresh alias and AOP, restore zero, verify exact
   zero. Abort as setup failure if this control fails.
4. **Protected-target test:** verify pre-value is zero through a fresh cache-inhibited AP
   alias after `sys_dcache_flush` (and an independent AOP read). Issue **one** AOP command-3
   store of a non-zero marker different from zero into the target word (not same-value), then
   the shell's `DSB; DCCMVAC; DSB; ISB`, wait for AOP command completion/status. Read target
   through a **newly created** cache-inhibited AP alias (and optionally a second AP path/AOP
   read) after cache maintenance.
5. Outcome classification:
   - **Accepted (positive):** marker observed in AP fresh alias (and consistent independent
     read). Restore zero via the same AOP store, clean, verify zero via fresh alias; verify
     adjacent bytes unchanged. Only this changed-memory observation is admission.
   - **Rejected at AMCC (negative):** target unchanged and the terminal panic report shows
     `AMCC Error!`, `MCCAFERRLOG[0]` low 32 bits matching target PA, with `INTSTS` transaction
     bit(s) matching mode-54 class; panic may occur before app log fsync, so the panic report
     is the terminal receipt. Do not infer which internal handler branch failed (agent ID not
     printed).
   - **Unresolved / blocked:** target unchanged with no matching AMCC error/panic. This is
     **not** acceptance and not proof of AMCC allowlist: could be stale AP/IOP cache, PTE/TLB
     issue, silent pre-AMCC drop, or non-fatal handler counter. Check AOP-side readback after
     clean, fresh aliases, and AMCC error/status counters (read-only, coordinate lane 01);
     treat as negative for write authority if the positive control passed.
   - Any marker + AMCC error/panic together is invalid/fatal; restore only after reboot if
     state not provable; do not count as acceptance.
6. Controls against stale observations: no same-value store; marker differs from pre-value;
   AP readback uses fresh cache-inhibited alias (mode-57 publication proved stale AP aliases
   are real); IOP store uses explicit `DCCMVAC`/`DSB` (a DSB alone does not clean a Normal-WB
   dirty line; an AOP-side readback before clean can show the cached marker while DRAM/AMCC
   is unchanged); verify target PTE/descriptor readback and TLB invalidation; snapshot and
   restore; fsync host log before the sensitive transaction and preserve panic reports.

### 4.3 Why existing negatives do not falsify C1; strongest objection

Existing negatives are other ports/protections (Section 3). C1 is the first write from the
AOP physical port to the exact protected-range address class that mode 54 rejected only for
Fender. **Strongest objection/falsifier:** the exact AMCC handler and mode 54 indicate an
address-based reject policy for non-IODAP ports, with no evidence of an AOP/PMP/SIO exemption;
a clean AMCC rejection (matching `MCCAFERRLOG`) would close the AOP port for protected-DRAM
writes. It would still not literally measure PMP/SmartIO ports, but would strongly bound the
IOP allowlist hypothesis; do not rerun alias/value/width variants without a new hardware
observation. Conversely, a marker landing would prove an unexpected allowlist/bypass and
immediately justifies the follow-on protected-code step below.

### 4.4 Complete conditional chain to m1n1 AND Linux with MMU enabled

Eligible primitives before C1: Trigon/libkrw, wired arena, CPU0 saved-context ROP, reset
catch, CWRR, AOP/PMP retained execution, SmartIO awake execution, Fender ordinary-DRAM
staging, and mode-41 AOP ordinary-DRAM write. None gives an EL1 fetch outside KTRR's locked
executable range after relock: the three gateway flights faulted at the first private-DRAM
instruction with `ESR=0x8600000f` despite executable leaves; mode 63 showed the live CPU
executable range `[0x802dd4000,0x804efffff]` lies wholly inside the AMCC-protected range
`[0x802dd4000,0x804f04000]`, with no writable in-boundary executable page.

If C1 is positive, the new protected-DRAM write authority must still be converted into the
**missing edge: a CPU execution transition that leaves KTRR compatible with m1n1/Linux
MMU-on execution.** A concrete conditional sequence:

1. Use the confirmed IOP protected-write primitive to write the AMCC-protected, KTRR-executable
   reset-vector page at `phys(0xfffffff007138400)` (exact entry VA; KTRR lower/upper/lock sites
   at `0xfffffff00713845c/460/468`) with a small position-independent branch/stub into the
   retained m1n1 entry, cleaning the line to PoC and verifying via independent alias.
   Alternatively write nonzero widened bounds into protected cells `0xfffffff0070e3b20/28`
   covering m1n1/Linux, but that alone does not supply a PC redirect and must remain nonzero.
2. **Do not zero `ctrr_begin`/`ctrr_end`:** exact reset-vector disassembly at
   `0xfffffff00713843c..0xfffffff007138458` loads the two bound cells and executes
   `cbz x17, 0xfffffff007138448` / `cbz x19, 0xfffffff007138458` (self-loops) before the
   KTRR MSRs. Zeroing a bound cell hangs before lock; it does not skip lockdown.
3. Trigger a CPU0 reset (PMGR/core reset or the proven reset/CWRR path) so the core fetches
   the modified reset-vector page with KTRR clear and branches to m1n1 **before** the stock
   lock sequence (or, with widened nonzero bounds, locks a range that includes m1n1/Linux and
   then redirects via the patched vector). CPU reset clears that core's KTRR state; the reset
   vector fetch is from an in-range/identity page. Ensure I-cache/cache coherence of the
   patched vector across reset.
4. m1n1 `_start` runs EL1 with MMU off; when m1n1/Linux sets `SCTLR_EL1.M=1`, KTRR must be
   unlocked/clear (branch before lock) or the locked bounds must cover the physical executable
   range of m1n1/Linux; otherwise the first out-of-range fetch faults exactly as before.
   This is the required edge; C1 alone, a read, or an MMU-off entry cookie does not supply it.

**Implementation unknowns (must remain unknown until measured):** whether an IOP write admitted
at the inert padding word has identical behavior on the reset-vector page/bound cells (same
AMCC range, but not measured); whether AMCC error handling/panic cleanup leaves AOP SRAM
hook/PTE state across reboot (mode-41 cleanup was clean; panic path not tested); exact KTRR
range encoding/alignment and whether widened bounds are accepted (lane 07); cache/I-cache
coherence and reset ordering for a patched vector (both from IOP Normal-WB write and AP
fresh-alias visibility); whether AMCC rejection from AOP occurs as a posted write error after
AOP status/a receipt, and whether panic hits before any app journal survives; exact AOP/PMP/SIO
AMCC agent IDs are not recorded in panic logs.

### 4.5 PMP and SmartIO as same-hypothesis alternatives (not separate candidates)

- **PMP retained port:** exact code exec already exists; change target descriptor to Normal
  Attr0 `(PA&~0xfff)|0x403`, high `0x00600008`, add target-line `DCCMVAC`/readback, write a
  different marker to the same protected inert word, and observe via AP fresh alias. It runs
  in the retained post-wake context, so an AMCC rejection may panic only when the AP resumes
  or may race app receipt; add readback/log retention design and reboot recovery. Its only
  measured reject is AOP SRAM status `0x13`, not DRAM. Not promoted because timing/observability
  and DRAM cache path are weaker than AOP mode 41.
- **SmartIO core port (awake):** Fender publication + exact endpoint-1 hook remains the
  awake vehicle; change the direct PTE leaf from `0x603` to Normal-WB `0x60b` (high
  `0x400008` for PA high nibble 8), add `DCCMVAC` of the target line, do a different-value
  store + fresh-alias readback/restore (same outcome rules; positive ordinary-DRAM control on
  a known ordinary page first). This needs a new longer hook/publication geometry and a fresh
  boot (endpoint-1 one-shot; mode-57 publication sensitive), so it is larger than AOP mode 41.
  Its existing L2C PIO/SRAM negatives do not answer AMCC. Do not substitute the shim: its
  physical requester identity relative to the SIO core is unknown and its driver path is
  peripheral-bound, not a chosen-data arbitrary DRAM write.

## 5. Contradictions and uncertainty retained

- **Mode 54 vs AMCC handler:** mode 54's panic address is inside live `rorgn`, and the handler
  has a non-fatal branch for agent IDs `<2` with matching fingerprint/range, yet it panicked.
  The panic record omits `+0x724/+0x728`, so agent-ID vs fingerprint attribution is unknown.
  Do not state Fender's AMCC agent ID or that the handler has no per-agent branch; use the
  observed address match as the rejection proof and keep the branch mismatch **[U]**.
- **“AOP DMA/EC0p” as a separate master:** not established. EC0p is the external-segment
  address passed to AOP firmware (`aop.c:414-431`); mode 41 writes through the AOP core's own
  LPAE mapping. A distinct AOP DMA physical requester is **[U]**, not a measured fact.
- **SmartIO image provenance:** exact D101/18A8395 firmware is `12c9de73…`; shared Ghidra
  `:8795` is sibling `408adbb0…` (function addresses differ by ~0xc; same mapper logic).
  Use exact-image receipts for live facts and sibling Ghidra only for decompiled logic.
- **Static vs live KTRR cells:** Ghidra `:8784` static bytes at `0xfffffff0070e3b20/28` read
  zero; XNU's `rorgn_stash_range` analogue (`FUN_fffffff007271470`, stores at
  `0xfffffff007271668/16b8`) initializes these cells during boot; mode 63 measured nonzero
  live values. Do not attribute these stores to iBoot or use static zero as a live bound.
- **Mode 41 scope:** target `0x87e068000` is PurpleGfxMem/VRAM, outside XNU managed DRAM and
  the measured AMCC range; it is a positive control for the AOP store/cache path, not an
  AMCC result. Mode 45's snapshot `0xb125e0a4` differs from the older AOP lock doc's boot
  value; unused SRAM contents vary by boot, so snapshot/restore is mandatory.
- **No probability is assigned:** prior swarm percentages were subjective and did not
  separate the untested requester allowlist from Fender's measured port.

## 6. Result for orchestrator

- **Bounded negative [M]:** no AOP/PMP/SmartIO evidence establishes write authority over
  AMCC-protected DRAM; Fender mode 54 tested only the GFX port, and all IOP negatives are
  SRAM/AKF locks, L2C PIO aperture, or ordinary DRAM outside AMCC.
- **One candidate test (C1, not a complete route):** reuse exact mode-41 AOP 36-bit LPAE
  Normal write path to issue one different-value marker into the mode-54 inert zero word
  inside live protected range, with same-boot ordinary-DRAM positive control, `DCCMVAC`/DSB
  publication, and fresh cache-inhibited AP readback/restore. Marker = accepted; matching
  `AMCC Error`/`MCCAFERRLOG` = rejected; unchanged/no error = unresolved, not allowlist.
- **Required missing edge to m1n1 + Linux MMU-on:** even a positive C1 only supplies protected
  DRAM write permission; you must still patch protected reset-vector code or nonzero widened
  KTRR bounds and obtain a CPU reset/redirect that leaves KTRR clear/wide enough for
  m1n1/Linux when MMU turns on. Zeroing `ctrr_begin` hangs at the reset-vector `cbz` self-loop
  and does not skip lock. PMP/SmartIO are same-hypothesis alternatives; AOP EC0p is not a
  distinct master; SIO shim port identity remains unknown. No device action taken.

## Orchestrator review — 2026-12-23

Cross-checked the mode-41 raw receipt, mode-54 final ledger entry, and mode-63
range receipt. The permission hypothesis is retained as unmeasured, not promoted
to a bypass. Three report corrections were applied: Fender is itself an A7IOP
role; `__LAST+0x100` must be AMCC-covered but is CPU-KTRR-excluded; and the live
KTRR bound cells are initialized by XNU, not established here as iBoot writes.
No device action or test implementation followed this review.
