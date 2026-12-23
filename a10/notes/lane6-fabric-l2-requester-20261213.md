# Lane 6 — L2 / cache transaction and requester-confusion bugs (A10/T8010)

Date: 2026-12-13. Research only: no device, no source or ledger edits.
Target: iPhone9,3 / D101AP / T8010 / iOS 14.1 18A8395 (kernelcache
`597E91FD-B237-853B-BAE5-E2E6DEBD2289`).

Evidence tags: **[M]** device measurement already in the ledger; **[B]** read in
a binary (shared Ghidra or the exact checked-in payload source); **[D]** device
tree; **[P]** public; **[I]** inference, explicitly not measured.

## 0. Verdict

**No viable fabric/L2/cache/requester-confusion mechanism is left for this
target, and no new flight is warranted from this lane (confidence ~80%).**

The decisive new datum is a *descriptor-identical differential*: the PMP/AOP's
accepted 4-byte EDITR store and Fender's refused 4-byte EDITR store used the
same MAIR index (1 = Device-nGnRE), the same width, the same address, the same
CPU0 state L, and the same page-descriptor AP bits (bit 6 = 1, bit 7 = 0,
writable). They differ only in the physical master. The L2C PIO aperture is
therefore gated by master port, not by transaction attributes, width, mask,
cacheability or page permissions. A10 exposes no software remap for that gate:
no `dapf` node in the D101 device tree, the T8010 DART/SMMU has no SID/VMID
translation, and the AMCC range registers are read-only after iBoot. And even a
spoofed master could not help: the PMP/AOP *already* reaches both EDITR and
IORVBAR while privileged and always-on, and those two targets are blocked by
core-side execution refusal (EDSCR.ERR) and the IORVBAR lock bit, not by fabric
admission.

## 1. Exact error-record decoder (corrected and completed)

Decompiled on shared Ghidra `:8784` (the exact 14.1 kernelcache),
`AppleARM64ErrorHandler`. The strings and tables are at
`0xfffffff0058b6d1e..` and `0xfffffff006f23750/0xfffffff006f23330`.

Format: `L2C <kind> error<reason> from <requester>: FAR=… STS/ADR/INF=… addr=…
cmd=…(<name>)`.

| Field | Extraction | Meaning |
|---|---|---|
| kind | STS bit 9 | `PIO` (register access into the CPU complex); bit 7 = `Bus` |
| reason | `(INF >> 16) & 3` | 0 `addr map hole/size mis-match`, 1 `bad cmd`, 2 `bad size`, 3 `bad mask` |
| requester | `(ADR >> 56) & 7`, table `0xfffffff006f23750` | **0 = cpu0, 1 = snoop, 2 = cpu1, ≥3 = UNKNOWN** |
| command | `(ADR >> 48) & 0x7f` | 0x08 write, 0x10 read; the kernel's name table (`0xfffffff006f23330`) has **no** entry for any value seen, hence `UNKNOWN` |
| address | `ADR & 0x1fffffffff` (37 bits) | exact requested physical address |
| info | INF bits 3:0 | transfer size − 1 in every record (3 = 4 B, 7 = 8 B, 0xf = 16 B) |
| info | INF bits 8, 11, 13, 14 | attribute-dependent, **not decoded**; use as a fingerprint only |

Correction to the older text: the requester enum is *not* "0 cpu0, 1 snoop,
2 cpu1" plus an unnamed value; index ≥3 falls back to the string `UNKNOWN`
(`0xfffffff0058b6d65`), not to `snoop`. This matters: **every record below
prints `snoop` because the decoded field is exactly 1.**

### 1.1 What the record does not say

`requester = snoop` is the L2C's port class for *anything that is not a local
CPU-core access*, including a CPU1 store that leaves and re-enters the complex,
the PMP/AOP, GFX, ISP, etc. **The record therefore cannot identify the GFX as
the master.** The mode-55 attribution rests on the flight's provenance
(PTE published, Fender store executed, receipt reset), not on a decoded field.
An adversarial review should keep that distinction.

## 2. All measured PIO records (exact values)

`STS` is `0x10001ffc00000200` unless noted `…202` (low bit 1 set; not decoded).
Every record has requester = 1 (snoop).

| # | Master / context | State | Access | ADR | addr | cmd | INF | Verdict |
|---|---|---|---|---|---|---|---|---|
| A | CPU1 user mapping | R | w32 +0x84 | `0x108800202210084` | `0x202210084` | 8 | `0x2103` | refused (map hole) |
| B | CPU1 user mapping | R | w64 +0x80 | `0x1088a0202210080` | `0x202210080` | 8 | `0x2107` | refused (map hole) |
| C | CPU0, task `bird` | ? | r32 0x202110314 | `0x110000202110314` | `0x202110314` | 0x10 | `0x2103` | refused (map hole) |
| D | CPU1 protected EL1 (PAN=1) | L | w32 +0x84 | `0x108800202210084` | `0x202210084` | 8 | `0x2003` | refused (map hole) |
| E | CPU1 protected EL1 (PAN=1) | L | w64 +0x80 | `0x108800202210080` | `0x202210080` | 8 | `0x2107` | refused (map hole) |
| F | Fender, AttrIdx2 | L | 16 B cached wb | `0x10c800202210080` | `0x202210080` | 0xc | `0x2490f` | refused (**bad size**) |
| G | Fender, AttrIdx1 Device | L | w32 +0x84 | `0x108810202210084` | `0x202210084` | 8 | `0x4903` | refused (map hole) |
| H | CPU1 protected EL1 (PAN=0, AP=01) | L | w32 +0x84 | no record | `0x202210084` | 8 | — | **accepted, EDSCR.ERR** |
| I | PMP/AOP retained payload | L | w32 +0x84 | no record | `0x202210084` | 8 | — | **accepted, EDSCR.ERR** |

Sources: A–E and C from the `.ips` panic strings; D/E from
`panic-full-2026-12-12-044350/044840`; F/G from
`17971137476795-gfx-editr-nop` and `179711489623283-gfx-editr-nop`; H from
`a10-el1-editr-rop-20261212.md` mode 49; I from
`a10-aop-trigon/logs/179704358486561-editr-nop/aop-hold-host.log`.

## 3. The descriptor-identical differential (the new result)

The PMP/AOP and Fender payload constants are checked in, so both descriptors can
be compared exactly **[B]**:

| | PMP/AOP accepted (`aop-safe-mmio-shell.S`) | Fender refused (`a10_gfx_test.c`) |
|---|---|---|
| descriptor | `0x02210447` / high `0x00600002` | template `0x0060000201e1044b`, i.e. `…01e1044b` |
| AttrIdx (bits 4:2) | 1 | 1 after the mode-55 fix (2 before) |
| MAIR byte for AttrIdx1 | `0x4ff404ff` → `0x04` Device-nGnRE | same firmware MAIR0 → `0x04` Device-nGnRE |
| AP bits (6, 7) | (1, 0): user-accessible, writable | (1, 0): user-accessible, writable |
| AF | 1 | 1 |
| width / address | 32-bit / `0x202210084` | 32-bit / `0x202210084` |
| CPU0 state | L (explicit hold, `state_l_execute`) | L (mode 55 signals `go` only after the hold) |

The mode-55 source is explicit about the ordering and the descriptor: the PTE is
published, the cacheline is kept dirty for one second, `state_l_execute()` holds
CPU0, and only then does the trigger set `go`; the receipt is cleared first, so a
new receipt would prove the Fender store ran during the hold. So the Fender PIO
*was* issued in state L, with the same memory type as the accepted PMP write.

Consequences:

1. Width, byte mask and alignment are not the cause: the same 4-byte mask-3
   transaction is accepted from the PMP; reason 0 (not 3) already excluded mask.
2. Cacheability/ordering is not the cause: the accepted PMP write is
   Device-nGnRE, exactly the type used by the refused Fender write. nGnRnE is
   also not sufficient (record D is nGnRnE and refused).
3. Page privilege is not the cause at descriptor level: both leaves are
   `(bit6=1, bit7=0)`. There is no "privileged" bit difference to flip; setting
   bit6=0 would only *remove* user access and, if the firmware runs at USR,
   fault the access before it reaches the fabric.
4. Cache maintenance is irrelevant: the refused case is a single uncached
   4-byte Device write.

**The discriminator is the physical master port.** The ledger's phrase "blocked
by fabric requester policy" is therefore right about the outcome but for a
narrower reason than "requester class": it is the *port*, and the 3-bit
`requester` field is too coarse to see it.

## 4. Why no A10 software can change that port

| Candidate lever | Finding | Tag |
|---|---|---|
| DAPF / per-master address filter | `has-dapf` and `AppleDAPF` strings exist in the kernelcache, but the D101 device tree has **no** `dapf` property or node; the A9 live `IODeviceTree.txt` has none either. The code is generic and unused on this chip. | [B][D] |
| DART stream ID / SMMU VMID | T8010 DARTs (apcie0/1, ave, disp0, isp, jpeg, scaler) are `dart,s8000/s5l8960x`: 4 streams, only TTBR/TCR, and the SMMU front-end mirrors only the per-stream enable bit. There is no SID that the fabric uses for the PIO requester field. A DMA master's ID is fixed by its port. GFX has no DART at all (own MMU). | [B][D] |
| AMCC range/requester config | The T8010 AMCC handler reads INTSTS, TAGPARLOG, MCCDATERRLOG, MCCAFERRLOG, RNKCFG and the CTRR base/end (`+0x7e4/+0x7e8`, 16 KiB granularity). It has no requester field and no per-master policy. The range registers are read-only after iBoot. | [B][M] |
| L2C PIO aperture map | The kernel only reads/clears STS/ADR/INF via `s3_3_c15_c8/c9/c10`. No writable aperture-map register was found in the kernel. This is the one unexplored place; see §6. | [B] |
| AOP/PMP as the already-working master | The PMP does reach EDITR and IORVBAR with the same descriptor class and is privileged/always-on. So a spoofed GFX port would add nothing the PMP does not already provide. | [M] |

Also relevant: the AMCC handler's "AMCC Error from IODAP (ignored)" branch shows
the only special requester class is the I/O debug access port (JTAG/DAP), which
is not software reachable.

## 5. Cache / AMCC side

- **Closed by address.** Mode 54's `MCCAFERRLOG[0]=0x04a14100` matches the
  intended target PA `0x804a14100` exactly, and the handler decides from the
  address against the 16 KiB CTRR window. No transaction class (write,
  writeback, snoop, cache maintenance) changes the address check.
- **Closed by public precedent.** dmaFail/CVE-2023-38606 is the same mechanism
  on A12+ (AGX cacheline poisoning → CTRR write → AMCC reject) and is a PPL
  bypass, not a KTRR bypass; A10 has no PPL (lane 7 §2.5 agrees).
- **Not reachable in principle.** To get attacker bytes into a line for a CTRR
  PA you must first dirty that line, which requires the very write AMCC rejects.
  A read fill gives you Apple's bytes, not yours. So "cache-line content
  confusion" cannot satisfy the KTRR physical-fetch rule.
- **Not the reason for the Fender failure.** Record F is a *PIO* (MMIO) error,
  not an AMCC error: a cacheable store to a Device target became a 16-byte
  writeback and the PIO port rejected the size. It says nothing about DRAM.

## 6. Ranked hypotheses, expected signatures, smallest decisive tests

Probabilities are engineering priors, not independent.

| # | Hypothesis | P | Bus-level expected signature | Smallest decisive test |
|---|---|---|---|---|
| H1 | Hard-wired master-port gate: only the CPU-complex port and the PMP/AOP control port carry the CPU-private PIO aperture; the general accelerator snoop port has no entry. | **75%** | Any GFX/ISP/AVE 4-byte Device PIO into `0x2020_0000..0x202f_ffff` yields STS bit9, requester=1, reason=0, addr = requested PA; INF varies with AxCACHE only. PMP/CPU1 privileged writes produce no record. | Already effectively measured by A/I vs G. Finish offline by enumerating every `s3_3_c15_*` access and any `AppleFabricTrace`/AMCC config window for a per-port aperture register. If none exists, H1 is structural. |
| H2 | Attribute/privilege gate (GFX firmware runs USR, so its PIO is unprivileged; the aperture requires privileged). | 10% | A descriptor-only change (bit6=0 privileged-only leaf, same 4-byte Device write) would either reach (EDSCR.ERR, no record) or fault in the GPU MMU (no record, no receipt). | One mode-55-style flight with only bit 6 of the same leaf cleared. Rejected: the accepted PMP leaf has the *same* AP bits, so there is no evidence privilege differs; and a positive result still only reaches an EDITR that refuses execution. Do not fly without a new argument. |
| H3 | Address-slot alias: `0x2022_xxxxx` (cpu2's slot on A10X) is a hole for fabric requests; the documented `0x2020_10084` or the cluster block `0x202f_50000` might accept a snoop PIO. | 8% | Different `addr` in the record, or no record and EDSCR.ERR if it reaches. | Offline: check whether the L2C's address decode is per-slot (pongoOS/A11 maps, iBoot tunables for `0x202f50000`). Device test only if a slot-specific decode is found. No goal upside: the PMP already reaches the same unit. |
| H4 | AMCC/cache transaction-class bypass. | <2% | AMCC error with `MCCAFERRLOG` = target PA, independent of class. | None; mode 54 + the handler decompile settle it. |
| H5 | DART/SID/VMID spoof. | <2% | No fabric-visible field changes; DART only translates IOVA→PA. | None; T8010 geometry settles it. |
| H6 | Writable L2C PIO aperture-map / error-injection register at `s3_3_c15_c11..c15`. | 5% | Unknown; if it exists, writing it could add the GFX port to the aperture (signature: G would be accepted). | Offline only: enumerate all IMPDEF sysreg accesses and any L2C kext code; do not write anything on device until the register is identified and its reset value known. |

## 7. Recommendation to the orchestrator

1. **Do not spend a flight on lane 6.** The master-port explanation is supported
   by identical descriptors, and no A10 software remap exists. A GFX port spoof
   would at best reproduce what the PMP/AOP already does.
2. **Record the decoder correction** (requester 1 = snoop for all external
   accesses, ≥3 = UNKNOWN) so future lanes do not cite the record as proof of a
   specific master.
3. **Redirect the remaining effort** to the pre-lock data-only lanes (reset
   vector inputs, event-7, PMP retained dispatch) — the fabric is not the
   blocker for those, and the PMP is the proven capable writer.
4. If a flight is ever desired despite (1), the *only* mechanism-based one is
   H2's single descriptor bit, and its stated purpose is to decode the gate, not
   to produce a warm jump. It should be decided jointly with lane 3 (aliases)
   and only if the offline L2C register enumeration in H6 returns a real
   aperture-map register.

## 8. Artifacts consulted

- `docs/kpp/A10-WARM-JUMP-LEDGER.md` (state at 2026-12-13 00:02)
- `docs/kpp/experiments/a10-el1-editr-rop-20261212.md`
- `docs/kpp/experiments/a10-ktrr-locked-20261126.md` §§8.4, 15.11–15.14
- `docs/kpp/experiments/a10-debug-inbound-20261127.md` §2.3
- `docs/kpp/experiments/a10-gfx-foreign-requester-20261210.md`,
  `a10-isp-foreign-requester-20261210.md`
- `third_party/Trigon/Trigon/Exploit/a10_gfx_test.c` (descriptor constants,
  mode-55 ordering), `scripts/kpp/aop-safe-mmio-shell.S`,
  `scripts/kpp/a10-pmp-mmio-read.S`
- `.ips` records under `build/kpp/a10-aop-trigon/logs/*-gfx-editr-nop/` and
  `build/kpp/a10-rop0-gateway/panics/`
- Ghidra `:8784` (A10 14.1 kernelcache: `AppleARM64ErrorHandler`, string/table
  decode, AppleT8010PlatformErrorHandler/AMCC handler); Ghidra `:8794`
  (18A8395 GFX firmware)
- `build/kc/iphone7/dt/d101.json`, `build/firmware/private/IODeviceTree.txt`
