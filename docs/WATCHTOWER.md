# WatchTower 20H350 monitor: complete function map and list of checks

Static analysis only, 2026-11-18. No device was touched. This is the monitor
of iOS 16.7.10 (20H350) for the iPad 5 (A9, S8000/S8003); other chips and iOS
versions have their own build and must be re-checked. The names are ours.
Section 9 is the short list of what a kernel must hold true. Sections 0 and 7
compare with earlier notes of ours that are not published; they are kept
because they record corrections. The monitor binary is Apple's and is not
distributed here: extract it from your own device's firmware.

- Binary: the monitor Mach-O extracted from the device's firmware
  (SHA-256 `c463fae0…4691`), link base `0x4100000000`.
- Method: linear capstone disassembly of all of `__text`
  (`0x4100001000..0x4100006ec4`, 6,065 words), every word read; data dumps of
  `__const`/`__cstring`; the segment parser simulated against the load commands
  of the 20H350 kernelcache for iPad6,11 (`kernelcache.release.iPad6,11_12`).
- Addresses: `M:xxxx` = `0x41_0000_xxxx`. Monitor data is written `[M:13xxx]`.
- Marks: **[R]** read directly from the instructions cited. **[I]** inferred.
  **[S]** simulated offline from file data. Confidence per function:
  **F** read fully, **S** skimmed (shape recognised, not every branch traced),
  **I** inferred from context.
- Symbols for import: [`watchtower-symbols.csv`](watchtower-symbols.csv).

## 0. What changed against the earlier notes (short)

1. The "never read" half of `__text` (`M:1000..M:4000`) is about 78 % padding: the
   real code there is `M:1028..M:1a5c` (the EL3 page-table builder and the
   entry). `M:1aa0..M:3000` is zero (cold-boot stack plus padding),
   `M:3004..M:4000` is `nop`. **It contains no check on EL1 state.** [R]
2. The complete list of punitive conditions is section 4. **No new fault
   code and no new compared register exists.** New facts are about *how* some
   rejects return and about fatal hangs (section 4.2, 4.3).
3. The digest is **BLAKE2b-256, unkeyed**, not SHA-256. [R]
4. The injected fault is an **SError-class syndrome delivered to the
   "current EL, SP0, SError" slot** (`VBAR+0x180`), not a synchronous abort. [R]
5. A **content-digest mismatch returns to `VBAR+0x184`, not `+0x180`, with
   FP fully enabled and the trap disarmed.** [R]
6. The value EL1 writes in the handshake (`x0`) is never looked at. [R]

## 1. Function table (tiles `__text` with no gaps)

Callers are `bl` sites unless marked (b) = tail branch, (ft) = fall-through,
(vec) = vector, (lit) = via literal.

| Start | End | Name | Purpose | Callers | Conf. |
|---|---|---|---|---|---|
| `M:1000` | `M:1028` | *data* `wt_link_bounds` | 5 quad literals: image end `0x4100014000`, text start `0x4100000000`, text end `0x4100007170`, data start `0x4100008000`, data end `0x4100013468` | read at `M:10d0 M:11cc M:11d8 M:125c M:1268 M:12e0 M:5bf4` | F |
| `M:1028` | `M:1088` | `wt_pt_alloc_page` | Bump-allocates one zeroed 16 KiB page for EL3 tables from `[roundup([M:13208]) + [M:8000]]`, limit `[M:13210]`; returns 0 when full | `M:1440 M:1580` | F |
| `M:1088` | `M:1090` | `wt_read64` | `return *x0` | `M:142c M:149c M:1570 M:159c M:179c M:17bc M:17f0` | F |
| `M:1090` | `M:1098` | `wt_write64` | `*x0 = x1` | `M:1458 M:153c M:1594 M:1804` | F |
| `M:1098` | `M:1178` | `wt_el3_map_self` | Builds the monitor's own EL3 mappings: identity, alias at `0x4000000000`, alias at link base `0x4100000000`. Uses boot-struct `+0x10` (physical base) and `+0x18` (size) | `M:18f8` | F |
| `M:1178` | `M:1388` | `wt_el3_map_image_at` | Maps the monitor region at one virtual base: all read-only no-exec, then text read-only exec, data read-write no-exec, the rest read-write no-exec. Hangs on any inconsistency | `M:10f4 M:1114 M:1130`(b) | F |
| `M:1388` | `M:161c` | `wt_pt_map_recursive` | Recursive table writer (level, target level, table, VA, PA, attributes, count, split flag). Allocates tables, splits blocks | `M:1490 M:14c0 M:15c0 M:1688 M:16dc M:1720 M:1784` | F (split branch: medium) |
| `M:161c` | `M:1744` | `wt_pt_map_range` | Maps a range with 16 KiB pages at the unaligned ends and 32 MiB blocks in the middle | `M:11b8 M:1248 M:12cc M:1368 M:5bdc` | F |
| `M:1744` | `M:1834` | `wt_pt_alias_l2` | Copies level-2 entries from one virtual base to another (used when the monitor region is 32 MiB aligned) | `M:114c M:1174`(b) | F |
| `M:1834` | `M:1844` | *padding/data* | 12 zero bytes, then word `0x00003830` (unreferenced) | - | F |
| `M:1844` | `M:1848` | `wt_warm_entry` | `mov x0, xzr`, falls into the entry. Target of the reset trampoline | trampoline at image base (lit `M:1a68`) | F |
| `M:1848` | `M:1a60` | `wt_el3_entry` | Cold (x0 ≠ 0) and warm (x0 = 0) entry; EL3 setup; calls primary or secondary init; `eret` to `[M:13028]` at EL1. `M:19a8` is the continuation at the link address. `M:1a5c` = `b .` | Mach-O entry point; `M:1844`(ft) | F |
| `M:1a60` | `M:1a70` | *template* `wt_reset_trampoline` | `ldr x1, [pc,#8]; br x1; .quad` — copied to the image base at cold boot | copied at `M:18e8` | F |
| `M:1a70` | `M:1a98` | *literal pool* | `TCR_EL3 = 0x1a511`, `MAIR_EL3 = 0xf44f04bb44ff`, `VBAR_EL3 = 0x4100004000`, stack base `0x4100010000`, continuation `0x41000019a8` | `M:1900 M:1908 M:1910 M:1930 M:19a0` | F |
| `M:1a98` | `M:1aa0` | *padding* | 2 × `nop` | - | F |
| `M:1aa0` | `M:2aa0` | *data* `wt_cold_stack` | 4 KiB cold-boot stack inside `__text` (top `M:2a90`), zero in the file | `M:1890` | F |
| `M:2aa0` | `M:3000` | *padding* | zero | - | F |
| `M:3000` | `M:3004` | *data* | word `0x00003830` (unreferenced) | - | F |
| `M:3004` | `M:4000` | *padding* | `nop` | - | F |
| `M:4000` | `M:4400` | `wt_vec_cur_*` | 8 vector slots for exceptions taken from EL3 itself: each is `b .` (hang) then `nop` | (vec) | F |
| `M:4400` | `M:4458` | `wt_vec_lower64_sync` | Saves x0–x17, x29, x30; calls the dispatcher; restores; `eret` | (vec) | F |
| `M:4458` | `M:4480` | *padding* | `nop` | - | F |
| `M:4480` | `M:44ac` | `wt_vec_lower64_irq` | Arms the next handshake (section 5.3); `eret` to the interrupted context | (vec) | F |
| `M:44ac` | `M:4500` | *padding* | `nop` | - | F |
| `M:4500` | `M:4784` | `wt_vec_lower64_fiq`, `_serror`, `wt_vec_lower32_*` | 6 slots, each `b .` then `nop` | (vec) | F |
| `M:4784` | `M:4934` | `blake2b_init_key` | (ctx, outlen, key, keylen). Always called with outlen 0x20, no key | `M:66c8 M:6814`(b) | F |
| `M:4934` | `M:49c0` | `blake2b_update` | (ctx, data, len) | `M:5df8` | F |
| `M:49c0` | `M:4d88` | `blake2b_compress` | (ctx, is_last). 12 rounds, standard IV and sigma | `M:48c4 M:495c M:4de0 M:4f9c M:5008 M:50a4` | F (constants, rotations, sigma checked; not executed) |
| `M:4d88` | `M:4e2c` | `blake2b_final` | (ctx, out) | `M:6750` | F |
| `M:4e2c` | `M:5164` | `blake2b_oneshot` | (out, outlen, key, keylen, in, inlen) | `M:5b08` | F |
| `M:5164` | `M:5a68` | `wt_parse_kernel_macho_policy` | Reads the kernel's Mach-O load commands; builds the hash list, the policy list and the two policy maps | `M:5c84` | F (one loop not understood, section 8) |
| `M:5a68` | `M:5b54` | `wt_build_reference_digests` | One 32-byte digest per 4 KiB piece of every hash-list segment | `M:65ac` | F |
| `M:5b54` | `M:5cf4` | `wt_primary_init` | Cold-boot init: sanity checks, EL3 identity map of kernel DRAM, state reset, parser, arm the trap | `M:19b0` | F |
| `M:5cf4` | `M:5d34` | `wt_secondary_init` | Warm init: arm the trap, `TPIDR_EL3 = [M:132f8]` | `M:19b8` | F |
| `M:5d34` | `M:64a8` | `wt_exception_dispatch` | Everything EL1 can reach: handshake work schedule, walker, register compare, `smc` | `M:4428` | F |
| `M:64a8` | `M:6520` | `wt_inject_el1_fault` | (code, far). Section 4.2 | `M:6314 M:67bc`, (b) `M:62d8 M:62f0 M:6440` | F |
| `M:6520` | `M:672c` | `wt_lockdown` | `smc 0x801` body | `M:6478` | F |
| `M:672c` | `M:67d0` | `wt_content_finalize_compare` | Finalises the digest of the current piece and compares it | `M:631c` | F |
| `M:67d0` | `M:684c` | `wt_content_advance` | Moves the content cursor to the next piece / segment; restarts the digest | `M:6320` | F |
| `M:684c` | `M:6860` | *padding* | zero | - | F |
| `M:6860` | `M:6870` | `bcopy` | swaps x0/x1, falls into `memmove` | none | S |
| `M:6870` | `M:6a08` | `memmove` | overlap-safe copy | `M:18ac M:18c4` | S |
| `M:6a08` | `M:6a10` | *padding* | zero | - | F |
| `M:6a10` | `M:6a80` | `bzero` | uses `dc zva` | none | S |
| `M:6a80` | `M:6b1c` | `memset` | | `M:5778 M:57b8` | S |
| `M:6b1c` | `M:6b30` | *padding/data* | 4 zero bytes, 16-byte index vector `00..0f` | lit `M:6b6c` | F |
| `M:6b30` | `M:6bc4` | `memcmp` | vector compare | none | S |
| `M:6bc4` | `M:6c0c` | `wt_memcmp_ct` | data-independent byte compare; non-zero if different | `M:6780` | F |
| `M:6c0c` | `M:6c34` | `wt_bcmp_ct_unused` | unreferenced fragment (loads both bytes from x0) | none | S |
| `M:6c34` | `M:6c40` | *padding* | zero | - | F |
| `M:6c40` | `M:6c60` | `memset_pattern4` | | none | S |
| `M:6c60` | `M:6c80` | `memset_pattern8` | | none | S |
| `M:6c80` | `M:6d4c` | `memset_pattern16` | shared body from `M:6c94` | none | S |
| `M:6d4c` | `M:6d88` | `strncmp` | | `M:5264 M:527c M:5294 M:52ac M:52c4 M:52dc M:52f4 M:530c` | F |
| `M:6d88` | `M:6dc0` | *padding/data* | zero, 16-byte index vector, 16 zero bytes | `M:6ddc M:6e70` | F |
| `M:6dc0` | `M:6e60` | `strnlen` | | none | S |
| `M:6e60` | `M:6ec4` | `strlen` | | (b) `M:6dc4` | S |

Counts: 40 functions (the 16 vector slots counted as 3: the two live handlers
plus the 14 `b .` slots as one). 29 read fully, 11 skimmed (all C-library
helpers, 9 of them unreferenced). No function was left unread.

## 2. Call graph

```
Mach-O entry / reset trampoline at image base
  wt_warm_entry (M:1844, x0 = 0)  ─falls into─┐
  wt_el3_entry  (M:1848) <────────────────────┘
    [cold only] memmove ×2            copy boot struct (0x60) and boot_args (0x170)
    [cold only] wt_el3_map_self
        wt_el3_map_image_at ×1..3
            wt_pt_map_range ×4
                wt_pt_map_recursive (recursive)
                    wt_pt_alloc_page, wt_read64, wt_write64
        wt_pt_alias_l2 ×2             (only when base and size are 32 MiB aligned)
            wt_pt_map_recursive, wt_read64, wt_write64
    [cold]  wt_primary_init
        wt_pt_map_range               EL3 identity map of [physBase, physBase+memSize)
        wt_parse_kernel_macho_policy
            strncmp ×8, memset ×2
    [warm]  wt_secondary_init
    eret -> [M:13028] at EL1

EL3 vector, lower EL AArch64 synchronous (M:4400)
  wt_exception_dispatch
    blake2b_update -> blake2b_compress              (content step, hashing)
    wt_content_finalize_compare                     (content step, compare)
        blake2b_final -> blake2b_compress
        wt_memcmp_ct
        wt_inject_el1_fault                         (code 1, FAR = piece VA)
    wt_content_advance -> blake2b_init_key (tail)
    wt_inject_el1_fault                             (codes 1,2,3,5,7,8)
    wt_lockdown                                     (smc 0x801)
        wt_build_reference_digests -> blake2b_oneshot -> blake2b_compress
        blake2b_init_key

EL3 vector, lower EL AArch64 IRQ (M:4480)           no calls
All other 14 vectors                                b .
```

## 3. Data layout

Every location the code reads or writes. "cold" = primary init, "LD" =
lockdown, "trap" = handshake, "IRQ" = EL3 interrupt entry. All [R] unless
marked.

### In `__text`

| Address | Size | Meaning | Written |
|---|---|---|---|
| image base `0x4100000000` | 16 | reset trampoline (over the Mach-O header) | cold, `M:18e8..M:18f4` |
| `M:1a68` | 8 | trampoline target = runtime address of `M:1844` | cold, `M:18d0` |
| `M:1aa0..M:2aa0` | 0x1000 | cold-boot stack; `[M:2a90]` holds x0 | cold |

### `__common` (`M:8000`, size `0xb1f8`)

| Address | Size | Meaning | Written |
|---|---|---|---|
| `M:8000` | 8 | bytes handed out by `wt_pt_alloc_page` | cold |
| `M:c000` | 0x4000 | EL3 root translation table | cold |
| `M:10000` | 3 × 0x1000 | EL3 stack per core (`MPIDR_EL1 & 0xff`), top at `+0xff0` | every entry / trap |
| `M:13000` | 0x60 | copy of the monitor boot structure (below) | cold, `M:18ac` |
| `M:13060` | 0x170 | copy of the kernel boot arguments. Only `+8` virtBase, `+0x10` physBase, `+0x18` memSize are ever read (`M:5c40 M:5b98 M:5fdc M:5fec`) | cold, `M:18c4` |
| `M:131d0` | 8 | virtBase | cold, `M:5c54` |
| `M:131d8` | 8 | physBase | cold, `M:5c44` |
| `M:131e0` | 8 | boot struct `+0x40` (never read) | cold, `M:5c70` |
| `M:131e8` | 8 | boot struct `+0x38` | cold, `M:5c60` |
| `M:131f0` | 8 | boot struct `+0x48` | cold, `M:5c7c` |

Boot structure fields (`[M:13000+n]`):

| Offset | Use | Mark |
|---|---|---|
| `+0x00` | must be 3 or 4, else hang (`M:5b78..M:5b84`, `M:5bc0`) | [R]; "version" [I] |
| `+0x08` | monitor virtual base; used for the heap size (`M:5c14`, `M:5c64`) | [R]; meaning [I] |
| `+0x10` | monitor physical base | [R] |
| `+0x18` | monitor region size | [R] |
| `+0x20` | pointer to the kernel boot arguments; handed to the kernel in x0 on cold boot (`M:19dc`) | [R] |
| `+0x28` | EL1 entry address. `eret` target of every cold and warm entry. Overwritten by `smc 0x800` | [R] |
| `+0x38`, `+0x48` | kernel Mach-O header = `physBase + [+0x38] + [+0x48]` (`M:51ac..M:51cc`) | [R]; meaning of each [I] |
| `+0x30`, `+0x40`, `+0x50`, `+0x58` | copied, never used | [R] |

### `__bss` (`M:13200`, size `0x268`)

| Address | Size | Meaning | Written |
|---|---|---|---|
| `M:13200` | 1 | "aliases are relative to the link base" flag, = 1 | cold |
| `M:13208` | 8 | table pool base (physical, image end) | cold |
| `M:13210` | 8 | monitor region end (physical) | cold |
| `M:13218` | 8 | monitor physical base | cold |
| `M:13220` | 8 | heap cursor | cold, LD |
| `M:13228` | 8 | heap bytes left | cold, LD |
| `M:13230` | 8 | hash list head (parser working copy) | cold |
| `M:13238` | 8 | policy list head (working copy) | cold |
| `M:13240` | 8 | pointer to the 16 KiB policy map (2 bits per page) | cold |
| `M:13248` | 8 | pointer to the 32 MiB policy map (2 bits per block) | cold |
| `M:13250` | 8 | image span base (rounded down to 32 MiB) | cold |
| `M:13258` | 8 | image span size (rounded up to 32 MiB) | cold |
| `M:13260` | 1 | enable byte. Set to 1 at `M:5b6c`; **no other store in the binary** | cold |
| `M:13268` | 1 | duty-cycle byte, = 1 (`M:5b70`); no other store | cold |
| `M:13269` | 1 | locked-down flag | cold (0), LD (1) |
| `M:13270` | 8 | heap start (written `M:5c08`, never read) | cold |
| `M:13278` | 8 | global lock (`ldaxr/stlxr`) | cold, trap, smc |
| `M:13280` | 8 | trap counter (only bit 2 is tested) | cold (0), trap |
| `M:13288` | 8 | work counter (only bit 0 is tested) | cold (0), trap |
| `M:13290` | 8 | sticky "violated" flag | cold (0), every reject (1) |
| `M:13298` | 8 | hash list head | cold |
| `M:132a0` | 8 | policy list head | cold |
| `M:132a8` | 8 | 16 KiB policy map | cold |
| `M:132b0` | 8 | 32 MiB policy map | cold |
| `M:132b8` | 8 | image span base | cold |
| `M:132c0` | 8 | image span size | cold |
| `M:132d0` | 8 | leaf mask for the current entry | LD (0), trap |
| `M:132d8` | 8 | leaf expected value | LD (0), trap |
| `M:132e0` | 8 | last entry read (written, never read) | LD, trap |
| `M:132e8` | 8 | saved `SCTLR_EL1` low 32 bits | LD |
| `M:132f0` | 8 | saved `TCR_EL1` | LD |
| `M:132f8` | 8 | saved `TTBR1_EL1` (raw) | LD |
| `M:13300` | 8 | saved `VBAR_EL1` | LD |
| `M:13308` | 8 | walker cursor VA | LD, trap |
| `M:13310` | 1 | walker start level | LD |
| `M:13312` | 2 | entries in the root table | LD |
| `M:13318` | 8 | walker start VA | LD |
| `M:13320 + 8·L` | 4 × 8 | table address per level | LD, trap |
| `M:13340 + 2·L` | 4 × 2 | index per level | LD, trap |
| `M:13348` | 1 | current level | LD, trap |
| `M:13350` | 4 | "entry pending" flag | LD (0), trap |
| `M:13358` | 0xe0 | BLAKE2b context (buffer 0x80, h `+0x80`, counter `+0xc0`, fill `+0xd0`, outlen `+0xd8`) | LD, trap |
| `M:13438` | 8 | current hash-list node | LD, trap |
| `M:13440` | 8 | bytes left in the current segment | LD, trap |
| `M:13448` | 8 | bytes left in the current piece | LD, trap |
| `M:13450` | 8 | physical address of the current piece | LD, trap |
| `M:13458` | 8 | physical address of the next byte to hash | LD, trap |
| `M:13460` | 4 | "piece hashed, compare next" flag | LD, trap |

Heap (after the EL3 tables, up to the end of the monitor region): 0x20-byte
list nodes `{next, addr, size, policy-or-digest-pointer}`, the two policy
maps (cold), and the digest arrays (LD; 9,624 × 32 bytes for this kernel [S]).

### `__const`, `__cstring`

| Address | Content |
|---|---|
| `M:6ed0..M:6f08` | BLAKE2b IV words 1..7 (word 0 is built inline with the parameter block) |
| `M:6f10..M:6fd0` | BLAKE2b sigma, 12 × 16 bytes; equal to the standard table [R, compared] |
| `M:6fd0` | `{~0, 0}`: initial span minimum and size |
| `M:6fe0..` | `__TEXT_EXEC`, `__PLK_TEXT_EXEC`, `__TEXT`, `__PRELINK_TEXT`, `__DATA_CONST`, `__PLK_DATA_CONST`, `__DATA`, `__PRELINK_DATA` |

### Per core versus global

Per core: `SCR_EL3`, `CPTR_EL3`, `TPIDR_EL3`, `CPACR_EL1`, the EL3 stack.
Everything else above is global and shared by all cores. [R]

## 4. The complete list of checks

### 4.1 Conditions that inject a fault into EL1

All reached only from `wt_exception_dispatch`. "Known" cites
`watchtower-longrun-rejection-20261118.md` (LR) section 3 unless noted.

| # | Code | FAR_EL1 | Condition | Site | When | Status |
|---|---|---|---|---|---|---|
| 1 | 1 | 0 | sticky flag `[M:13290] != 0` | `M:5d54..M:5d5c` → `M:62dc` | every handshake, before the lock | known (LR) |
| 2 | 1 | kernel VA of the piece | BLAKE2b-256 of the 4 KiB piece ≠ lockdown digest | `M:6780..M:6784` → `M:6798..M:67bc` | content step with `[M:13460] != 0` | known (LR); return state **NEW**, section 4.2 |
| 3 | 2 | 0 | `ESR_EL3[31:0]` is neither `0x62340400` nor `0x5e000011` | `M:5d4c`, `M:62b4..M:62c0` → `M:62c4` | any lower-EL synchronous exception | known (LR) |
| 4 | 2 | 0 | `smc #0x11` with x0 (64-bit) not `0x800`, `0x801`, `0x802` | `M:63d0..M:63e4` → `M:62c4` | on the `smc` | known (LR) |
| 5 | 3 | 0 | handshake while `[M:13269]` bit 0 is clear | `M:5d80..M:5d84` → `M:630c` | handshake, after the lock | known (LR) |
| 6 | 4 | 0 | `smc 0x801` while `[M:13269] == 1` | `M:6530..M:6538` → `M:653c..M:6588`, `M:6700..M:6718` | on the `smc` | known (LR) |
| 7 | 5 | 0 | `smc 0x802` | `M:63d0..M:63d4` → `M:642c` | on the `smc` | known (LR) |
| 8 | 6 | cursor VA | table address of the current level outside `[physBase, physBase+memSize)` | `M:5fe4..M:5ff8` → `M:635c` | table step, descend | known (LR, root-slot note) |
| 9 | 6 | cursor VA | address in a table descriptor being descended into outside the same window | `M:6064..M:606c` → `M:6070` | table step, descend | known |
| 10 | 6 | cursor VA | valid entry with bit 1 clear at a level other than 2 (level-1 block, or level-3 `0b01`) | `M:5ef8..M:5f04` → `M:5f08` | table step, entry check | known |
| 11 | 7 | cursor VA | level-3 page or level-2 block: `(entry & [M:132d0]) != [M:132d8]` | `M:60e8..M:60fc` → `M:63c8` | table step, entry check | known |
| 12 | 8 | 0 | `SCTLR_EL1[31:0] != [M:132e8]` | `M:5f64..M:5f74` → `M:633c` | table step with `[M:13350] == 0` | known |
| 13 | 8 | 1 | `TCR_EL1 != [M:132f0]` (64-bit) | `M:5f78..M:5f88` → `M:6344` | same | known |
| 14 | 8 | 2 | `TTBR1_EL1 != TPIDR_EL3` | `M:5f8c..M:5f98` → `M:6330` | same | known |
| 15 | 8 | 2 | `TTBR1_EL1 != [M:132f8]` | `M:5fa0..M:5fa8` → `M:6330` | same | known |
| 16 | 8 | 3 | `VBAR_EL1 != [M:13300]` | `M:5fac..M:5fbc` → `M:6350` | same | known |

There is no other path to `wt_inject_el1_fault` or to its three inline copies
(`M:5f08`, `M:6070`, `M:635c`) and its copy in lockdown (`M:653c`). [R: all
writers of `ESR_EL1` are `M:5f48 M:60ac M:639c M:64e0 M:6570`]

Leaf policy for check 11 (`M:5e54..M:5ef4`, `M:61f4..M:6280`) [R]:

| Where the cursor is | Mask `[M:132d0]` | Expected `[M:132d8]` |
|---|---|---|
| outside the image span, or map value 0 | `1<<54` | `1<<54` (UXN set) |
| map value 1 (`__TEXT`, `__PRELINK_TEXT`, `__DATA_CONST`, `__PLK_DATA_CONST`, `__DATA`, `__PRELINK_DATA`) | `0x004ffffffffff000` | `((VA − virtBase + physBase) & entry mask) \| 1<<54` |
| map value 2 (`__TEXT_EXEC`, `__PLK_TEXT_EXEC`) | `0x000ffffffffff0c0` | `((VA − virtBase + physBase) & entry mask) \| 0x80` (AP = read-only, no EL0) |
| map value 3 | unchanged from the previous entry checked | unchanged |

Invalid entries are skipped everywhere, including inside the image
(`M:5ef8`). Level-3 entries use the 16 KiB map, level-2 blocks the 32 MiB map
(`M:5e98..M:5eb0`). For this kernelcache no page has value 3 [S].

### 4.2 What an injected fault looks like at EL1 (`M:64a8..M:651c`) [R]

- `SPSR_EL1 = SPSR_EL3[31:0]`, `ELR_EL1 = ELR_EL3` (the trapping `msr`, or the
  instruction after the `smc`).
- `SPSR_EL3 |= 0xc0`: IRQ and FIQ masked. **The mode field is not changed**,
  so the handler runs on whichever stack pointer the kernel had selected.
- `CPTR_EL3 = 0x80000000`, `CPACR_EL1 = 0x100000`.
- `ESR_EL1 = 0xbf575400 | code`: exception class `0x2f` (SError),
  implementation-defined syndrome, bytes `'W' 'T' code`.
- `ELR_EL3 = base + 0x180`, where base = saved `[M:13300]` if locked down,
  else the live `VBAR_EL1`. `+0x180` is the **"current EL with SP0, SError"**
  slot.
- `FAR_EL1` = second argument. `[M:13290] = 1`.
- `SCR_EL3` is not touched.

**NEW, check 2 only:** `wt_content_finalize_compare` returns into the normal
flow, which continues to the *accept* epilogue (`M:631c..M:632c` →
`M:619c..M:61d8`). So after a digest mismatch: `ELR_EL3 = base + 0x184`,
`CPACR_EL1 = 0x300000`, `CPTR_EL3 = 0`, `SCR_EL3 = 0x6b3`. The fault enters
the kernel one instruction *after* the vector slot's first instruction, with
FP enabled and the trap disarmed. The sticky flag is set, so the next
handshake is check 1 and lands at `+0x180`. A capture stub that wants the
reason of a content reject must be valid at `+0x184`.

[I] The codes match the reason list in public XNU (`sleh.c`, WatchTower
SError: 1 integrity fail, 2 bad syscall, 3 not locked, 4 already locked,
5 software request, 6 invalid table entry, 7 mapping violation, 8 register
violation with FAR = register index). Recalled, not re-checked here.

### 4.3 Conditions that hang a core in EL3 (`b .`) — all NEW as a list

| Site | Condition | Reachable by a tenant? |
|---|---|---|
| `M:4000..M:4380` | any exception taken from EL3 itself (abort while hashing or walking, SError: unmasked at `M:1954`) | only through a hardware fault; every address the monitor dereferences is inside the mapped window (checks 8, 9) or fixed at boot |
| `M:4500`, `M:4580`, `M:4600..M:4780` | lower-EL FIQ, SError, or any AArch32 exception routed to EL3 | no: `SCR_EL3` never sets FIQ or EA routing (values `0x631`, `0x431`, `0x6b3`) |
| `M:1928` | `MPIDR_EL1 & 0xff >= 3` at any entry | no (2 cores) |
| `M:63f8..M:6408`, `M:6464..M:6474` | `smc 0x800`/`0x801` spin until the lock is free | only if a core died holding the lock |
| `M:5bc0` | boot struct `+0` not 3 or 4 | cold boot only |
| `M:5bbc` | monitor region overlaps `[physBase, physBase+memSize)` | cold boot only |
| `M:5be4` | EL3 identity map of kernel DRAM failed | cold boot only |
| `M:5214` | kernel Mach-O magic ≠ `0xfeedfacf` | cold boot only |
| `M:56c8..M:570c` | listed segment: address or size zero or not 16 KiB aligned; two listed segments overlap; heap exhausted | cold boot only |
| `M:5760`, `M:57a0` | heap too small for a policy map | cold boot only |
| `M:5cd0` | no hashed segment or no policy segment found | cold boot only |
| `M:5b34` | heap too small for the digests | `smc 0x801`, first time only |
| `M:11c0..M:1370`, `M:178c`, `M:182c`, `M:1830` | monitor self-map inconsistencies | cold boot only |

The monitor has **no reset, panic or watchdog path**. The only outcomes are:
accept, inject (4.1), hang (4.3). [R: whole text]

### 4.4 Things that are accepted without any check [R]

- Handshake while another core holds the lock: accepted, no work
  (`M:5d70` → `M:61b4`).
- Handshake with trap-counter bit 2 set: accepted, no work (`M:5dac`).
- `smc 0x800`: stores x1 unvalidated; not gated by the lockdown flag or the
  sticky flag (`M:63e8..M:6428`).
- `smc 0x801` with enable byte ≠ 1: returns, no effect (`M:6444..M:6450`).
- The value of x0 in `msr cpacr_el1, x0`: never read. The monitor writes
  `0x300000` itself (`M:61c8`).
- While `CPTR_EL3 = 0` (from an accepted handshake until the next EL3 IRQ
  entry on that core), `CPACR_EL1` reads and writes do not trap at all.

## 5. Everything the monitor reads from, or writes to, EL1

### 5.1 System registers [R: full inventory of `mrs`/`msr`]

| Register | Read | Written |
|---|---|---|
| `ESR_EL3` | `M:5d40` (low 32 bits compared) | - |
| `ELR_EL3`, `SPSR_EL3` | on every reject; `ELR_EL3` on accept (`+4`) | reject, accept, entry |
| x0, x1 of the caller | `smc` only: x0 selector, x1 entry address | x0..x30 zeroed on entry `eret`; x0–x17, x29, x30 preserved across traps |
| `SCTLR_EL1` | `M:5f64`, `M:6604` (low 32 bits) | - |
| `TCR_EL1` | `M:5f78`, `M:6610`; `T1SZ` also sets the walk geometry (`M:662c..M:6690`) | - |
| `TTBR1_EL1` | `M:4484`, `M:5f8c`, `M:6618` (raw value, no masking) | - |
| `VBAR_EL1` | `M:5fac`, `M:6620`; live value as fault target only when not locked down (`M:6284`, `M:6500`, `M:66fc`) | - |
| `MPIDR_EL1` | `M:191c` (low 8 bits) | - |
| `CTR_EL0` | `M:195c` (warm entry: cache type decides `ic ialluis` + `tlbi alle3`) | - |
| `CPACR_EL1` | **never** | `0x100000` (arm, reject), `0x300000` (accept) |
| `ESR_EL1`, `FAR_EL1`, `ELR_EL1`, `SPSR_EL1` | - | on reject |
| `HCR_EL2` | - | `0x80000000` at every entry |
| `S3_0_C15_C13_0`, `S3_0_C15_C3_0`, `S3_0_C15_C5_0` | read-modify-write at every entry (`M:1848..M:1870`, `M:193c..M:1948`) | meaning not determined |

Never accessed: `TTBR0_EL1`, `MAIR_EL1`, `SCTLR_EL1[63:32]`, `SP_EL0`,
`SP_EL1`, `TPIDR_EL1`, `CONTEXTIDR_EL1`, any timer or counter register, any
debug register, any ID register other than `CTR_EL0`/`MPIDR_EL1`.

### 5.2 Memory

| What | When | Checked? |
|---|---|---|
| monitor boot structure, 0x60 bytes | cold | field `+0` and the overlap test only |
| kernel boot arguments, 0x170 bytes | cold | only virtBase, physBase, memSize are used |
| kernel Mach-O header and load commands at `physBase + [+0x38] + [+0x48]` | cold | magic; `LC_SEGMENT_64` name, address, size of the 8 listed names |
| bytes of the 6 hashed segments | lockdown (reference), then 128 bytes per content step | check 2 |
| every table of the `TTBR1_EL1` tree | 1 descent or 1 entry per table step | checks 8–11 |

All of these are read through an EL3 identity map of exactly
`[physBase, physBase+memSize)`, read-only (`M:5b98`, `M:5bc4..M:5be8`). [R]
[I] This is why checks 8 and 9 exist: a table outside that window is not
mapped at EL3, and reading it would hang the core at `M:4200`.

### 5.3 Exception classes and calls handled from EL1 [R]

| Entry | Handling |
|---|---|
| Synchronous, `ESR_EL3 = 0x62340400` (`msr cpacr_el1, x0`: EC 0x18, Op0 3, Op1 0, CRn 1, CRm 0, Op2 2, Rt 0, write) | handshake |
| Synchronous, `ESR_EL3 = 0x5e000011` (`smc #0x11`), x0 = `0x800` / `0x801` / `0x802` | set entry / lockdown / requested fault (code 5) |
| Synchronous, anything else (`mrs` from `CPACR_EL1`, `msr` with another register, `smc` with another immediate) | code 2 |
| IRQ (only while `SCR_EL3 = 0x6b3`) | `TPIDR_EL3 = TTBR1_EL1`, `SCR_EL3 = 0x431`, `CPACR_EL1 = 0x100000`, `CPTR_EL3 = 0x80000000`, `eret`; x0 parked in `FAR_EL3`. No check, no counter |
| FIQ, SError, AArch32 | hang slot; never routed |

`SCR_EL3` values: `0x631` after any entry (no IRQ routing, `smc` enabled),
`0x6b3` after an accepted handshake (IRQ to EL3, `smc` disabled), `0x431`
after an EL3 IRQ entry (no IRQ routing, `smc` enabled, bit 9 clear), and
`old[31:0] | 0x80` at lockdown.

## 6. Time-, count- and core-dependent behaviour [R]

- Trap counter `[M:13280]`: incremented on every handshake that gets the lock
  and is locked down. New value with bit 2 set → no work. 4 work, 4 idle.
- Work counter `[M:13288]`: even → content step, odd → table step.
- Table steps alternate through `[M:13350]`: register compare + descend, then
  one entry check. The register compare therefore runs on exactly 1 of every
  8 counted handshakes.
- Content: 32 hashing steps of 128 bytes plus 1 compare step per 4 KiB piece.
- First content sweep after lockdown: the first segment contributes one piece
  only (`M:65cc..M:65e4`), every later sweep covers it completely.
- Cursors, counters, lock, sticky flag and digests are global; a core that
  loses the lock race does no work and is accepted.
- `TPIDR_EL3` is per core: set at lockdown (calling core), at every EL3 IRQ
  entry (from the live `TTBR1_EL1`) and at warm init (from `[M:132f8]`).
- No timer, no deadline, no threshold, no "after N traps". Both counters are
  64-bit and only one bit of each is tested.
- A cold entry (x0 ≠ 0) clears lock, counters, lockdown flag and sticky flag
  and re-parses the kernel (`M:5c1c..M:5c28`). A warm entry clears nothing.
- Handshake before lockdown is check 5. [I] The original kernel's only
  `CPACR_EL1` write (`K:fffffff00718584c`) sits behind the pending-work test
  of the return-to-user path (`K:…5808..5848`), so it does not run before
  user space exists. Not traced further.

## 7. Contradictions between the existing notes, settled

| # | Claim | Settled by |
|---|---|---|
| 1 | `WATCHTOWER-MONITOR-RE.md`: the reject returns "into the current-EL synchronous vector" | Wrong slot name. `ELR_EL3 = VBAR + 0x180` (`M:6504`) is the SP0 SError slot, and `ESR_EL1 = 0xbf5754cc` is SError class (`M:64d4..M:64e0`). The `0x86000005` seen on the device was the second, real abort on the unmapped vector page |
| 2 | LR section 3: "every reject … returns to saved `VBAR + 0x180`" | True for all but the content mismatch, which returns to `+0x184` with `CPACR_EL1 = 0x300000` (`M:6328..M:632c` → `M:61b8..M:61d8`). Also "saved" only when locked down (`M:64e8..M:6500`) |
| 3 | LR section 9: hash "taken as SHA-256, not verified" | BLAKE2b, 32-byte output, no key: IV at `M:6ed0` and inline, sigma at `M:6f10`, 12 rounds (`M:4d08`), parameter word `0x01010000 ^ outlen ^ keylen<<8` (`M:47d8..M:47ec`), calls with `w1 = 0x20, x2 = x3 = 0` (`M:5af8..M:5b00`, `M:66bc..M:66c4`, `M:6808..M:6810`) |
| 4 | LR section 5 and root-slot note: map value 3 means "mixed 32 MiB block" | Value 3 only arises when a value-1 and a value-2 segment share a 16 KiB page (`M:57f8..M:5814` ORs the values). A 32 MiB block the builder considers non-uniform gets value **2** (`M:5a1c`). Behaviour of 3 ("keep previous mask") is confirmed (`M:5ee0`) |
| 5 | `watchtower-core-restart`: the register compare "runs only when the table walk restarts" | It runs on every table step that finds `[M:13350] == 0` (`M:5e28..M:5e2c` → `M:5f64`), i.e. before every descent: 1 in 8 counted handshakes. LR section 1 is right |
| 6 | `WATCHTOWER-MONITOR-RE.md`: "suppress every Linux CPACR read/write" / handshake impractical | Superseded (already corrected in that file and confirmed on the device). Precisely: a read or a write with another register is code 2 only while `CPTR_EL3 = 0x80000000`; after an accepted handshake and until the next EL3 IRQ entry nothing traps (`M:61c4`, `M:44a0`) |
| 7 | `WATCHTOWER-MONITOR-RE.md`: table descriptors must stay "in the allowed kernel physical window" versus root-slot note: all XNU DRAM | Root-slot note is right: bounds are boot-args physBase and physBase+memSize (`M:5fd4..M:5ff8`), the same range the monitor maps for itself (`M:5b98`, `M:5bdc`) |
| 8 | `watchtower-core-restart`, open item 7: can the enable byte `[M:13260]` be 0? | The only store to it in the binary is `strb 1` at `M:5b6c`. The "disabled" branches (`M:5cd4`, `M:5d20`, `M:6450`) are dead in this build |
| 9 | LR section 9: both negative controls rejected "on exactly the second cycle", chance "about 1 in 9" | Not settled. From the schedule the chance is 1 in 8 per run. Nothing in the code makes the second handshake special |
| 10 | Task brief: "about half of the code (`M:1000..M:4000`) has never been read" | It is about 650 instructions of code (EL3 table builder, entry), the rest padding; no EL1 check in it (section 0) |

No contradiction was found in: the syndrome values, the `smc` table, the four
compared registers, the window bounds, the duty cycle, the piece size, the
walk start (`0xffffff8000000000`, 8 root entries), the `SCR_EL3` write sites.

## 8. Not fully understood

1. **32 MiB map builder, `M:588c..M:5a64`.** [R] For block *i* it compares 32
   quadwords at `M:13240 + i·0x100` — monitor `.bss`, not the 16 KiB map
   (`x12 = M:13240 + 0x70` is taken *before* `x13/x14` are loaded at
   `M:58a0`). All equal → value = first page's value of that block
   (`M:5a5c`); else value 2. [I] This looks like a source defect (address of
   the pointer used instead of the pointer). [I/S] Effect on this kernel:
   block 0 always gets 2; block 1 gets its first page's value if `.bss` from
   `M:13340` is still zero at cold init. It only matters for a level-2
   *block* inside the image span; XNU's own mappings decide that, not the
   tenant. Not verified on the device.
2. **Span computation, `M:535c..M:5380` and copies.** [R] The minimum is
   lowered without re-extending the size. [S] Harmless for this kernelcache:
   `__PRELINK_DATA` comes late in load order and restores the full span
   (`0xfffffff004000000 + 0x4000000` unslid, 2 blocks).
3. **Boot structure fields `+0x08`, `+0x38`, `+0x40`, `+0x48`:** use read,
   meaning inferred.
4. **`S3_0_C15_C3_0`, `C5_0`, `C13_0`:** chip configuration registers; bits
   set are in the core-restart note; meaning unknown.
5. **`wt_pt_map_recursive` split branch (`M:145c..M:1494`)**: read, not traced
   with values. It only builds the monitor's own tables.
6. **C-library tail (`M:6860..M:6ec4`)**: identified by shape; 9 of the 12 are
   unreferenced.
7. **Word `0x00003830`** at `M:1840` and `M:3000`: unreferenced.
8. BLAKE2b was verified by constants and structure, not by running it
   against a known digest.

## 9. What a tenant kernel must hold true

Derived only from section 4. "Handshake" = the trapped
`msr cpacr_el1, x0`.

Registers, at every handshake (a compare can run on any of them):
- [ ] `SCTLR_EL1[31:0]` equals the value at lockdown.
- [ ] `TCR_EL1` (all 64 bits) equals the value at lockdown.
- [ ] `TTBR1_EL1` (raw, all bits) equals the value at lockdown.
- [ ] `TTBR1_EL1` is the same at every interrupt taken while
      `SCR_EL3 = 0x6b3` as at the following handshake (it is copied to
      `TPIDR_EL3` there).
- [ ] `VBAR_EL1` equals the value at lockdown.

Instructions:
- [ ] While the trap is armed, the only `CPACR_EL1` access is the exact word
      `0xd5181040`. No read, no other source register.
- [ ] No `smc` other than `smc #0x11` with x0 = `0x800`. Never `0x801` again,
      never `0x802`.
- [ ] No handshake on a monitor that was cold-entered and not locked down.

Memory content:
- [ ] Every byte of `__TEXT`, `__DATA_CONST`, `__TEXT_EXEC`, `__PRELINK_TEXT`,
      `__PLK_TEXT_EXEC`, `__PLK_DATA_CONST` (physical pages
      `vmaddr − virtBase + physBase`) is as it was at lockdown.

`TTBR1_EL1` tree, all 8 root entries:
- [ ] Every table (root included) lies in `[physBase, physBase + memSize)`.
- [ ] No level-1 block. No level-3 entry with low bits `0b01`.
- [ ] Every valid leaf outside the image span has bit 54 (UXN) set.
- [ ] Every valid leaf of the 8 listed segments keeps its original output
      address (bits 51:12); the two `*_TEXT_EXEC` segments also keep AP =
      `0b10`, the other six keep UXN.
- [ ] (Unmapping a leaf is not detected. Anything else in a leaf — PXN, AF,
      SH, AttrIdx, nG, and AP outside `*_TEXT_EXEC` — is not looked at.)

Vectors:
- [ ] The page at the saved `VBAR_EL1` is mapped; a reject jumps to
      `+0x180` (or `+0x184` for a content mismatch) in the interrupted mode
      with `ESR_EL1 = 0xbf5754cc`, `FAR_EL1` = detail.

Cores:
- [ ] A restarted core enters at `[M:13028]` with the MMU off and must
      restore the four registers before its first handshake.
- [ ] `MPIDR_EL1 & 0xff < 3`.

Not required by any check: `TTBR0_EL1`, `MAIR_EL1`, the value written to
`CPACR_EL1`, stack pointers, interrupt masks, any timing or handshake rate,
handshakes from every core.
