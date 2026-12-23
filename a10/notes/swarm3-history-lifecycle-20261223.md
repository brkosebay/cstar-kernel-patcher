# Swarm 3, Lane 12 — historical methods and overlooked lifecycle inputs (T8010 / D101 / iOS 14.1 18A8395)

Date: 2026-12-23. Research only: no phone, no source edits, no builds, no new
services, no nested agents.

Marks: **[B]** read in an exact 18A8395 artifact here (path/function/offset
given); **[S]** public Apple/vendor source; **[P]** public write-up;
**[M]** an existing project measurement, reused but not re-flown; **[I]**
inference; **[U]** unknown/not established.

Exact artifacts used:

- Kernelcache
  `build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`,
  SHA-256 `ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419`
  (Ghidra `:8784`, program `kernelcache.release.iPhone9,1_3`).
- Exact decrypted iBoot
  `build/firmware/iphone7/iboot-18A8395/18A8395__iPhone9,3/Firmware/all_flash/iBoot.d10.RELEASE.im4p.dec`,
  SHA-256 `cffb13287da7c89acfed841e0354176ddb7ef606a1aa555e3908840200f9f471`
  (Ghidra `:8777`, raw AArch64 image at base 0, size 0x7dd80; program
  `iBoot.d10.RELEASE.im4p.dec`).
- Live A10 device-tree dump `build/firmware/private/IODeviceTree.txt` and
  `build/firmware/private/nvram.txt`; placeholder DT
  `build/kc/iphone7/dt/d101.json`.
- Supporting source: local XNU `third_party/xnu-8796.141.3` (newer source, not
  the exact 18A8395 build), upstream Apple XNU `xnu-7195.81.3` where cited.

Previously read: `SWARM3-BRIEF-20261223.md`,
`docs/kpp/research/a10-warm-entry-review-20261223.md`,
`docs/kpp/research/lane7-historical-a10-primitives-20261213.md`,
`docs/kpp/research/swarm2-historical-methods-20261213.md`,
`docs/kpp/research/swarm2-data-only-m1n1-minimum-20261213.md`,
`docs/kpp/research/swarm2-debug-reset-adversarial-20261213.md`,
`docs/kpp/A10-WARM-JUMP-LEDGER.md`, and the existing
`docs/iphone7/bpr-tz0-boot-route.md` / `docs/periph/ds-aop-*.md` notes.

## 0. Answer first

**0 complete new chains through Linux MMU-on are produced by this lane.**
The result is a bounded negative, plus one exact boot-time selector trace that
removes a tempting "data-only boot-mode change" reading.

1. **"boot-mode 5" is an iBoot boot-target argument, not a writable runtime
   field.** In exact 18A8395 iBoot, target value **5** is selected by the
   image-type tag lookup table at raw offset `0x69060` (`"diag"`/`"almo"` ->
   5), through `FUN_000026f0` -> `FUN_000024f6c(5, ...)`. The normal iOS
   kernel boot paths hard-code target **3**:
   `FUN_00001d7c` (bootx) and `FUN_00001a58` (fsboot) both go through
   `FUN_00001c4c`, which executes `mov w0,#3; bl 0x24f6c` at
   `0x1d34`/`0x1d38` **[B]**. No `boot-mode`/`boot_mode` string or property
   exists in the exact kernelcache, exact iBoot, live `/chosen`, NVRAM, or
   device-tree artifacts checked; the live DT has `boot-type = "local"` and
   `boot-command = 1` **[B]**.
2. **Target 5 is a boot-time diagnostics path, with different iBoot prep.**
   `FUN_000024f6c` calls `FUN_0001770c(target)` and `FUN_00017660(target)`.
   In `FUN_0001770c`, target 3 runs the Darwin block that sets and verifies
   bit 0 of physical **`0x200000794`** (`0x177a4` `mov x8,#0x794`;
   `0x177a8` `bl 0x18980`; `0x177ac` `ldr w8,[x8]`), then writes IORVBAR via
   `FUN_00006f60` (`0x177c4`). Target 5 (`0x1782c..0x1784c`) does **not**
   execute either of those calls; it runs `0x189cc`, `b010(5)`, `18b50(5)`,
   `0xb320(5)`, `175d4`, `15bc`, then falls into the common tail **[B]**.
   A further static difference exists at the common tail's `FUN_00017934`
   (write/verify of `0x2102d0000` key-disable state): target 5 starts with
   `uVar7=uVar6=0` where target 3 starts with `-3/-2` **[B]+[I]** (helper
   inputs `0x40000`/`0x80000` not fully decoded, so the exact resulting write
   is **[U]**).
3. **Target 5 is not reachable from running stock iOS as a data-only route.**
   The selector is an argument in `w0`, populated either by a literal `3` at
   the kernel boot call sites or by a read-only tag table lookup from a diags
   loader call. The diag-loader functions `FUN_0000181c`/`FUN_000018d4`
   load/validate a `"diag"` image (from fixed memory, or from the path named
   by the `diags-path` NVRAM variable) before calling the jump wrapper
   `FUN_00002838`; their caller `FUN_000019f0` has no discovered xref and
   no plain `"diags"` command string exists in this RELEASE iBoot **[B]+[U]**.
   A warm AP reset does not re-enter iBoot; a cold boot re-runs Boot ROM +
   iBoot from NVRAM/fsboot. NVRAM writes are excluded and never permitted.
   Even if a boot-chain/DFU actor could force target 5, that is a cold-boot
   boot-chain path, not an untethered data-only continuation from iOS.
4. **Hibernation is not a live A10 18A8395 AP-resume lifecycle in these
   artifacts.** Exact iBoot has only `hibhack` (a boot-args-driven DT node
   removal for driver hibernation bugs in `FUN_00013b84`) and has no
   `boot-image`, `boot-switch-vars`, or hibernation-image resume strings
   **[B]**. Exact kernelcache has `IOHibernateState` policy readers
   (`FUN_fffffff005ef8c1c`, `FUN_fffffff005ef7d7c`, `FUN_fffffff005f404e8`,
   `FUN_fffffff0066c2f1c`, `FUN_fffffff006afd638`) and a compressor
   `hibernate_should_abort` string, but no `hibernate_write_image` /
   `IOHibernateIO` image-writer strings were found **[B]**. Those readers only
   influence IOP/RTBuddy or driver power policy; none feeds the AP reset
   vector, KTRR, or IORVBAR. Exact live DT has none of
   `sleep-on-hibernate`, `no-hibernate-sleep`, `cold-boot-after-hibernate` **[B]**.
5. **Recovery BPR and system sleep/resume remain as previously measured.**
   Exact 18A8395 iBoot's recovery marker is a plain bit-0 OR at
   **`0x2102d0030`** (`FUN_00017ae0` -> `FUN_00018980` with x8 =
   `0x102d0030`); it is not read by the reset vector and does not affect
   KTRR **[B]**. Prior measurements already close system-sleep AMCC lock and
   post-wake IORVBAR (mode 50) and the pre-lock reset-vector/non-writable
   handler checks (lane 7/8/mode 63) **[M]**.
6. **No historical method transferred here supplies the missing authority.**
   Yalu, KTRW, checkm8/pongoOS, dmaFail/Gallium, momentarius, Trigon,
   PAC/PPL/SPTM bypasses, and physical debug were re-classified against exact
   18A8395 evidence below. None yields an untethered data-only route to m1n1
   with Linux MMU-on.

## 1. Exact "boot-mode 5" selector and callers in 18A8395 iBoot

### 1.1 There is no boot-mode property/string in the exact target artifacts

- No `boot-mode`/`boot_mode` string in the exact kernelcache (binary string
  scan) or in the exact iBoot **[B]**.
- Live `/chosen` has `boot-command = <01000000>`, `boot-type = "local"`, and
  no mode-5 property; live NVRAM has only `auto-boot true` and empty
  `boot-args` **[B]** (`build/firmware/private/IODeviceTree.txt` lines 50/72;
  `build/firmware/private/nvram.txt`).
- Therefore "boot-mode 5" is treated as the iBoot **boot target** enum value
  5. Public iBoot-source analysis identifies `BOOT_DIAGS = 5`
  (nyansatan, "Booting diags", quoting the leaked `prepare_and_jump` enum
  **[P]**). The exact binary below independently proves value 5 is selected
  by the `"diag"` image tag.

### 1.2 The exact tag -> boot-target table at raw `0x69060` **[B]**

`FUN_000026f0` scans a 7-entry table at raw `0x69060`; each entry is 12 bytes:
`{u32 image_tag; u32 boot_target; u32 flags}`. Raw bytes read from Ghidra:

| raw offset | tag value | ascii FourCC | boot target | flags |
|---|---:|---|---:|---:|
| `0x69060` | `0x616c6d6f` | `almo` | **5** | `0x100` |
| `0x6906c` | `0x64696167` | `diag` | **5** | `0x100` |
| `0x69078` | `0x69626563` | `ibec` | 2 | `0x1` |
| `0x69084` | `0x69626f74` | `ibot` | 2 | `0x0` |
| `0x69090` | `0x70657274` | `pert` | 0 | `0x100` |
| `0x6909c` | `0x72626d74` | `rbmt` | 8 | `0x100` |
| `0x690a8` | `0x70686c74` | `phlt` | 8 | `0x100` |
| `0x690b4` | zero terminator | — | — | — |

(Oracle note: the raw in-memory bytes are little-endian; e.g. the `diag`
entry reads bytes `67 61 69 64`, the value `0x64696167`.) The meaning of the
`"almo"` image type is not established here **[U]**.

`FUN_000026f0` (raw `0x26f0`):

- `0x270c/0x2710`: `adr x9,0x69060`; loop compares `w10` with `w0` at
  `0x2718/0x2720`; entries stride `0xc`, last offset `0x54`.
- `0x2738`: `ldur w20,[x8,#-0x8]` loads the **boot target** from entry+4.
- `0x273c`: `cmp w20,#0x5`; if 5, `0x275c` calls `FUN_000415ac(0)` (type 2
  additionally calls `FUN_0002b178`; both later call `FUN_000414a8`).
- `0x279c`: `mov x0,x20`; `0x27a8`: `bl 0x00024f6c` — this is the only
  place a non-3 target is dispatched **[B]**.

`FUN_00002838` is the thin wrapper: it passes the tag unchanged and sets
bit 35 of the third argument (`param_3 & 0xffff0000ffffffff | 0x800000000`),
i.e. the fixed load/jump base `0x800000000`.

### 1.3 Callers of the selector **[B]**

- `FUN_000026f0` is called only from `FUN_00002838` (`0x283c`).
- `FUN_00002838` is called only from:
  - `FUN_0000181c(tag)`: calls
    `FUN_0002891c(0x800800000, 0x20000000, &buf, tag, 0)`; if that returns
    0, calls `FUN_00002838(tag, 0, 0x800000)` (a non-returning jump). Called
    as:
    - `FUN_000017fc`: `FUN_0000181c(0x69626f74)` = `"ibot"` -> target 2.
    - `FUN_000019f0`: `FUN_0000181c(0x64696167)` = `"diag"` -> target 5.
  - `FUN_000018d4(tag, nvram_path)`: reads the named NVRAM path (`diags-path`
    from `FUN_000019f0`), opens/loads via `FUN_00001fd0`/`FUN_00002824`
    (`"boot"`), parses the loaded image with `FUN_000285b8`, and on success calls
    `FUN_00002838(local_43c, 0, 0x20800000)`. Called only by `FUN_000019f0`
    with `0x64696167` / `"diags-path"`.
- `FUN_000019f0` performs `FUN_00002804("e75_ilim_override")` check, then
  tries `FUN_0000181c("diag")` (fixed-memory load) and `FUN_000018d4("diag",
  "diags-path")` (NVRAM path load), and returns `0xffffffff` if neither
  jumps. It has no discovered xref in the Ghidra database **[U]** (possibly
  a command-table entry; plain string `"diags"` is absent from this RELEASE
  iBoot). The exact source of the caller/command gate is **[U]**.

### 1.4 Normal iOS boot hard-codes target 3 **[B]**

`FUN_00001c4c` is the common post-load jump for both kernel-load routes:

- `FUN_00001d7c` (`bootx` path; loads at `0x800800000`, size `0x1e000000`,
  logs `bootx` and `darwinos-ramdisk`) calls `FUN_00001c4c` at `0x1f1c`.
- `FUN_00001a58` (`fsboot`/filesystem kernel path; calls
  `FUN_00002348` and `FUN_00014fe0(...,0x6b726e6c,...)`) calls
  `FUN_00001c4c` at `0x1bb4`.

`FUN_00001c4c` calls `FUN_00015fcc(param_1,param_2,&buf,&len)` (which tail
branches to `FUN_00015158`), then at `0x1d30` loads the image window and:

```text
0x1d30  ldp x2,x1,[sp,#0x18]
0x1d34  mov w0,#0x3
0x1d38  bl  0x00024f6c
```

No table lookup or data read occurs before `w0` is set to 3. A stock kernel
boot therefore cannot enter target 5 by changing a DRAM word.

### 1.5 What `prepare_and_jump`-equivalent `FUN_000024f6c` does **[B]**

Raw `0x24f6c` saves the target in `x21` (`0x24f88 mov x21,x0`). It calls:

```text
0x24fc0  mov x0,x21
0x24fc4  bl  0x0001770c    ; boot-target-specific prep A
0x24fc8  mov x0,x21
0x24fcc  bl  0x00017660    ; boot-target-specific prep B
...
0x25000  cmp w21,#0x2
0x25004  b.eq ...
0x25008  bl  0x00018848
```

No memory-based selector is consulted between entry and these calls.

### 1.6 Exact target-5 versus target-3 differences **[B]**

In `FUN_0001770c`:

- If target != 2, `0x17734` calls `FUN_00023f70(0)`; then `0x1773c`
  `FUN_000273a0(target)`.
- Target 3 (`0x17744 cmp w19,#3`, branch into the Darwin block when the
  signed flag at `DAT_00080c40` is negative):
  - `0x17754..0x177a0`: runs the Darwin-only check/prep sequence including
    `FUN_0000c930(1)`, `FUN_000414a8`, `FUN_0002a8e8`, `FUN_000489e8`,
    `FUN_0004f23c`, `FUN_00025cec`, `FUN_00052e0c`.
  - `0x177a4 mov x8,#0x794`; `0x177a8 bl 0x18980` (sets bit 0 at
    `0x200000794`); `0x177ac ldr w8,[x8]`; `0x177b0 tbz w8,#0,0x17900`
    (verify; failure goes to panic path).
  - `0x177bc ldr x8,0x91300`; `0x177c0 and x0,x8,#-0x1000`;
    `0x177c4 bl 0x6f60` (IORVBAR write + readback function identified in
    `swarm2-debug-reset-adversarial` §2.2).
  - `0x177c8..0x177e0`: `0x189cc`, `0xb010(3)`, `0x18b50(3)`,
    `thunk 0xb320(3)`.
- Target 5 (`0x177fc` dispatch, case at `0x1782c`):
  - `0x1782c bl 0x189cc` (`FUN_00025bf8(0)`)
  - `0x17830 mov w0,#5`; `0x17834 bl 0xb010`
  - `0x17838 mov w0,#5`; `0x1783c bl 0x18b50`
  - `0x17840 mov w0,#5`; `0x17844 bl 0x52468` (thunk to `0xb320`)
  - `0x17848 bl 0x175d4`; `0x1784c bl 0x15bc`
  - `0x17850 mov w22,#0`; `0x17854 mov w21,#0`; `0x17858` common tail.
  - It skips the `0x200000794` bit-0 set/verify and the `FUN_00006f60`
    IORVBAR call on this path. The static effect of the AOP calls
    (`0xb010`, `0x18b50`, `0xb320`) is the same as target 3: `0xb010(3)` and
    `0xb010(5)` differ only in the `w0` value passed to `FUN_00018768`,
    which ignores its first argument (disassembly `0xb41c..0xb42c` prepares
    arguments; `0xb068..0xb080` duplicate the setup with `w0=1`); the target
    is otherwise not observable there. `0x18b50` passes the target to
    `FUN_00018c5c`, which also does not consume `param_1` in its body apart
    from being passed to helpers not shown as using it **[B]+[I]**.
- Common tail (`0x17858`): checks `FUN_00025ae8`, `FUN_0002599c(0x40000)`,
  `FUN_0002599c(0x80000)`, then `FUN_00017934(uVar7,uVar6)`. `FUN_00017934`
  writes `uVar1 = (param_2 & 1) | ((param_1 & 3) << 1)` to physical
  `0x2102d0000` only when nonzero and verifies it. Target 3 enters with
  `uVar7=0xfffffffd`, `uVar6=0xfffffffe`; target 5 enters with both `0`;
  depending on the `0x40000`/`0x80000` queries, target 5 can skip the key
  disable write that target 3 performs **[B]+[I]**. Exact production values
  of those queries are **[U]**.
- `FUN_00017660(target)` additionally: targets 2/3 use `0x2f` and run
  `FUN_00001580(0x2f)`, `FUN_000327a8`, `thunk_FUN_0000654c`; target 5 runs
  the same then also `FUN_00025214(3)`, `FUN_00023f68` **[B]** (semantics of
  those two helpers **[U]**). Targets 4 and 6 panic in this function and
  `0x1770c` case 4 also panics; only 0,2,3,5,8 have non-panic paths here.

### 1.7 Why target 5 is not a runtime route

- The selector is the `w0` argument of `FUN_000024f6c`/`FUN_000026f0`; it is
  not loaded from a writable global or from DRAM. The only tag table is in
  iBoot's code image at `0x69060`.
- The kernel boot path uses literal 3. To select 5, a caller must invoke the
  iBoot diags loader (`FUN_000019f0` -> `FUN_0000181c`/`FUN_000018d4`). That
  requires iBoot execution plus a valid/loaded `"diag"` image
  (`FUN_0002891c`/`FUN_000285b8`); `"diags"` is not in this release iBoot's
  string table, `diags-path` is an NVRAM variable (writes excluded), and no
  retail iOS installation carries a diags image. Reachability of
  `FUN_000019f0` from a live recovery prompt is **[U]**.
- A stock warm reset does not run iBoot: the AP is restarted by the PMGR/AOP
  at IORVBAR into the XNU reset vector (prior ledger/lane 7 measurements).
  A cold reset starts Boot ROM -> iBoot -> `boot-command` (`fsboot`), not a
  DRAM handoff from the previous iOS boot. No `/chosen` or NVRAM boot-mode
  handoff for a runtime-written value was found.
- Even a hypothetical target-5 boot is a cold-boot/boot-chain event, not a
  continuation from a running compromised iOS with a retained payload.
  Therefore it is recorded as an **exact lifecycle negative/selector trace**,
  not a candidate.

## 2. Other recovery, hibernation, and resume lifecycle hooks

### 2.1 Recovery-mode BPR marker **[B]**

Exact 18A8395 iBoot contains:

```text
FUN_00017ae0:
  0x17ae8  mov x8,#0x30
  0x17aec  movk x8,#0x102d, LSL #16      ; x8 = 0x102d0030
  0x17af0  bl 0x00018980                 ; helper adds (2<<32), ORs bit 0
  0x17af4  bl 0x00027de8
  0x17af8  bl 0x000524a4
  0x17afc  mov w0,#0
  0x17b04  ret
```

`FUN_00018980` is a continuation-style helper that uses caller-set `x8`:

```text
0x18980  movk x8,#0x2, LSL #32           ; 0x102d0030 -> 0x2102d0030
0x18984  ldr w9,[x8]
0x18988  orr w9,w9,#0x1
0x1898c  str w9,[x8]
0x18990  ret
```

This is the Boot Progress Register recovery bit (public description: iBoot
sets BPR before entering recovery mode on A10 and later **[S]**; exact
19H422 iBSS setter/callers in `docs/iphone7/bpr-tz0-boot-route.md` §1.3,
provenance 15.8.8 iBSS, not 18A8395). It is a plain write-1 marker; no branch
in the exact iBoot reset/boot path reads it, and it does not change KTRR,
AMCC, IORVBAR, or the reset target. A data-only runtime write to this marker
would be irrelevant to execution authority.

### 2.2 Hibernation lifecycle **[B]/[I]/[U]**

**Exact iBoot 18A8395.** The only hibernation-related strings are:

- `hibhack=`, `hibhack 0x%x`, and three "removing EDT ... nodes to work around
  driver hibernation bugs" messages.
- In `FUN_00013b84` (called from the shared kernel-load path
  `FUN_00001c4c` -> `FUN_00015fcc` -> `FUN_00015158`), code gets
  `"boot-args"`, searches for `"hibhack="`, parses an integer
  (`FUN_00045038`), and for bits 0/1/2 removes display/DFR/ATC-PCI device-tree
  nodes; it logs `hibhack 0x%x`. This is boot-args-driven, boot-time DT
  surgery only; `boot-args` is empty on the live device and NVRAM writes are
  never permitted.
- No `boot-image`, `boot-switch-vars`, `boot-signature`, `IOHibernateImageHeader`,
  or hibernation-image resume strings exist in the exact iBoot **[B]**.

**Exact kernelcache 18A8395.** Several consumers read the PMRootDomain
`IOHibernateState` property:

- `FUN_fffffff005ef8c1c` (raw address in exact kernelcache): gets the
  `IOHibernateState` property object; if `OSObject` type 4, reads its u32
  value and returns `value == 1` (kIOHibernateStateHibernating). Used by the
  RTBuddy IOP power-policy code.
- `FUN_fffffff005ef7d7c`: RTBuddy boot-property parser reads
  `sleep-on-hibernate`, `no-hibernate-sleep`, `cold-boot-after-hibernate`,
  and related DT properties. These are boot DT properties, not runtime
  writable lifecycle controls.
- `FUN_fffffff005f404e8`: reads `IOHibernateState` and returns its raw value
  (0 if absent/wrong type); `FUN_fffffff006afd638` returns true when the
  state value is 1 or 2; `FUN_fffffff0066c2f1c` logs "hibernate wake" when
  bit 1 of the property value is set after a wake path.
- String `vm_compressor_flush - hibernate_should_abort returned TRUE` exists
  at `0xfffffff007041153`, but there is no `hibernate_write_image` /
  `IOHibernateIO` image-writer logging (`hibernate_write_image done`,
  `powering off after writing hibernation image`, etc.) in the exact
  kernelcache strings **[B]**.

**Existing 19H422/j71t peripheral notes.** `docs/periph/ds-aop-takeover.md`
§2.2 and `docs/periph/ds-aop-accel.md` §5.5 describe the RTBuddy hibernation
attach path and the AFK/accelerometer hibernate shutdown word `0xc2` selected
when `IOHibernateState == 1`. Those are 19H422 T8010 iPad-7 artifacts, not
the exact 18A8395 D101 build; the exact 18A8395 kernelcache does contain the
same `IOHibernateState` policy readers above. In all of them the state only
selects IOP/driver power policy (pretend boot handshake, cold-vs-hibernate
shutdown); it does not write the AP reset vector, IORVBAR, or KTRR.

**Verdict.** The exact artifacts do not evidence a live disk-hibernation
writer/resume path on A10 iOS 14.1; a runtime data write to a power-policy
state would not produce a reset-time execution capability. Whether some
energy/standby path triggers `IOHibernateState=1` on the target is **[U]**.
No retained-payload/hibernate crossover is established.

### 2.3 System-sleep resume and reset-vector path (reused exact prior results)

- `FUN_0001770c` target 3 sets and verifies `0x200000794` bit 0 and writes
  IORVBAR via `FUN_00006f60` at boot **[B]**; the IORVBAR writer verifies
  the written value by readback (`swarm2-debug-reset-adversarial` §2.2).
- Prior mode-50 measurement on the exact D101 build: AMCC `0x2000007ec`
  read `0x1` immediately before `IOPMSleepSystem` and `0x1` after the
  successful wake; live event-7 inventory found no event-7 write to the
  AMCC lock register **[M]** (ledger lines 66-72, 206, 401-405).
- The A10 reset vector reads, before the KTRR lock at `+0x468`, only
  `lockdown_done` (writable; its only consumer is a `cbz -> self` hang),
  and read-only `ctrr_begin`/`ctrr_end` in the protected range; after the
  lock it validates the per-CPU handler against exactly `resume_idle_cpu`
  and `start_cpu` before `blr` **[M]/[B]** (lane 7 §1; ledger mode-64/65).
- Mode 63 measured the CPU executable range fully inside the AMCC protected
  range; no writable-but-executable boundary page exists **[M]**.
- Post-lock ROP to an ordinary-DRAM executable page faulted with
  `ESR=0x8600000f` even with an executable leaf and parent PXN clear **[M]**.

## 3. Historical methods re-read against exact 18A8395 (bounded negative)

| Method | What it actually requires | Why it is not a chain here |
|---|---|---|
| Yalu / iOS 10.1.1 (A10) | (a) writable boot-path data used by `LowResetVectorBase`; (b) range off-by-one making `__LAST.__pinst` executable, then ROP to `msr ttbr1_el1` and remap protected data **[P]** | On 18A8395 the only writable pre-lock input is the hang-only `lockdown_done`; the lock writes are unconditional; `__pinst` lies outside the CPU range and `check_instruction` guards it with a constant in another protected segment. Lane 7/swarm2 exact RE and prior ledger close both halves **[B]/[M]**. |
| KTRW / A11 | External debug unit: halt after reset, `EDITR` executes instructions in debug state, `EDECR.SS` single-steps, skippable `cbz x17` lock branch **[P]** | A10 production debug answers halt/restart/outbound reads and accepts EDITR writes in state L but sets `EDSCR.ERR` with no retire; `EDECR` reads 0; 18A8395 vector `cbz` is a self-loop. The demote question (production fuse vs reduced debug) is an owner-DFU experiment owned by lanes 3/4, not a runtime lane-12 chain; even success is per-boot and requires DFU/demoted boot. |
| checkm8 / pongoOS / palera1n | Boot-ROM USB exploit + boot-chain patch (`iorvbar_yeet`, `recfg_yoink`) before XNU; DFU host each boot **[P]** | Proves pre-lock boot-chain patching, not a runtime persistent route. DFU/checkm8 every boot fails the stated goal; pongoOS patches are RAM-only and restored by a cold boot; no stock-iOS coexistence route. |
| dmaFail / Gallium (CVE-2023-38606) | Undocumented AGX/GPU DMA-cache path with no DART to write PPL page tables; AMCC still rejects writes to CTRR range **[P]** | A10 has no PPL/CTRR and no established AGX debug block; its closest Fender/GFX requester writes ordinary DRAM (mode 53) but AMCC rejects the protected-range store (mode 54) and L2 rejects the debug-aperture PIO (mode 55) **[M]**. PPL/SPTM bypass does not address KTRR. |
| momentarius | GPU firmware power/reset edge used to publish poisoned cache lines into PPL page tables **[P]** | Same PPL page-table class; no PPL on A10; methodology already reused for Fender ordinary-DRAM store; AMCC still rejects protected range **[M]**. |
| Trigon (CVE-2023-32434) | Kernel physical R/W via integer underflow; delivery primitive; on A10 reads AMCC limits as base oracle **[P]** | Already integrated as delivery in this project; does not defeat KTRR fetch rule or AMCC write filter. `iboot-handoff` page is a retained anchor, not a control input. |
| PAC / PPL / SPTM bypasses | Pointer authentication, page-table monitor/higher-privilege memory retyping on A12+/A15+ **[P]** | A10 has no PAC, PPL, SPTM, EL2, or EL3 (debug ID reads `0x12` [M]); even a perfect PTE write cannot make EL1 fetch outside the locked CTRR range (Apple `ctrr_test` [S]). |
| Bonobo / OpenOCD / JTAG/SWD | Physical debug port halt/reset/run **[P]** | Requires opening the phone and live production SWD/JTAG; physical-access primitive, outside research scope. |
| Boot target 5 (DIAGS) | iBoot diag loader with a `"diag"`-tagged image from fixed memory or `diags-path`; `FUN_000019f0` path **[B]** | Not a runtime selector; release iBoot has no plain `diags` command string and no retail diag image; selecting it needs boot-time/host action and loses the untethered requirement. Static target-5 path skips `0x200000794` set/verify and IORVBAR in `FUN_0001770c`, but that is a boot-chain observation only, not an m1n1 chain. |

"KTRR bypass" terminology and the five primitive classes remain as summarized
in `swarm2-historical-methods` §§0, 2, 5 and `lane7-historical...`: (a) true
protected physical write; (b) pre-lock boot/debug patch; (c) debug instruction
injection; (d) protected-code ROP; (e) PPL/SPTM page-table bypass. No public
method in class (a) survives in this target's measurements; classes (c)/(d)
are closed for A10 by debug and fetch-rule negatives; class (b) is boot-chain
only; class (e) does not exist on A10. This report found no historical
mechanism outside those classes that changes the verdict.

## 4. Why a data-only route cannot coexist with stock iOS and retained payload

For a runtime data-only route to work, it must either:

1. put a value where a **pre-lock** execution input reads it, or
2. change the **boot target/exception state** before the reset vector runs, or
3. survive stock iOS and be consumed by the next iBoot/AP reset.

The exact evidence says:

- The only writable pre-lock reset-vector input is `lockdown_done`; its only
  consumer is a self-loop. Bounds and handler validation constants are
  read-only/protected; the post-lock handler target is validated to two
  fixed in-image addresses.
- No writable `boot-mode` selector exists. Normal boot hard-codes target 3;
  target 5 is table-driven from an image tag and is invoked only through the
  diag loader; no `/chosen`, DT, or NVRAM boot-mode handoff exists in the
  artifacts checked. Warm reset does not re-enter iBoot; cold reset re-runs
  Boot ROM/iBoot and NVRAM writes are excluded.
- Recovery BPR is a write-1 marker; hibernation/IOHibernateState is IOP power
  policy; `hibhack` is boot-args DT surgery; none feeds KTRR/IORVBAR or the
  reset vector.
- A retained ordinary-DRAM payload survives reboot/sleep only as data; on
  core reset, the reset vector runs first, locks KTRR before reading any
  continuation, and EL1 fetch outside the locked range faults (`ESR
  0x8600000f` measured). A payload cannot execute through stock reset.

No complete chain through Linux MMU-on results. In particular, the
existing `swarm2-data-only-m1n1-minimum` D1/D2/D3/D4 proposals remain closed
or conditional on protected-range write/lock weakness already measured
negative (mode 54, mode 63, lane 7 §1); nothing in this lane removes that
edge.

## 5. Strongest contrary evidence, uncertainty, and falsifiers

- **Exactness limit.** The iBoot analysis is for exact 18A8395
  `iBoot.d10.RELEASE.im4p.dec` (SHA-256 above) and the kernel analysis for
  exact 18A8395 kernelcache. Other iOS builds or SoCs may have different
  boot-target dispatch or hibernation code; do not generalize beyond D101 /
  18A8395.
- **`FUN_000019f0` reachability is unknown [U].** I found no direct xref or
  plain `"diags"` command string in this RELEASE iBoot. If a later receipt
  shows `FUN_000019f0` is reachable from the stock recovery command table or
  from `boot-command` NVRAM without a host and can load an attacker-supplied
  `"diag"` image from `diags-path`, that would be a boot-time route worth
  reclassifying (still not a runtime data-only route; NVRAM is never-write).
- **Helper semantics [U].** The exact behavior of `FUN_00017660` helpers
  `FUN_00025214`/`FUN_00023f68`, `FUN_00017934`'s `0x40000`/`0x80000` input
  queries, and what `"almo"` designates were not fully decoded. The
  observable static facts (which calls execute for target 5 vs target 3) are
  exact, but the hardware consequence of a real target-5 boot was not
  measured.
- **Hibernation uncertainty [U].** Exact artifacts lack iBoot image-resume
  keys and kernel `hibernate_write_image` strings, but absence of strings is
  not a proof that no unreferenced/alternate hibernation path exists. A
  falsifier would be an xref/caller in the exact kernelcache to the
  `boot-image`/`hibernate_write_image` path and an exact-iBoot resume path;
  none was found. The `IOHibernateState` policy consumers do not change the
  KTRR/reset conclusion either way.
- **What would change the verdict.** (1) a stock warm-reset path that reads a
  writable DRAM selector (e.g., a boot-target or IORVBAR input) before the
  reset-vector lock; (2) a measured write to the AMCC/CTRR protected range
  or the KTRR lock/limit registers from a new requester; (3) demoted/added
  debug evidence showing A10 instruction execution or a pre-lock PC write
  from a runtime primitive. Existing measured negatives cover (2)/(3) as
  recorded in the ledger; this lane found no evidence for (1).

## 6. Minimal test specification (if any)

No new device flight is recommended for this lane. The bounded static check
is complete on the exact artifacts.

If the orchestrator ever wants to falsify the "target 5 unreachable" claim,
the smallest meaningful specification is not a warm-flight test and is out of
scope for the goal: a **cold boot-chain/recovery-prompt** experiment that
supplies a `"diag"`-tagged image through `diags-path` or the fixed in-memory
diag loader and logs whether iBoot reaches `FUN_000024f6c(5, ...)`. It would
require a DFU/host-controlled iBoot boot, and a `diag` image must be
validated/loaded by iBoot; it does not test stock-iOS coexistence or an
untethered transition. Do not spend a device flight on it as a warm route.

A harmless static/read-only device check (not a route test) could read
`/chosen`, NVRAM, and `IODeviceTree` on a jailbroken boot to confirm the
absence of a boot-mode property; the local live dumps already show only
`boot-type = "local"` and `boot-command = 1`.

## 7. Evidence commands / sources

Exact-binary work performed:

- Ghidra `:8777` (`get_program_info`): program
  `iBoot.d10.RELEASE.im4p.dec`, SHA-256
  `cffb13287da7c89acfed841e0354176ddb7ef606a1aa555e3908840200f9f471`,
  raw base 0, max `0x7dd7f`.
- Decompiled/disassembled functions: `FUN_00013b84` (hibhack/DT prep),
  `FUN_00015fcc`/`FUN_00015158` path to `FUN_00013b84`,
  `FUN_000017fc`, `FUN_0000181c`, `FUN_000018d4`, `FUN_000019f0`,
  `FUN_00001a58`, `FUN_00001c4c`, `FUN_00001d7c`, `FUN_000024f6c`,
  `FUN_000026f0`, `FUN_00002838`, `FUN_00006f60`, `FUN_0000b010`,
  `FUN_0000b320`, `FUN_0001770c`, `FUN_00017660`, `FUN_00017934`,
  `FUN_00018768`, `FUN_00018980`, `FUN_00017ae0`, `FUN_00018b50`,
  `FUN_00018c5c`, `FUN_00007084`, `FUN_0000b164`, `FUN_0000b41c`,
  `FUN_0002891c`, `FUN_000285b8`.
- Raw read at `0x69060` length 96 gave the tag/boot-target table above.
- Raw string scans of the exact iBoot found `diags-path`, `diagnostics`,
  `boot-ios-diagnostics`, `bootx`, `fsboot`, `boot-args`, `hibhack=`,
  `hibhack 0x%x`, and the three EDT hibernation-bug messages; no plain
  `diags` command token, no `boot-mode`, no `boot-image` or
  `hibernate_is_resume` string.
- Ghidra `:8784`, exact kernelcache
  `ee5f45bd5bfc5554ddac1e1e1a19fcefc7865d92feb6b1ff84775ad256d58419`:
  decompiled `FUN_fffffff005ef8c1c`, `FUN_fffffff005ef7d7c`,
  `FUN_fffffff005f404e8`, `FUN_fffffff0066c2f1c`,
  `FUN_fffffff006afd638`; queried xrefs to `IOHibernateState` strings.
- Live/local data checked: `build/firmware/private/IODeviceTree.txt`
  (boot-type line 50, boot-command line 72), `build/firmware/private/nvram.txt`,
  `build/kc/iphone7/dt/d101.json`; grep for hibernation DT properties
  (`sleep-on-hibernate`, `no-hibernate-sleep`, `cold-boot-after-hibernate`)
  found none in exact DT dumps.

Primary public sources used (via prior reports and direct fetch):

- Apple Platform Security, "Boot process for iPad and iPhone devices"
  (Boot Progress Register updated before recovery mode on A10 and later):
  <https://support.apple.com/guide/security/boot-process-for-ipad-and-iphone-devices-secb3000f149/web>
- nyansatan, "Booting diags" (leaked iBoot `prepare_and_jump(enum
  boot_target)` enum, `BOOT_DIAGS = 0x5`):
  <https://nyansatan.github.io/boot-diags>
- Apple XNU (7195.81.3 supporting source for reset-vector comment that on
  reset both RVBAR_EL1 and VBAR_EL1 point at LowResetVectorBase, and for
  reset-handler validation):
  <https://github.com/apple-oss-distributions/xnu/blob/xnu-7195.81.3/osfmk/arm64/start.s>
- Siguza, "KTRR" (2018): <https://blog.siguza.net/KTRR/>
- Brandon Azad / Project Zero, "KTRW" (2019):
  <https://googleprojectzero.blogspot.com/2019/10/ktrw-journey-to-build-debuggable-iphone.html>
- Kaspersky / Project Zero / Apple Platform Security dmaFail/PPL references
  as already cited in `swarm2-historical-methods` §9.

Project evidence reused (not re-flown):

- `docs/kpp/A10-WARM-JUMP-LEDGER.md` — status table and mode 50/54/63/64/65
  results (mode 50 AMCC lock before/after sleep, mode 63 geometry, mode 54
  AMCC error, started private-DRAM fetch fault).
- `docs/kpp/research/lane7-historical-a10-primitives-20261213.md` — exact
  18A8395 reset vector, pinst/guard, KTRW translation.
- `docs/kpp/research/swarm2-historical-methods-20261213.md` — historical
  method classification and boot-chain-only M1/M2.
- `docs/kpp/research/swarm2-data-only-m1n1-minimum-20261213.md` — data-only
  state chain and closed negatives.
- `docs/kpp/research/swarm2-debug-reset-adversarial-20261213.md` — IORVBAR
  writer `FUN_00006f60`, PMGR/reset trigger shape, BPR/recovery iBSS facts
  (19H422 provenance where stated).
- `docs/kpp/experiments/a10-ktrr-locked-20261126.md` — memory-controller
  lock/readback observations and reset-vector analysis.
- `docs/iphone7/bpr-tz0-boot-route.md` — BPR/recovery/TZ0 iBSS analysis
  (iOS 15.8.8 19H422 provenance, used only as corroboration).
- `docs/periph/ds-aop-takeover.md`, `docs/periph/ds-aop-accel.md` — T8010
  iPad-7 19H422 RTBuddy/AFK hibernation policy observations (supporting
  provenance only).

## Short result for orchestrator

Lane 12 returns **0 complete new chains; bounded negative**. Exact 18A8395
iBoot target value 5 is selected only by the image-tag table
`"diag"`/`"almo"` through `FUN_000026f0` -> `FUN_000024f6c`, with normal
kernel boot hard-coding target 3; target 5 takes a distinct boot-prep path
that skips the `0x200000794` bit-0 set/verify and IORVBAR write in
`FUN_0001770c`, but it is reachable only from the boot-time diag loader with
a loaded `"diag"` image, not from a runtime data-only write. Recovery BPR
(`0x2102d0030` bit 0), hibernation `hibhack`/`IOHibernateState` policy hooks,
and system-sleep/resume all fail to provide an AP pre-lock execution input;
no exact-iBoot hibernation-image path or writable boot-mode field was found.
Historical methods (Yalu, KTRW/demote, checkm8/pongoOS, dmaFail/Gallium,
momentarius, Trigon, PAC/PPL/SPTM, JTAG) do not transfer to a runtime chain
through Linux MMU-on. No device flight recommended.
