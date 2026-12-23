# A10 PMP restored-context and foreign-MMIO stages

Date: 2026-12-10  
Target: D101AP / T8010 / iOS 14.1 `18A8395`  
Status: restored-context stage passed live; cache-publication flight captured
the coherent PMP MMU object on device and exposed the corrected reset-built
TTBR0 geometry. The old foreign-MMIO payload remains offline-only and is now
known to use the wrong table model.

## Result

The PMP retained-resume route now has two additional bounded stages:

1. **Restored-context sentinel (device-ready).** The retained-reset stub edits
   only Apple's already-saved return PC, then tail-chains Apple's complete
   restore. A Thumb stub advances a second sentinel after the normal MMU,
   stack, banked registers, and FP state have been restored. It touches no
   foreign MMIO and patches no live PMP text.
2. **PMP-originated AOP identity read (offline-only).** A separate payload
   walks the runtime LPAE tables, installs one temporary Device PTE for
   `0x210800000`, reads the identity word at `+8`, and removes/TLB-invalidates
   the PTE before returning. This payload is deliberately absent from the
   signed app until stage 1 and the restored-context sentinel pass live.

The key improvement is that neither stage needs the PMP DMA allocator or an
awake code hook. The pre-resume half first runs after the retained reset, when
the PMP has already crossed the cache/power boundary we are trying to prove.

## Why the restored-context hook is exact

`pmp_platform_can_sleep_arm` at `0x01000848` saves the return frame as:

| Saved-context offset | Value |
|---:|---|
| `+0` | return CPSR, with Thumb state derived from LR bit 0 |
| `+4` | return PC |
| `+8..+40` | R4-R12 |
| `+44` | SP |
| `+48` | LR |
| `+52` | TPIDR |

`pmp_resume_arm` at `0x01000968` reverses this layout. Its final
`ldmdb ...^` loads saved `+0` into R2 and saved `+4` into R3; it then moves R3
to LR, R2 to SPSR, sets `r0=0`, and executes `movs pc,lr`.

The only two callers of `pmp_can_sleep_thumb_veneer` are:

- `0x0100fda8`, saved Thumb return `0x0100fdad`;
- `0x0100fdfa`, saved Thumb return `0x0100fdff`.

The phase-2 pre-resume payload therefore refuses to patch unless:

- Apple's saved-context pointer cell `0x01017384` contains the exact static
  context address `0x010171d0`; and
- saved context `+0` says Thumb System mode (`T=1`, mode `0x1f`); and
- saved context `+4` is exactly one of those two returns.

It records that return, replaces `+4` with `0x010128d9`, cleans the context and
state cache lines, and enters Apple's original resume. The Thumb hook at
`0x010128d8` uses only caller-clobbered registers, validates the recorded Apple
return again, restores saved context `+4` to that return, publishes the cache
line, restores `r0=0`, and branches to it. Thus a completed post-wake hook does
not leave the saved frame referring to the cave. An invalid return stops inside
the retained payload instead of branching to an unknown address.

## Phase-2 exact layout

Source: `scripts/kpp/a10-pmp-postwake.S`

| Item | PMP VA | AP PA |
|---|---:|---:|
| retained pre-resume entry | `0x01012800` | `0x20e512800` |
| restored-context Thumb hook | `0x010128d8` (`+1` in saved PC) | `0x20e5128d8` |
| pre count | `0x01012940` | `0x20e512940` |
| post count | `0x01012944` | `0x20e512944` |
| status | `0x01012948` | `0x20e512948` |
| saved Apple return | `0x0101294c` | `0x20e51294c` |

Exact payload:

- size `0x150` / 336 bytes;
- SHA-256
  `5bb3706dbfa7bf431eb640267f5bdd2b9adc1d5ef577f3705b66b64b8aac27e6`;
- status `1`: pre-resume entered;
- status `2`: saved return validated and hooked;
- status `3`: restored-context hook entered;
- status `0xe1..0xe4`: fail-closed context/return/CPSR validation failure.

Build and verify:

```sh
scripts/kpp/a10-pmp-postwake-build.sh
```

The verifier pins the exact firmware and immutable-prefix hashes, requires the
whole `0x150` cave range to be zero, checks every critical literal and payload
hash, and proves generated rollback returns to the original firmware bytes.

Signed lab modes:

- 15: arm restored-context sentinel;
- 16: read-only check;
- 17: exact rollback.

The host runner refuses mode 15 until a successful phase-1 retained wake and
phase-1 rollback have both been recorded for the exact device, build, both
phase payload hashes, and one shared `kern.boottime` identity. Autorun passes
those values back into the app. Direct UI use cannot arm phase 2 because it
lacks the proof. Before either ARM mode writes hardware, the app atomically
writes and rereads an `in_progress` Documents journal. Success changes it to an
exact phase-bound `armed` journal; only that phase's CHECK/ROLLBACK remains
enabled, and the journal is removed only after verified rollback. The host
mirrors it with `PMP-ARMED.txt` and deliberately leaves the app alive while
armed. An interrupted/corrupt journal or fatal state is reboot-bound.
An ARM refusal is classified as clean only after the seed and cave are
pristine, the retained dispatch pointer is safe, and (for phase 2) the saved
PC is either zero or an exact Apple return; only then may a pristine-hash
mismatch remove the pre-write journal.

## Firmware MMU machinery

The firmware contains a complete runtime LPAE mapper:

| Address | Ghidra name | Role |
|---:|---|---|
| `0x01007538` | `pmp_mmu_alloc_table_page` | allocates 4 KiB table pages |
| `0x0100759c` | `pmp_mmu_attributes_to_lpae` | converts firmware attributes |
| `0x010076b4` | `pmp_mmu_install_range_recursive` | installs/removes descriptors |
| `0x01007b98` | `pmp_mmu_map_pages` | locked public map wrapper |
| `0x01007c04` | `pmp_mmu_unmap_pages` | locked public unmap wrapper |
| `0x0100dd04` | `pmp_dma_attr_to_mmu_attr` | maps DMA `0x201/0x202` to `0x401b` |

Startup metadata is at `0x0101ceb4`: runtime pool base at `+0`, total/used at
`+4/+8`, and the inherited TTBR0 root VA at `+0x0c`. The object records shift
21, virtual base page zero, live virtual range `0x2000` pages, and reset
VA-to-PA relocation `0xff000000` at `+0x3c`. The nearby `0x40000` constant is
used only by the cold MMU-off table-initialization branch. On the retained
MMU-on path, startup inherits reset's TTBR0 and computes `+0x18` as
`1 << (20 - (TTBCR & 7))`; `TTBCR.N=7` therefore produces `0x2000`.

Those fields do **not** mean TTBR0 was allocated from the runtime pool. Reset
sets `TTBCR.N=7`, constructs a 16-entry/0x80-byte TTBR0 root at
`0x011f8f80`, and gives that root a `0x2000`-page (32 MiB) address span.
For VA `0x0101e000`, reset installs root index 8 (`+0x40`) pointing to the
self-mapped L3 page at VA `0x01015000`; the table descriptor has low bits
`0x403`, high word `0x00600000`. Startup later allocates the sole runtime-pool
page at `0x01014000` for the secondary root/TTBR1 path. Live metadata was
`pool=0x01014000,total=1,used=1,root=0x011f8f80,relocation=0xff000000`.

Calling the public mapper in the power-transition critical section would add
lock/allocator uncertainty. The replacement MMIO payload should walk the
reset-built TTBR0/L3 directly and separately validate the runtime pool only as
the secondary-root allocator it actually is.

## Offline PMP-originated MMIO payload

Source: `scripts/kpp/a10-pmp-mmio-read.S`

The exact firmware image ends at VA `0x0101d000`. VA `0x0101e000` is in the
same reset-built L3 table but outside the mapped image:

- TTBR0 root index `8`, descriptor offset `0x40`;
- reset-built L3 VA `0x01015000`;
- L3 index `0x1e`, PTE offset `0xf0`.

The 2026-12-10 offline MMIO payload below predates that live correction: it
mistakenly treats TTBR0/L3 as runtime-pool allocations and must not be promoted
or flown. Its descriptor constants and abort cleanup remain useful inputs for
a rewrite against the corrected two-level reset-built geometry.

The payload requires that PTE's full 64-bit value to be zero. The earlier
prototype incorrectly copied the DMA `0x401b` conversion, which selects MAIR
AttrIdx5 Normal write-back (`low=0x10800457`). The AOP wrapper's live PMP
mapping uses AttrIdx1 Device-nGnRE instead. The corrected 4 KiB descriptor for
PA `0x210800000` is therefore `low=0x10800447`,
`high=0x00600002`.

Before installing it, the payload now also requires:

- exact runtime pool base `0x01014000`, page count `1..12`, exclusive end no
  later than the PMP SRAM end `0x01020000`, and no arithmetic wrap;
- allocator used-page count at metadata `+8` in `1..total`, with aligned,
  pairwise-distinct root/L2/L3 pages wholly inside that allocated subset;
- exact table-descriptor shape (`low & 0xfff == 3`, high word zero); and
- the saved CPSR/PC contract used by phase 2.

After installing the descriptor, the payload reads back both 32-bit words and
requires the exact Device PTE before it can issue the foreign load. A mismatch
branches through the same clear/TLBI/readback teardown and records `0xec`.
The verified path uses the firmware's exact TLBI operation
(`mcr p15,0,<VA>,c8,c6,1`) with DSB/ISB, reads only
`*(uint32_t *)(0x0101e000 + 8)`, zeros the PTE, invalidates again, and verifies
the PTE is zero. Only after teardown does it require the observed identity to
equal `0x10e00000`; a mismatch can never report completion. The post hook
restores saved context `+4` before constructing the mapping. It preserves
R4-R11 and the restored stack. An unmap failure stops in-place rather than
returning with a foreign mapping.

Exact offline payload:

- size `0x540` / 1,344 bytes;
- SHA-256
  `fd748d406037eeb38ad7110846cfa2ae0151e0bd561c6d7de4a46935c234b98a`.

Build and verify:

```sh
scripts/kpp/a10-pmp-mmio-read-build.sh
```

This payload is **not embedded in the signed app and has no live mode**. The
signed-bundle verifier builds it, pins the exact hash, and then requires zero
occurrences of the complete payload in the Mach-O.

Ghidra and exact disassembly show that VBAR is `0x010004e0`; its data-abort
slot at `0x010004f0` is the original word `0xeafffffe` (self-loop). The offline
payload now includes an ARM-state, stackless data-abort trampoline at
`0x01012b20`. The exact AP-side vector patch is `0xea00498a`. Before the first
PTE write, the hook publishes the bounded PTE pointer and armed magic so even
an install/readback abort can clear a zero or partial descriptor. When and only
when that exact cleanup state is armed, the trampoline records
SPSR/DFSR/DFAR/LR, clears both descriptor words, invalidates the VA, verifies
zero readback, and then requires all of:

- interrupted Thumb System mode;
- `LR_abt == 0x01012a26`, the one foreign `ldr.w` plus eight; and
- `DFAR == 0x0101e008`.

Only that precise case returns with `subs pc,lr,#0` to the explicit
post-load label and reports status `0x14` (abort recovered). Any unexpected
abort remains fail-stop like Apple's original vector, but an armed mapping is
torn down first. The verifier derives the branch word from symbols and proves
byte-exact rollback of payload, seed, and data-abort vector.

Phase 3 still remains offline until phase 2 passes and live inventory confirms
the exact table/vector state plus AP write visibility. The trampoline removes
the known software cleanup blocker; it does not prove that the foreign bus
transaction is permitted or that the hardware reports a precise abort.

## Reset-entry envelope and retained canvas discovery

The AP-side endpoint is also built offline:

- source: `scripts/kpp/a10-reset-entry.S`;
- size `0x400`, config at `+0x300`, receipt at `+0x380`;
- SHA-256
  `a6ba19ad3cf107659844ba98c06464d0e9222b7d0d797ed8abcb02c098fba57f`.

It is position-independent, uses no inherited stack, masks DAIF, accepts only
EL1 with SCTLR M/C/I already clear, validates a checksummed retained-canvas
contract, writes only its private receipt, and either parks or branches to a
bounded m1n1 entry with a private SP_EL1.

The exact tethered-tested D101 m1n1 body is now pinned and packed offline:

- 1,294,336 bytes, SHA-256
  `47c5d61443f5a2167dd437d50625f91f8f2b315de76d6443a1fd459a98323de8`;
- source commit `00cd20ea0343b66e77e1e5310f35fff49ce14aaa`, published tag
  `nightly-20261129-f7dfed5c300f`;
- flat entry at body `+0x800`, pinned first instruction `mov x19,x0`;
- exact 18A8395 stock D101AP DeviceTree extracted and pinned at SHA-256
  `01d055d7d9abb68d66cc524e1f87cb630e4932e170c39bd521588bfe6520d556`.

`scripts/kpp/a10-d101-warm-stage-build.sh` emits a verified 12 MiB
proxy-only canvas and manifest. That artifact is deliberately marked
`flight_ready=false`: the stock DeviceTree and synthetic PA/video values must
be replaced by the live iBoot-patched ADT and mode-18 measurements. The unsafe
caller-controlled `--measured-layout` override is now rejected. Both packer
and independent verifier parse and require D101AP/T8010 ADT identity, but all
outputs remain offline-only until a hashed receipt binds live ADT ECID, build,
`kern.boottime`, mode-18 log, and exact layout values. No current CLI flag can
produce a flight-ready manifest.

Signed lab mode 18 inventories every live iBoot handoff carveout read-only,
including unknown IDs. It maps one 16 KiB handoff page, bounds-checks the
header/map/entry count, and performs no handoff or MMIO write. Its result will
select candidate retained canvas/stack/boot-args ranges before any reset-entry
pack is made for the phone.

## Live ladder when the phone is unlocked

Use the host runner; do not jump directly to phase 2:

```sh
scripts/kpp/run-a10-aop-trigon.sh handoff-inventory
scripts/kpp/run-a10-aop-trigon.sh pmp-inventory
A10_AOP_LIVE_WRITES=YES scripts/kpp/run-a10-aop-trigon.sh pmp-arm
# lock the phone and allow a real deep sleep, then wake/unlock it
scripts/kpp/run-a10-aop-trigon.sh pmp-check
A10_AOP_LIVE_WRITES=YES scripts/kpp/run-a10-aop-trigon.sh pmp-rollback

A10_AOP_LIVE_WRITES=YES scripts/kpp/run-a10-aop-trigon.sh pmp-post-arm
# repeat the same deep-sleep/wake cycle
scripts/kpp/run-a10-aop-trigon.sh pmp-post-check
A10_AOP_LIVE_WRITES=YES scripts/kpp/run-a10-aop-trigon.sh pmp-post-rollback
```

Any result other than the documented pristine/armed states is a stop. A fatal
rollback result writes the host `REBOOT-REQUIRED.txt` and the app's boot-bound
Documents latch; do not kill or relaunch the app until a known-good reboot.
The clear command also deletes stale phase-1 proofs because they cannot be
reused on a new boot.

## Probability update

These are engineering estimates, not measured success rates:

- phase-1 retained dispatch and cache visibility: **65–80%**;
- restored-context sentinel, conditional on phase 1: **80–90%**;
- harmless PMP→AOP identity read, conditional on phase 2: **55–70%**;
- PMP reach to CPU-private debug/IORVBAR space, conditional on external MMIO:
  **25–45%**;
- end-to-end warm handoff to staged m1n1: **20–40%**.

The remaining dominant hardware unknown is bus policy by requester identity,
not the sleep/resume control flow. Phase 2 cleanly separates those questions.
Independently, phase 3 has a software safety blocker: abort-to-cleanup recovery
must be proved before the MMIO probability is allowed to become a live test.
