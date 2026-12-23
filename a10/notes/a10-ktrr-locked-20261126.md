# A10 (iPhone 7): what KTRR locks and what it leaves free

Date: 2026-11-26. Static analysis only, no device touched.

Input: `build/kc/iphone7/19H422__iPhone9,3/kernelcache.release.iPhone9,1_3`
(iOS 15.8.8, xnu-8020.241.44, RELEASE_ARM64_T8010). All addresses are unslid
kernelcache addresses; add the KASLR slide on a live device.

Marks: **[B]** read in this binary (address given). **[S]** from public XNU
source, not checked in the binary. **[D]** from public documentation or
write-ups, not checked. **[I]** my inference from [B] facts.

Source used as a guide only: xnu-8020.140.41 `start.s`, `pinst.s`, `locore.s`;
xnu-6153.141.1 `start.s` (the last public version that still shows the KTRR
reset code). `amcc_rorgn.c` is not in any public tree I could fetch, so that
part is from the binary alone.

## Answer first

1. **The C\* design does not carry over to A10 as it is.** Two independent
   blocks, both visible in the binary:
   - The TTBR1 root table is allocated from a static pool inside
     `__DATA_CONST` (`0xfffffff0070b8000`), which is inside the locked range.
     Its empty slots cannot be filled after lockdown. **[B]**
   - XNU itself expects an instruction abort when EL1 executes one instruction
     outside the CPU range with the MMU on (the `ret` after the SCTLR write in
     `__LAST`), and has a dedicated handler for it. So foreign EL1 code outside
     the range should not run with the MMU on. **[B] for the handler, [S] for
     the reason, needs one live test (T1).**
2. With the MMU **off**, the CPU does execute code outside the CPU range: the
   reset path runs the `__LAST.__pinst` instructions after the lock is set, and
   `__LAST` is outside the CPU range. **[B]** But the only way to reach MMU-off
   is a core reset, and that lands in XNU's reset vector, which re-applies the
   lock before it reads any per-CPU data and then runs only Apple code.
3. There is no monitor: zero `smc`/`hvc` in any executable segment, CPACR is
   written directly, nothing reads the KTRR registers back, lockdown has one
   caller. Nothing checks kernel state periodically. **[B]**
4. Writable and usable: all kernel data, the L2 table under root entry 6 (if
   dynamic, see T3), all L3 tables for dynamic memory, TTBR0, TCR (in-range
   gadgets exist), CPACR.
5. **Update (section 8):** the per-core reset address is written and locked
   by iBoot (read in this build's iBoot). A core cannot be reset to an address
   of ours. What remains is the per-core halting-debug block, which this
   kernel maps and uses itself; whether the hardware honours it on a
   production phone needs live reads (R4 to R6 in section 8).

## 1. The locked range

There are two ranges, and they are not the same.

**AMCC range (`rorgn_begin`/`rorgn_end`, physical).** XNU does not compute it.
iBoot programs the lower/upper limit registers; XNU reads them back from every
aperture and plane, panics if they differ, and converts to physical addresses
**[B]** (`rorgn_stash_range`, `0xfffffff0072dabfc`):

```
72dacf4  ldr w17, [x16, x11]      ; lower-limit register
72dacfc  ldr w16, [x16, x15]      ; upper-limit register
72dad98  lsl x10, x10, x8         ; << page-size-shift
72dada4  add x10, x10, x12        ; + [0x7103650] (DRAM base)
72dadac  str x10, [x13, #0x930]   ; rorgn_begin = 0xfffffff0078bb930
72dadc4  str x8,  [x9,  #0x938]   ; rorgn_end   = 0xfffffff0078bb938
```

Register offsets, masks and values are not in the kernel. They come from the
device tree node `/chosen/lock-regs/amcc` (properties `aperture-count`,
`aperture-size`, `plane-count`, `plane-stride`, `aperture-phys-addr`,
`page-size-shift`, and `<name>-reg-offset/-mask/-value` for `cache-status`,
`lower-limit`, `upper-limit`, `enable`, `write-disable`, `lock`) **[B]**
(parser `0xfffffff0072daeb4`, table at `0xfffffff007103258`, zero in the file).
So the exact AMCC range, and whether it reaches beyond the kernel image, cannot
be read from the kernelcache. It must be read on the device (T2).

**CPU range (`ctrr_begin`/`ctrr_end`, physical).** From segment symbols **[B]**:

```
72dadcc  ldr x19, [x8, #0x770]    ; segLOWESTRO
72dadd4  bl  kvtophys
72dadf0  str x0, [x8, #0x340]     ; ctrr_begin = 0xfffffff007103340
72dadf8  ldr x19, [x8, #0x860]    ; segLASTB (vmaddr of "__LAST")
72dae1c  ldr x8, [x8, #0x878]     ; segSizeLASTDATACONST
72dae24  add x8, x0, ~x8          ; phys(__LAST) - size(__LASTDATA_CONST) - 1
72dae2c  str x8, [x9, #0x348]     ; ctrr_end   = 0xfffffff007103348
```

- First segment: `segLOWESTRO`, a run-time minimum (`0xfffffff0072df4bc`..`50c`,
  lowered again at `0xfffffff0072e1934`). Statically the lowest read-only
  segment is `__PRELINK_TEXT` `0xfffffff0052dc000`. The second lowering is
  where an iBoot-loaded region below the image (static trust cache,
  "EXTRADATA", strings at `0xfffffff00704ac37`) can be pulled in. **[B] that
  the lowering exists, [S] that it is the trust cache.** Read `ctrr_begin` to
  settle it (T2).
- Last byte: unslid VA `0xfffffff007817fff`, the end of `__KLD`.
- Inside the CPU range: `__PRELINK_TEXT`, `__PLK_TEXT_EXEC`, `__PLK_DATA_CONST`,
  `__TEXT`, `__DATA_CONST`, `__TEXT_EXEC`, `__KLD`.
- **Outside the CPU range but meant to be inside the AMCC range:**
  `__LASTDATA_CONST` (`0xfffffff007818000`) and `__LAST` (`0xfffffff00781c000`).
  **[B]** for the exclusion, **[S]** for "inside AMCC".
- Writable: `__KLDDATA` (`0xfffffff007820000`) and everything after it
  (`__DATA`, `__BOOTDATA`, `__PRELINK_DATA`, `__PRELINK_INFO`, `__LINKEDIT`).

Both bounds are stored in `__DATA_CONST`, so after lockdown they are themselves
read-only. `rorgn_begin/end` are in writable `__DATA` but are only used once.

Device tree, boot args, dynamic page tables: nothing in the kernel adds them to
either range. Whether iBoot's AMCC range includes them is T2.

## 2. The two mechanisms

**(a) AMCC lock.** `rorgn_lockdown` `0xfffffff0072db670`, called once, from
`machine_lockdown` at `0xfffffff0071f5b18`. **[B]** Order:

1. flush the data cache over the whole range (`bl 0xfffffff0071855dc`);
2. per aperture and plane, three optional register writes, in this order:
   `enable` (`72db730`), `write-disable` (`72db754`), `lock` (`72db778`);
3. then the CPU lock (below), `tlbi vmalle1is`, unmap the apertures;
4. `lockdown_done = 1` (`0xfffffff00787c6a4`, written at `0xfffffff0071f5b34`).

What the binary shows: the lock is a memory-controller register setting, done
once, never repeated on wake (single caller). What it protects against is
**[D]**: writes to the physical range from any bus master, until SoC reset.
A write shows up as an AMCC error interrupt (`AppleT8010PlatformErrorHandler`,
strings at `0xfffffff005939e09`). Since XNU does not re-lock after system
sleep, iBoot's wake path must do it **[I]**.

**(b) CPU lock.** Three registers, written at exactly two places **[B]**:

```
72db790  msr s3_4_c15_c2_3, x9    ; KTRR lower  = ctrr_begin
72db794  msr s3_4_c15_c2_4, x10   ; KTRR upper  = ctrr_end
72db79c  msr s3_4_c15_c2_2, x9    ; KTRR lock   = 1        (boot CPU, lockdown)

719045c / 7190460 / 7190468       ; same three writes     (every core reset)
```

No `mrs` of these registers exists anywhere in the image, so they cannot be
read back with existing code.

What the CPU enforces:

| Property | Evidence |
|---|---|
| Range is read-only at EL1 regardless of page tables | **[D]** only |
| Outside the range is not executable at EL1, MMU on | **[B]** handler at `0xfffffff007189430`, see section 3; reason **[S]** |
| Outside the range IS executable at EL1, MMU off | **[B]** reset path runs `__LAST` code after the lock |
| Registers cannot be changed after lock = 1 until core reset | **[D]**; **[B]** only that XNU rewrites them after each reset |
| EL0 | Nothing in the binary. User code obviously executes outside the range. **[D]**: the restriction is EL1 only |

Software adds one rule: `ml_static_protect` refuses any executable protection
once `lockdown_done` is set (`0xfffffff0072e9030`..`9044`, panic). **[B]**

## 3. Protected instructions

`__LAST.__pinst`, `0xfffffff00781c000`, 14 instructions **[B]**:

```
781c000  msr ttbr1_el1, x0 ; ret
781c008  msr vbar_el1, x0  ; ret
781c010  msr tcr_el1, x0   ; ret
781c018  msr sctlr_el1, x0 ; ret
781c020  msr spsel, #1     ; ret
781c028  msr s3_4_c15_c2_0, x0 ; ret
781c030  msr s3_4_c15_c2_1, x0 ; ret
```

The last two are set at every reset to `0x4455405566666677` and
`0x4545010167670101` (`0xfffffff007190408`..`42c`). They look like the
permission-remap registers publicly called APRR_EL1/EL0 **[D]**.

Each is reached through a thunk in `__TEXT_EXEC` (`0xfffffff0071944b0`..`5c4`)
that first compares the 8 bytes at the target with the expected instruction
pair and spins if they differ. All thunk callers are in the reset/start path
(`0xfffffff007190418`, `719042c`, `7194024`..`71940f8`, `71942d8`..`71943cc`,
`7194a0c`, `7194a3c`, `7194a44`, `7194dd0`). **[B]**

Other writes of the same registers in executable segments (full scan of
`__TEXT_EXEC`, `__PLK_TEXT_EXEC`, `__KLD`, `__LAST`) **[B]**:

| Register | Writes outside `__pinst` |
|---|---|
| TTBR1_EL1 | none |
| SCTLR_EL1 | none (one `mrs` at `0xfffffff0072ef93c`) |
| VBAR_EL1 | none |
| TCR_EL1 | 5, in the exception entry/exit code, e.g. `0xfffffff00718841c`, `0xfffffff0071899fc` (`msr tcr_el1, x18`, value built by `movk` just before) |
| CPACR_EL1 | 1, `0xfffffff0071943f8` (reset path, value `0x300000`) |
| TTBR0_EL1 | 6, clean gadget `0xfffffff007194a24`: `msr ttbr0_el1, x0; isb; ret` |
| MAIR_EL1 | 1, `0xfffffff007194348` |
| KTRR lower/upper/lock | the two sites in section 2 |

How the protection works **[B]+[S]**: `__LAST` is outside the CPU range, so
with the MMU on it is not executable. The proof in the binary is the SP1
synchronous vector code:

```
7189438  mrs x0, esr_el1
718943c  and x0, x0, #~0x3f
7189440  mov w1, #0x86000000       ; instruction abort, same EL
7189450  adrp x1, 0x781c000 ; add x1, x1, #0x1c   ; the ret after msr sctlr
7189458  sub x1, x1, x22 ; add x1, x1, x23        ; as a physical address
7189460  ccmp x0(elr), x1 ...
7189470  msr elr_el1, x30 ; eret                  ; resume at the caller
```

The `msr sctlr_el1` turns the MMU on, the next instruction (`ret`, still in
`__LAST`, at its V=P address) faults, and this handler returns to the caller.
The V=P bootstrap mapping at that moment covers `__TEXT_EXEC` and `__LAST`
with the same block entries (built at `0xfffffff007194280`), so the fault does
not come from the page tables **[I]**. The public source says it in words: the
page is "not executable at EL1 (due to KTRR)" (`check_ktrr_sctlr_trap`,
`locore.s`) **[S]**.

**Answer to the key question.**

- Can EL1 code outside the range run with the MMU on? XNU is built on the
  assumption that it cannot, and the handler above only makes sense if the
  hardware faults. Not proven for arbitrary pages from the binary: T1.
- Can such code write TTBR1/SCTLR/VBAR? If it could run, yes: nothing in the
  binary suggests a lock bit on these registers. The protection is only "no
  such instruction is executable". There is no check on the reset or wake path
  that validates TTBR1/VBAR/SCTLR afterwards (SCTLR is compared once against
  the constant just written, `0xfffffff0071943ec`).
- TCR, TTBR0 and CPACR can be written today with in-range gadgets.
- MMU off needs an SCTLR write, and the only one is in the non-executable
  page. So with the MMU on there is no path to MMU-off except a core reset.

## 4. Page tables

TCR **[B]**: constant `0x000000226519a519` (stored at `0xfffffff007103350`,
and built inline at `0xfffffff00718840c`). T0SZ = T1SZ = 25 (39-bit), 16K
granule on both halves, IPS 40-bit, TBI0. On exit to EL0 the kernel writes
`0x22651aa519` (T1SZ = 26), which hides the upper half of the root from user
mode (`0xfffffff0071899ec`).

With 16K pages and 39 bits the TTBR1 root is a level-1 table with **8 entries
of 64 GiB**. Index = `(va >> 36) & 7` (`ubfx x8, x19, #0x24, #3` at
`0xfffffff0072e07f8`). TTBR1 covers `0xffffff8000000000` upward.

Where the tables live **[B]** (`arm_vm_init`, `0xfffffff0072e0688` onward):

- Two allocators: static = bump pointer `ropage_next` (`0xfffffff007103750`)
  starting at `0xfffffff0070b8000`, the start of `__DATA_CONST.__const`, 14
  zero pages (up to `0xfffffff0070f0000`); dynamic = `avail_start`
  (`0xfffffff007103758`), ordinary RAM after the kernel.
- `invalid_tte` and **the TTBR1 root (`cpu_tte`, `0xfffffff007103760`; physical
  in `cpu_ttep`, `0xfffffff007124010`) are static** (`72e0774`..`72e07b4`).
- A loop gives every root entry of the static kernel region a **static** L2
  table (`72e0810`..`72e0874`).
- Afterwards root entries 6 and 7 get a **dynamic** L2 table if they are still
  empty (`72e1b94`..`72e1c98`).
- L3 tables for dynamic memory are dynamic (`72e1b3c`..`72e1b24`).
- The exception vectors are mapped a second time at `0xffffffc000000000`
  (root entry 4) and `0xffffff8000000000` (root entry 0)
  (`72e08b0`..`72e08d0`); VBAR on the warm path is `0xffffffc000000000`
  (`0xfffffff007194384`).

Root slots **[I]**: used 0, 4, 6, 7; no writer found for 1, 2, 3, 5. The kernel
image is in slot 7 (`0xfffffff0...`), so slot 7's L2 is static and locked.
Slot 6 (`0xffffffe0...`) is probably the dynamic one. Confirm with T3.

Consequences:

- The root is read-only after lockdown. Free root slots are useless.
- TTBR1 cannot be pointed elsewhere (section 3).
- New kernel-half mappings are possible only below an existing root entry
  whose L2 is writable (slot 6 if T3 confirms), or in dynamic L3 tables.
- The reset path loads TTBR1 from `cpu_ttep` in locked `__DATA_CONST`
  (`0xfffffff00719436c`), not from per-CPU data.

## 5. Reset and wake

**[B]** unless marked.

- Reset vector table: `LowResetVectorBase` `0xfffffff007190000` (`b 0x7190400`),
  in `__TEXT_EXEC`, inside both ranges.
- `0xfffffff007190400`: unlock OS lock, mask interrupts, write the two
  permission registers through `__pinst`, then:

```
7190434  ldr w17, [lockdown_done] ; cbz w17, .      ; spin if lockdown not done
7190444  ldr x17, [ctrr_begin]    ; cbz x17, .
7190454  ldr x19, [ctrr_end]      ; cbz x19, .
719045c  msr KTRR lower/upper ; mov x17, #1 ; msr KTRR lock
```

  The bounds come from locked memory. `lockdown_done` is writable, but zero
  only makes the core spin.
- Then the per-CPU reset handler is read from writable CPU data
  (`[x21, #0xb8]`) and **compared against two fixed addresses**
  (`0xfffffff007194000` and `0xfffffff00719400c`); anything else spins
  (`71904b8`..`71904e4`).
- The start path up to MMU-on (`0xfffffff0071942c4`..`71943cc`) keeps the link
  register in `x1`/`x19`, uses no stack, and takes TCR, TTBR1 and the SCTLR
  value from locked memory or constants. I found no branch target taken from
  writable memory in that window.
- No region check (no hash, no compare of the range contents) runs on reset or
  wake.
- Idle: one of the two accepted handlers is the idle-resume one, so cores lose
  their state in deep idle and come back through the reset vector each time.
- Who programs the hardware reset address: not XNU. The sleep path computes the
  physical address of `LowResetVectorBase` and passes it to
  `0xfffffff007194d44`, which ignores it. No other reference exists. So iBoot
  sets it **[I]**; whether it is locked is not visible here (T4).

Meaning for us:

- A second core cannot be taken "cold" through XNU's own start path: it gets
  the lock before anything else and then only runs code inside the range.
- Sleep under a foreign kernel: any core that loses power re-enters XNU's
  reset vector (if the reset address is locked), with XNU's page tables from
  `cpu_ttep`. A foreign kernel would have to forbid every state-losing idle
  and system sleep, or own the reset address.
- A core whose reset address we control would start with the KTRR registers
  clear **[I]** (XNU rewriting them on every reset implies they do not
  survive). The AMCC lock would still hold; Linux would only need to leave
  that RAM reserved.

## 6. Differences to KPP

- **No monitor.** `smc`: 0, `hvc`: 0 in `__TEXT_EXEC`, `__PLK_TEXT_EXEC`,
  `__KLD`, `__LAST` (three byte patterns in non-executable `__PRELINK_TEXT`
  are data). **[B]**
- **CPACR** is written once per reset, directly (`0xfffffff0071943f8`), no trap
  round trip. FP use cannot trigger a check. **[B]**
- **Nothing periodic.** Lockdown has one caller; the KTRR registers are never
  read; I found no code that hashes or compares the range. **[B]** for the
  first two; the third is "not found", not "proven absent".
- **What KPP checked and KTRR cannot:** KPP validated register state (TTBR1,
  VBAR, ...) and hashes after the fact. KTRR checks nothing afterwards; it
  makes the range immutable and everything else non-executable. Data-only
  changes outside the range are never looked at.
- **What KTRR blocks and KPP did not:** running our own EL1 code at all.

## 7. Verdict

**Carries over unchanged**

- Entry from a jailbroken, running iOS with kernel read/write/call.
- Leaving every protected page and register untouched; reserving the locked
  RAM in the Linux memory map.
- Placing the Linux image and its page tables in ordinary RAM.

**Easier than A8/A9**

- No EL3 monitor, no periodic check, no CPACR trap. Once a core runs our code
  with the lock clear, nothing can interrupt it.
- TCR, TTBR0, CPACR are reachable with existing in-range instructions.

**Blocked by KTRR**

- "Linux in empty TTBR1 root slots": the root is locked (section 4).
- Any Linux code at EL1 on a core that has the lock set and the MMU on
  (section 3, pending T1).
- Switching TTBR1/VBAR/SCTLR from a locked core: no reachable instruction.
- Getting a core MMU-off under our control through XNU's reset path
  (section 5).

**The one route that would still satisfy KTRR** (corrected by section 8): a
core that comes out of reset and is stopped by halting debug before it writes
the lock registers, then continued at our address. The reset address itself is
locked, so "reset to our address" is closed.

**Live measurements (jailbroken iPhone 7, same build; add the slide)**

- **T2, ranges (reads only).**
  - 2 x u64 at `0xfffffff007103340` (ctrr_begin, ctrr_end)
  - 2 x u64 at `0xfffffff0078bb930` (rorgn_begin, rorgn_end)
  - u32 at `0xfffffff00787c6a4` (lockdown_done, expect 1)
  - u64 at `0xfffffff007103650` (DRAM base), u64 at `0xfffffff007103770`
    (segLOWESTRO)
  - 0x100 bytes at `0xfffffff007103258` (lock-regs table: aperture count/size,
    plane count/stride, aperture physical addresses at +0x10, cache-status at
    +0x90, page-size-shift at +0x9c, then lower-limit, upper-limit, enable,
    write-disable, lock as offset/mask/value triples)
  - from userspace: device tree `/chosen/lock-regs` and `/chosen/memory-map`
    (Kernelcache, DeviceTree, BootArgs, TrustCache ranges) to compare with the
    two ranges.
- **T3, page tables (reads only).**
  - u64 at `0xfffffff007124010` (cpu_ttep), u64 at `0xfffffff007103760`
    (cpu_tte)
  - 8 x u64 at the address in cpu_tte (the root). For each non-zero entry,
    compare its table address with [ctrr_begin, ctrr_end]: inside = locked.
  - u64 at `0xfffffff007103750` (static pool high-water mark).
- **T4, reset address.** Superseded by R1 to R3 in section 8 (the register is
  at `reg-private` + 0x40000, not at `cpu-impl-reg`).
- **T1, execution outside the range (will panic if KTRR works as described).**
  Pick a kernel data page mapped by a dynamic L3 table, write `0xd65f03c0`
  (`ret`) at its start, clear PXN (bit 53) in its L3 entry, flush the TLB, call
  the address through the kernel call primitive. Returns = EL1 can execute
  outside the range. Panic with an instruction abort at that address = blocked.
  Run it last; it costs a reboot and a re-jailbreak.

The debug-halt route is covered in section 8.

## 8. Reset route

Added 2026-11-26, second pass. Extra input: this build's iBoot
(`iBoot.d10.RELEASE.im4p`, iBoot-7459.140.15), fetched with `ipsw download
ipsw --pattern` and decrypted with the public wiki keys (`ipsw download keys`
has them for 19H422). Decrypted copy: `build/kc/iphone7/iboot/iboot.bin`
(0.5 MB). iBoot addresses below are file offsets in that image, marked
**[iB]**. Public sources used: pongoOS `src/boot/patches.S` and
`src/drivers/recfg/recfg_soc.c`, our m1n1 `src/smp.c`.

### Answer first

- **The reset address is locked. "Reset a core to our address" is closed.**
  iBoot writes `(entry & ~0xfff) | 1` to `0x202050000` and `0x202150000` (one
  register per core) and checks the read-back; bit 0 is the lock. **[iB]** for
  the write, **[D]** for "bit 0 locks until reset". XNU never writes it.
- **Nothing before the lock is steerable.** On the reset path the only
  writable input read before the three lock writes is `lockdown_done`, and
  zero just spins. **[B]**
- **After the lock, the first writable inputs are the two stack pointers**
  (still MMU off). That gives control only as return-oriented execution inside
  locked code. **[B]**
- **Nothing in the image runs code from writable memory at EL1 by design.**
- **One candidate route remains: halting debug.** This kernel maps each
  core's external debug block and contains the code that halts another core
  through it and feeds it instructions. **[B]** If the hardware honours a halt
  request on a production phone, a core can be stopped at its first
  instruction after reset, before the lock is written, and continued at our
  address. That it works at reset on this SoC and iOS is **[D]/unknown** and
  is what the live reads R4 to R6 decide.
- If debug is dead as well, I see no route on A10 that leaves KTRR unarmed on
  a core. Then A10 needs a boot-time entry (checkm8), not a warm one.

### 8.1 The reset address register

- Location **[D]**, consistent with **[iB]** and **[B]**: `reg-private` of the
  CPU node + 0x40000. On T8010: cpu0 `0x202050000`, cpu1 `0x202150000`. Bits
  [35:11] address, bit 0 lock.
- iBoot **[iB]**: one function, one caller, lock argument fixed to 1.

```
5ba4  and x8, x0, #0xfffffffffffff800 ; mov w9, w1 ; orr x20, x8, x9
5bc4  adr x21, 0x6ed48          ; table: 0x202050000, 0x202150000
5bd8  str x20, [x22] ; ... ldr x8, [x22] ; and x8, x8, #0xfffffffff
5bec  cmp x8, x20 ; b.eq next   ; else panic
5c10  mov w1, #1 ; b 0x5ba4     ; the only entry used
17a64 and x0, x8, #0xfffffffffffff000 ; bl 0x5c10   ; boot-prep for the kernel
```

  Just before, the same boot-prep sets and verifies bit 0 of `0x200000794`
  (a memory-controller lock, `17a3c`..`17a54`).
- XNU **[B]**: no code matching the write (no `and ..., #~0x7ff` in any
  executable segment); `ml_arm_sleep` (`0xfffffff0072dc590`) computes the
  physical address of `LowResetVectorBase` and passes it to
  `0xfffffff007194d44`, which ignores it. So this kernel relies on iBoot's
  value.
- Wake from system sleep **[D]**: the register is rewritten, with the lock
  bit, by the SoC's reconfig sequence that iBoot stores in AOP SRAM and locks
  (A10: table pointer `0x210000100`, lock range `0x21000011c`, lock set
  `0x210000120`). pongoOS has to patch both iBoot and that sequence for this
  reason.

### 8.2 How a core is reset on this SoC

All **[B]** unless marked.

- **Power-down:** `0xfffffff007194d44`. With argument 1 it sets fields in
  `s3_5_c15_c6_0` (deep sleep), then always sets bits 25:24 of
  `s3_5_c15_c5_0` (allow power-down) and executes `wfi` in a loop. These are
  system registers written from inside the locked range. Callers: the sleep
  path `ml_arm_sleep`, for the boot core and for the other core
  (`0xfffffff0072dc640` onward).
- **Before that**, `ml_arm_sleep` writes `0xc5acce55` to debug block + 0xfb0
  (lock access) and 0 to + 0x310 (power-down/reset control)
  (`72dc618`..`72dc62c`, `72dc674`..`72dc684`).
- **Start of the second core:** `PE_cpu_start` (`0xfffffff007784680`) is a
  virtual call into the platform CPU driver. The register write that powers
  the core is in a kext, not located. **[D]** (m1n1): PMGR "cpu start" block,
  write `1 << core` at + 0x8, after a status bit at + 0x4.
- **State after reset:** EL1 (no EL3 on A10, owner-confirmed), MMU off, at the
  locked address = `LowResetVectorBase` `0xfffffff007190000` (physical),
  KTRR registers clear **[I]**.
- **Can we cause a reset?** Yes: `ml_phys_write_*` (`0xfffffff0072e2cfc`..)
  and `ml_io_map` (`0xfffffff0072e8abc`) are callable, so the PMGR start/stop
  bits are reachable; and every system sleep resets both cores.
  **With an address we choose? No** (8.1).

### 8.3 Behind the locked reset vector

Order on a reset core **[B]**:

| Step | Address | Input | From |
|---|---|---|---|
| 1 | `7190434` | `lockdown_done` | writable; zero = spin |
| 2 | `7190444`, `7190454` | range bounds | locked `__DATA_CONST` |
| 3 | `719045c`..`7190468` | **lock written** | |
| 4 | `719047c`..`7190494` | CPU data pointer, matched by MPIDR | table pointer locked, table and CPU data writable |
| 5 | `71904b0`..`71904d4` | reset handler | writable, must equal one of two addresses |
| 6 | `719404c`, `7194060` | SP_EL1, SP_EL0 from CPU data + 0x28, + 0x18 | **writable, first free input** |
| 7 | `71942c4`..`71943cc` | TCR, TTBR0/1, VBAR, SCTLR | locked memory or constants |
| 8 | `7194484` | `ret` to `0xfffffff0072ded70` or `0xfffffff0072deba0` | fixed by the handler |
| 9 | C code | stack contents, CPU data function pointers | writable |

No writable input is used before step 3 except step 1. From step 6 on we
choose the stacks, so the first function return that loads its address from
the stack is ours, but by then the lock is on and the MMU comes on in step 7:
control exists only inside locked code.

### 8.4 The AMCC side

With a core running our code (MMU off or own tables, KTRR unarmed on it):

- The AMCC range stays read-only for every master **[D]**. Nothing else is
  enforced on that core. Linux marks the range reserved and never writes it;
  a write raises the AMCC error interrupt.
- A core still running XNU keeps its own lock. It notices nothing as long as
  the stolen core is offline from XNU's point of view (otherwise cross-calls
  time out and it panics) and XNU's memory is not reused under it. Simplest:
  stop that core for good (halt it through its debug block) once Linux is up
  on the other one.
- Any state-losing idle or system sleep sends the core back through the
  locked reset address into XNU's vector, which arms the lock and then needs
  XNU's data intact. Linux must use only state-retaining idle and must not
  enter system sleep through the stock path.

### 8.5 Alternatives

**(a) EL0 only:** not an option (given).

**(b) Both cores through a full sleep/wake.** The wake path does not pass
through code of ours: reset address and memory-controller setup are replayed
from the locked reconfig sequence **[D]**, then both cores enter XNU's vector.
Settled by R3 (is the AOP SRAM lock set). Expected: set.

**(c) Code run from writable memory at EL1 by design.** None found **[B]**:

- `__KLD` (`0xfffffff007814000`) and `__hib_text` (`0xfffffff007180000`) are
  inside the CPU range; `__KLDDATA` is data.
- All kext code is prelinked inside the range (`__PLK_TEXT_EXEC`).
- `ml_static_protect` refuses execute permission after lockdown
  (`0xfffffff0072e9030`).
- The only out-of-range instructions are `__pinst`, run with the MMU off.

**(d) Halting debug.** What the binary shows **[B]**:

- Per CPU, `0xfffffff0072dc0b8` onward maps three pages from the physical
  base in CPU data + 0x1c0 (`reg-private`): base + 0 into CPU data + 0x1a0,
  base + 0x20000 into + 0x1b0, base + 0x30000 into + 0x1b8, and writes
  `0xc5acce55` to + 0xfb0 of the first two (unlock). So on cpu0, with base
  `0x202010000` **[D]**: debug block `0x202010000`, halt register block
  `0x202040000`, reset address `0x202050000`.
- `0xfffffff0072dd4b8`: halt another core. Writes `0x80000000` to the
  register at CPU data + 0x1b8, waits for bit 28 with a timeout.
- `0xfffffff0072dd62c`: halt and read state. Unlocks + 0xfb0, halts, refuses
  if bit 5 of debug block + 0x314 (OS lock status, see section 11) is set, then builds instruction words
  `0xd513....` and feeds them to the halted core.
- CPU data per core: `[0xfffffff00787c968 + 16*cpu + 8]` (`72dd64c`).

So the interface is mapped and used by the stock kernel. Not visible in the
binary: whether the halt is honoured on a production-fused phone, and whether
it holds a core at its first instruction after reset. Both were shown
publicly for A11 **[D]**; for A10 on 15.8.8 unknown. Standard register
offsets in the debug block **[D]**: 0x024 control (reset catch), 0x084
instruction, 0x088 status, 0x090 restart control, 0x310/0x314 power control
and status, 0xfb0/0xfb4 lock access/status, 0xfb8 authentication status.

The route, if it works:

1. cpu0 (XNU, through kernel calls) arms the halt on cpu1.
2. cpu1 is reset (taken down and started again).
3. cpu1 stops at `LowResetVectorBase`, before `719045c`.
4. Through the instruction register: set the resume address to our entry,
   leave debug state.
5. cpu1 runs our loader at EL1, MMU off, lock registers never written.
6. From cpu1: halt cpu0 for good, or cycle it the same way for two cores.

Open: how to take cpu1 down and up cleanly under a running XNU (step 2).

### 8.6 Live tests, harmless first

Device-tree values first, because every physical address below is **[D]**.

| # | Step | Read / action | "Locked" | "Free" |
|---|---|---|---|---|
| R0 | device tree | `/cpus/cpu0`, `cpu1`: `reg-private`, `cpu-impl-reg`, `cpu-uttdbg-reg`, `coresight-reg`; `/chosen/lock-regs` | `reg-private` = `0x202010000`, `0x202110000` | other values: recompute all below |
| R1 | reset address cpu0 | u64 at phys `0x202050000` (map with `ml_io_map`, then read) | bits [35:12] = physical page of `0xfffffff007190000`+slide, bit 0 = 1 | bit 0 = 0 |
| R2 | reset address cpu1 | u64 at phys `0x202150000` | same | bit 0 = 0 |
| R3 | reconfig lock | u32 at phys `0x210000120`, `0x21000011c`, `0x210000100` | `...120` non-zero | zero |
| R4 | CPU data | u64 at `[0xfffffff00787c968 + 16*cpu + 8]`, then u64 at + 0x1a0, + 0x1b0, + 0x1b8, + 0x1c0 | | all four non-zero = blocks mapped |
| R5 | debug status | through the + 0x1a0 mapping: u32 at + 0xfb8, + 0xfb4, + 0x314, + 0x088 | + 0xfb8 bits [1:0] != 3 (invasive debug off), or + 0x314 bit 5 set | bits [1:0] = 3, bit 5 clear |
| R6 | halt register | u64 at the + 0x1b8 mapping (read only) | reads as zero and R7 fails | readable |
| R7 | halt cpu1 for a moment (first write) | from cpu0: call `0xfffffff0072dd4b8`+slide with (1, timeout); returns 0 = bit 28 seen; then write 0 to release | returns -1 (timeout) | returns 0 |
| R8 | write probe on the reset address | only if R1 shows bit 0 = 0: write the same value back, read | n/a | value stays |
| T1 | execute outside the range | as in section 7 | panic | returns |

R0 to R6 are reads. R7 stops a running core briefly and can panic the phone
(watchdog or cross-call timeout) if the release write fails; run it after
everything above. T1 stays last.

Decision: R1/R2 "locked" (expected) plus R5/R7 "free" means the debug route
is worth building. R5 or R7 "locked" means no warm route on A10 from what the
binaries show.

### 8.7 Is there a lock on the debug route? (third pass)

**What the binaries show**

- **XNU only maps the halt registers on development-fused devices.** The
  mapping code tests one byte, `0xfffffff0078bb948`, before mapping the debug
  block (CPU data + 0x1a0) and the halt register block (+ 0x1b8)
  (`0xfffffff0072dc0d8`, `72dc15c`). The byte is set to 1 in exactly one
  place, `0xfffffff0072dc7e8`, and only if the device-tree property
  `effective-production-status-ap` is 0 (`72dc7a0`..`72dc7dc`). **[B]** On a
  retail phone it is 1, so both pointers stay null and the halt routine
  returns -5 at `72dd4d0`. Public source calls these "debug-only registers on
  production chips" **[S]**. This corrects 8.5 (d): the code exists, but on a
  retail phone XNU never touches these registers.
- **The halt routine is the panic path** ("Attempting to forcibly halt cpu
  %d", callers `0xfffffff0072eb660`, `72eb7d8`). **[B]**
- **iBoot writes no debug lock.** No access to the per-core debug blocks
  (`0x2020[1-4]0000`, `0x2021[1-4]0000`) found by literal and immediate scan;
  the only per-core block it touches is + 0x50000 (reset address). It does
  publish `debug-enabled` and the production-status properties. **[iB]**
- **iBoot's sleep sequence re-locks the reset address.** The function at
  iBoot `0x19014` builds the wake sequence with the reset-address writes for
  both cores, final value `| 1` (`19170`..`191a8`). **[iB]** This confirms
  8.5 (b) from the binary.

**What follows**

- There is no software lock to find or avoid. If the route is closed, it is
  closed in hardware by the production fuse (debug authentication), and
  Apple's own kernel behaves as if it is.
- R4 will show null pointers on a retail phone. Map the blocks ourselves with
  `ml_io_map`: cpu0 `0x202010000` (debug) and `0x202040000` (halt), cpu1
  `0x202110000` and `0x202140000`, after R0 confirms `reg-private`.
- R5 is the deciding read: debug block + 0xfb8 (authentication status), bits
  [1:0] = 3 means invasive debug enabled; anything else means the halt
  request is ignored unless the Apple halt register is not gated by it, which
  only R7 (done by hand: write `0x80000000` to the halt block, poll bit 28)
  can show.

**Estimate:** about one in four that it works on a retail iPhone 7, low
confidence. Against: Apple's kernel skips these registers on production
hardware. For: no software lock exists, and the same mechanism was publicly
reported working on retail A11 phones (from memory, not re-checked). No public
report for A10 that I know of.

## 9. Published KTRR weaknesses versus 19H422

Added 2026-11-26, fourth pass. Sources read (fetched today):

- Siguza, "KTRR": <https://siguza.github.io/KTRR/>
- Brandon Azad, "KTRW: The journey to build a debuggable iPhone":
  <https://googleprojectzero.blogspot.com/2019/10/ktrw-journey-to-build-debuggable-iphone.html>
- KTRW source: <https://github.com/googleprojectzero/ktrw>
  (`ktrw_kext_loader/ktrr/ktrr_bypass.c`, `ktrr_bypass_parameters.c`, README)
- yalu102: <https://github.com/kpwn/yalu102> (`yalu102/jailbreak.m`, README)
- pongoOS `src/boot/patches.S`, `src/drivers/recfg/recfg_soc.c` (local copy)
- Device tree of this build, `DeviceTree.d101ap.im4p`, decoded with
  `ipsw dtree` (kept as `build/kc/iphone7/dt/d101.json`), marked **[DT]**.

Not fetched: the "Fried Apples" slides, and any source of the iPhone 7 part
of the 10.1.1 jailbreak. The yalu102 repository does not contain it: its
README lists the iPhone 7 only as "planned", and `jailbreak.m` is the A7 to A9
(KPP) path. The 10.1.1 mechanism below is therefore from Siguza's and Azad's
descriptions, not from code.

### Answer first

1. **The 10.1.1 bypass is closed in this build, both halves.** **[B]**
2. **KTRW is the only published technique whose precondition is not visibly
   closed.** It is hardware (debug registers honoured on a retail phone), not
   a kernel bug, so no iOS version fixed it. Azad tested A10 and reports the
   registers "only partially functional" there, at an address
   (`0x202210000`) that is in neither this build's device tree nor iBoot nor
   pongoOS. That statement is the main reason for doubt.
3. **This build's device tree names the halt register itself.** Node
   `/arm-io/cpu-debug-interface`, property `light-em-up`: write `0x80000000`
   to `0x202040000`, wait for `0x10000000`; same for `0x202140000`. **[DT]**
   Those are exactly `reg-private` + 0x30000, halt bit 31, acknowledge bit 28,
   as in the kernel routine. A stock driver, `AppleARMLightEmUp`, consumes
   that property, but only when the `light-em-up` boot-arg is set (section
   10.2), so it says nothing about retail hardware. **[B]** On T8010 the base is `0x202010000` (cpu0) and
   `0x202110000` (cpu1); this resolves the conflict in favour of section 8.7.
4. **Our variant needs less than KTRW:** halt a running core, set its PC,
   restart. No halt-at-reset, no single-step, no data-register transfer.
5. **No variant without a halt.** A core parked in the `lockdown_done` loop
   cannot be moved by anything except a debug request or a reset.
6. Revised estimate for the debug route on a retail iPhone 7: about one in
   three. Up from 8.7 because KTRW mapped the registers itself on retail A11
   (the kernel skipped them there too) and because of the device-tree
   evidence; held down by Azad's negative A10 result.

### 9.1 The published techniques

| | 10.1.1 (Luca Todesco) | KTRW (Brandon Azad) |
|---|---|---|
| SoC | A10, iOS 10.0 to 10.1.1 | A11 only; iOS 12.1.2 to 13.3 tested |
| Half 1 | Reset path read the kernel's virtual/physical base from the boot-args struct, which was writable: control flow after every reset (after the lock, MMU on) | Debug halt register bit 29: core enters debug state at its first instruction after reset |
| Half 2 | Off-by-one in the lock code left `__LAST.__pinst` inside the executable range, so `msr ttbr1_el1, x0` stayed executable with the MMU on | Single-step the reset vector; change `x17` so the lock is skipped; replace `x0` before `msr ttbr1_el1` |
| Result | New TTBR1 with remapped, writable `__DATA_CONST`; code stayed read-only | Lock never written on that core; own page tables; kexts loadable |
| Fix | iOS 10.2: boot args moved to read-only memory; range end corrected | None in software. Reported as Project Zero issue 1900; neither side classed it a vulnerability. "Do not appear accessible on A12" |

Also public, not a weakness: iBoot sets and locks the reset address and the
sleep sequence (pongoOS has to patch both at boot; section 8.1). Siguza's
remaining list is hardware fault injection and boot-chain code execution.

### 9.2 10.1.1 versus this build

- **Boot args on the reset path:** read from `0xfffffff007103370`
  (`adrp x20` at `0xfffffff0071904a8`), then `[x20, #8]` and `[x20, #0x10]`
  at `0xfffffff00719402c`. That address is in `__DATA_CONST`: locked. **[B]**
- **Range end:** `ctrr_end` = phys(`__LAST`) - size(`__LASTDATA_CONST`) - 1,
  computed once (`0xfffffff0072dae1c`..`2c`), stored in locked memory, and
  used unchanged by the reset vector (`7190454`, `7190460`). `__pinst` is
  outside. **[B]** The vector code that expects the fault on the `ret` after
  `msr sctlr_el1` (`0xfffffff007189430`) is the visible consequence.
- **Writable data before the lock:** only `lockdown_done`, zero = spin
  (section 8.3). The old "zero bounds = skip the lock" branch is gone: zero
  bounds also spin (`cbz x17, .` at `7190448`, `cbz x19, .` at `7190458`).
- **After the lock:** stacks and CPU data are still writable, as in 10.1.1,
  so return-oriented control after each reset still exists. Without an
  executable TTBR1/SCTLR write it changes nothing.

Closed.

### 9.3 KTRW in detail

**Register sequence, from `ktrr_bypass.c`** (`ED` = `cpu_regmap_paddr` + 0,
`UTT` = + 0x30000; KTRW maps both itself with `ml_io_map` when the kernel's
pointers are null, which they are on retail hardware):

1. Read `ED+0xfb4` (lock status); write `0xc5acce55` to `ED+0xfb0`; require
   bit 1 of `ED+0xfb4` clear.
2. Write `1<<29` (halt after reset) to `UTT+0` as a 64-bit write.
3. Poll `ED+0x314` until bit 4 (halted). Nothing forces the reset; a helper
   thread makes load uneven so cores idle-reset on their own.
4. Write 0 to `ED+0x300` (OS lock).
5. Execute an instruction: write it to `ED+0x084`; poll `ED+0x088` for bit 24
   (done) or bit 6 (error; then write `1<<2` to `ED+0x090`).
6. Read `Xn`: execute `0xD5130400|n` (`msr dbgdtr_el0, xn`), read `ED+0x080`
   (high) and `ED+0x08c` (low). Write `Xn`: write high to `ED+0x08c`, low to
   `ED+0x080`, execute `0xD5330400|n`.
7. Read PC: `mrs x7, dlr_el0` (`0xD53B4527`), then read `x7`.
8. Single-step: `ED+0x024` = `1<<2`; each step = write `1<<30` (restart) to
   `UTT+0`, wait `ED+0x314` bit 11, then bit 4 again.
9. At `cbz x17, Lskip_ktrr` set `x17 = 0`; at `msr ttbr1_el1, x0` replace
   `x0`; stop at `msr sctlr_el1, x0`.
10. `ED+0x024` = 0; write `(1<<30)|(1<<26)` to `UTT+0` (restart, and keep the
    core from resetting while plugged in and awake).

Facts from the post: authentication status `ED+0xfb8` read `0xf` on A11; in
debug state on A11, MSR/MRS execute but load/store do not; the architecture
has no restart through the debug block, the halt register provides it.

**Everything the sources say about A10:** one sentence in the post (quoted in
the task; "partially functional", `0x202210000`, "differs from the device
tree", "might work perfectly under some slight variation ... or if they are
first configured using some proprietary mechanism"). The source has no A10
parameters and no A10 comment: `ktrr_bypass_parameters.c` covers iPhone10,1
and iPhone10,6 only.

**The address conflict.** For T8010 four independent sources agree:

| Source | cpu0 | cpu1 |
|---|---|---|
| **[DT]** `reg-private` / `coresight-reg` (size 0x40000) | `0x202010000` | `0x202110000` |
| **[DT]** `cpu-impl-reg` | `0x202050000` | `0x202150000` |
| **[DT]** `light-em-up` halt register | `0x202040000` | `0x202140000` |
| **[iB]** reset address table | `0x202050000` | `0x202150000` |
| **[B]** kernel maps `reg-private` + 0, + 0x20000, + 0x30000 | | |

`0x202210000` appears nowhere. `0x202200000` is the CPU cluster frequency
block on this SoC (our m1n1 `cpufreq.c`), and on A10X the third core's blocks
start at `0x202200000` (pongoOS table). Azad's own remark that his address
"differs from the device tree" fits a probe at a wrong or secondary base. I
cannot tell which from here. Consequence: his "partially functional" may
describe a different block from the one the device tree names. Test the
device-tree base first, his second.

**A T8010 port, what differs**

| Item | A11 in KTRW | T8010, this build |
|---|---|---|
| `CpuDataEntries` | per build | `0xfffffff00787c968`, 16 bytes per entry, pointer at + 8 **[B]** |
| CPU data: block base, debug map, halt map | 61, 57, 60 (x8) | + 0x1c0, + 0x1a0, + 0x1b8 **[B]** |
| `ml_io_map` | per build | `0xfffffff0072e8abc` **[B]** |
| 32-bit read / write gadgets | `ldr w0,[x0];ret` / `str w1,[x0];ret` | `0xfffffff0071dd09c` / `0xfffffff0071dd158` **[B]** |
| Skip the lock | set `x17 = 0` at the `cbz` | not possible that way (zero spins); set PC instead |
| Cores | 6, idle-reset often | 2 logical (4 physical, two per logical core **[DT]** `hurricane-zephyr`, halt-all mask `0xf`) |

### 9.4 What "partially functional" could mean, and what we need

Our variant: cpu1 is parked at `0xfffffff007190438` (MMU off, lock unwritten,
OS lock already cleared by the vector's first instruction at `7190400`).

| Step | Registers | KTRW needs | We need |
|---|---|---|---|
| Unlock block | `ED+0xfb0`, `ED+0xfb4` | yes | yes |
| Halt at reset | `UTT+0` bit 29 | yes | no |
| Halt a running core | `UTT+0` bit 31, ack bit 28 | no | **yes (a)** |
| Halted status | `ED+0x314` bit 4 | yes | useful |
| Execute instruction | `ED+0x084`, `ED+0x088` | yes | **yes (b)** |
| Data transfer | `ED+0x080`, `ED+0x08c` | yes | no |
| Single-step | `ED+0x024` | yes | no |
| Restart | `UTT+0` bit 30 | yes | **yes (c)** |

Fallbacks:

- **Data transfer missing, execution works:** build the entry address in a
  register with `movz`/`movk` through the instruction register, then
  `msr dlr_el0, xN`. No transfer registers needed. This is why (b) is weaker
  than KTRW's requirement.
- **Execution works, restart missing:** no fallback found. A halted core
  cannot run the kernel from the instruction register (load/store do not
  execute on A11). The architectural restart goes through the cross-trigger
  block, which XNU's source calls absent on production chips **[S]**.
- **Halt works, execution fails:** useless for us; the core can only be
  released where it stopped.
- **Halt of a running core fails, halt-at-reset works:** fall back to KTRW's
  order (arm bit 29, reset cpu1), then set PC and restart. Parking is then
  unnecessary.
- **Block reads as zero or faults while the core is powered down:** expected
  for a power-gated core; all reads must be done on a core that is running or
  parked. This alone could explain "partially functional" on a two-core SoC
  where the probing core and the probed core swap physical cores under load.
- **Reads need a wake request first:** `ED+0x310` (power control). The stock
  kernel writes 0 there before sleep (`0xfffffff0072dc62c`); writing bit 3
  (power-up request) before probing is the "slight variation" to try.

### 9.5 A variant with no halt?

No. State of a core parked at `7190438` **[B]**:

- Instructions executed so far: `msr oslar_el1, xzr`; `msr daifset, #0xf`;
  two permission-register writes through `__pinst`; one load of
  `lockdown_done`. The loop is `cbz w17, .` with no reload.
- All four interrupt classes are masked; nothing in the loop can fault.
- VBAR has not been written yet (first write is `7194024`, after the loop),
  so even an unmasked exception would go to the reset value, not to us; the
  only VBAR write is in `__pinst`.
- A watchdog resets the SoC. A debug request is the halt. A core reset
  restarts the same path.

No other core can change `w17` or the PC of the parked core except through
its debug block.

### 9.6 "Configured using some proprietary mechanism" on T8010

What the device tree and binaries show beyond the per-core blocks:

- **[DT]** `/arm-io/cpu-debug-interface`:
  - `cpu_halt`: block `0x202f50000`, offset `0xb0`, value `0xf`. A second,
    SoC-level halt for all four physical cores.
  - `enable_trace` / `enable_alt_trace`: `0x202f50000` + 0x50 =
    `0x8200c000`, then writes of `5` and `0x1080003` at offset 8 of the halt
    block. `trace_halt`: `0x1080001` at the same place, per core.
  - `light-em-up`: the per-core halt and acknowledge described above.
- **[B]** `AppleARMLightEmUp` (strings at `0xfffffff0052e6a80` onward,
  reference at `0xfffffff00599331c`) panics at start if `light-em-up` is
  missing; two more kexts reference the property name. When it is triggered
  on a retail phone was not traced.
- **[B]** The kernel reads the `cpu-debug-interface` node at
  `0xfffffff0077ded80`; what gates its use was not determined.
- **[iB]** iBoot writes nothing in the per-core debug blocks (section 8.7).
  It does not need to for a hardware fuse.
- **[DT]** The IPSW device tree has `effective-production-status-ap` = 0 as a
  placeholder; iBoot fills it at boot. On the phone it will read 1.

Candidates for the "mechanism", in order: the trace-enable write at
`0x202f50050`; the power-up request at `ED+0x310`; the SoC-level halt at
`0x202f500b0`. I did not fetch an A11 kernelcache: the kernel code is the same
XNU routine on both, and the difference Azad saw is in hardware or in the
device tree, so an A11 device tree would be the useful comparison, not the
kernel. Not done.

### 9.7 Ranking and live plan

| Rank | Candidate | Status | Deciding read |
|---|---|---|---|
| 1 | Park cpu1 in the `lockdown_done` loop, halt, set PC, restart | open, about one in three | D3 then D6 |
| 2 | KTRW order: halt at reset (bit 29), set PC, restart | open, same hardware question; fallback if a running core cannot be halted | D7 |
| 3 | Range mismatch (CPU range not inside AMCC range) | unlikely | T2 |
| 4 | 10.1.1 (writable boot args + executable `__pinst`) | closed **[B]** | none |
| 5 | Reset address, sleep sequence | closed **[iB]** | R1 to R3 confirm |

Live plan. All addresses physical; map each 0x1000 block once with
`ml_io_map` (`0xfffffff0072e8abc`+slide); 32-bit reads through
`0xfffffff0071dd09c`+slide, 32-bit writes through `0xfffffff0071dd158`+slide.
cpu1 values in brackets. Do every step on base A = `0x202010000`
[`0x202110000`] first; repeat D1 to D3 on base B = `0x202210000`
[`0x202310000`] only for comparison.

| # | Action | Works | Dead |
|---|---|---|---|
| D0 | Read `/cpus/cpu0`, `cpu1` `reg-private` and `/chosen/effective-production-status-ap` from the live tree | `0x202010000`, `0x202110000`; status 1 | other bases: recompute |
| D1 | Read u64 at `A+0x30000` (halt register) | any stable value, no panic | panic or bus error |
| D2 | Read u32 at `A+0x314` (power status) | bit 0 set (powered) | 0 or all ones: write `1<<3` to `A+0x310`, read again |
| D3 | Read u32 at `A+0xfb8` (authentication) and `A+0xfb4` | `0xfb8` low two bits = 3 (KTRW saw `0xf`) | low two bits != 3: invasive debug off; go to D4 anyway once |
| D4 | Write `0xc5acce55` to `A+0xfb0`, read `A+0xfb4` | bit 1 clear | bit 1 stays set |
| D5 | Park cpu1: set `lockdown_done` (`0xfffffff00787c6a4`+slide) to 0, reset cpu1, set it back to 1. Needs the cpu1 down/up method (open, section 8.5) | `cpu1+0x314` bit 0 set, core silent | cpu0 panics: cpu1 was not offline for XNU |
| D6 | Halt parked cpu1: write `0x80000000` (u64) to `0x202140000`; poll it for bit 28 and `0x202110314` for bit 4, up to 1 s | both bits set: **(a) works** | neither after 1 s |
| D7 | Only if D6 is dead: write `1<<29` to `0x202140000`, reset cpu1, poll `0x202110314` bit 4 | set: halt-at-reset works | not set: debug route dead |
| D8 | On the halted core: write `0xD53B4520` to `0x202110084`, poll `0x202110088` bit 24 | bit 24: **(b) works** | bit 6 (error) or timeout |
| D9 | Write `1<<30` to `0x202140000`; poll `0x202110314` bit 4 clear | clear: **(c) works**; core is back in its loop | stays halted |

D1 to D4 are reads plus one harmless unlock write and can be done with both
cores running normally. D6 on a core that is not parked can panic the phone
(cross-call timeout); do it only after D5. If D3 says "enabled" and D6, D8, D9
pass, the remaining work is the loader entry and the cpu1 down/up method.

## 10. Debug route: procedure for the iPhone 7

Added 2026-11-26, fifth pass. Extra input, fetched and deleted again: iPhone X
(iPhone10,6) 16.7.10 device tree and kernelcache, marked **[A11]**.

### Answer first

- **cpu1 can be cycled with stock kernel paths.** Down: `processor_exit` =
  `processor_shutdown` (`0xfffffff0071dc91c`), the path system sleep uses; the
  scheduler then treats cpu1 as offline and cpu0 expects nothing more from
  it. Up: the CPU driver's start method (what `cpu_start` calls), invoked
  directly so the scheduler is not told. Nothing waits for cpu1 to arrive.
  **[B]**
- **Normal idle already uses the reset vector.** The handler installed during
  normal running is the idle-resume one; the idle `wfi` at
  `0xfffffff0072dbfbc` leaves power-gating to the hardware. **[B]** This
  matters as a hazard: while `lockdown_done` is 0, cpu0 must not idle.
- **`AppleARMLightEmUp` is a bring-up mode behind a boot-arg.** It proves the
  register layout, not that the halt works on a retail phone. **[B]**
- **The A11 comparison shows no software difference.** Same device-tree
  layout (debug block, halt register at + 0x30000, same halt/acknowledge
  bits), same kernel gate on production status, same driver. **[A11]** So the
  kernel's "skip on production" gate is not evidence against the hardware:
  A11 has it too and KTRW works there. "Works on A11, partially on A10" has
  no visible cause in device tree or kernel; it is hardware, or Azad's
  different address.
- **iOS can keep running on cpu0 with cpu1 gone**, but only as a transition:
  the two kernels cannot share interrupt controller, timers or devices.
  cpu0 is taken the same way, driven from cpu1.
- Estimate unchanged: about one in three. Steps 1 to 6 below cost nothing and
  decide most of it.

### 10.1 Cycling cpu1 under a running XNU

**How the second core is started [B]:**

- `cpu_start` (`0xfffffff0072dc4a0`): for another CPU it loads the CPU driver
  object from CPU data + 0x40 and calls its virtual method at + 0x560 with
  (object, 0, 0) (`72dc554`..`72dc568`), then returns 0. No wait.
- The driver (`AppleARMCPU`, reads `reg-private` at `0xfffffff005962918`)
  calls the device-tree platform function `function-enable_core` = `Core`
  with argument 1 (cpu0) or 2 (cpu1), handled by the PMGR driver
  (`0xfffffff0065b8670`, object method `0xfffffff0065daf94`, which calls the
  PMGR driver's method at + 0x620). The register write itself was not
  reached. **[D]** (our m1n1, same SoC family): PMGR base `0x20e000000` +
  `0xd4000`: write `1 << core` at + 0x4, then at + 0x8.

**Idle [B]:**

- One idle `wfi` in the kernel, `0xfffffff0072dbfbc`, in `cpu_idle`
  (`0xfffffff0072dbee0`). It is skipped when `idle_enable`
  (`0xfffffff00787c538`) is 0 or bit 31 of CPU data + 0x48 is set.
- The reset handler stored by `cpu_machine_idle_init` (`72dc820`) is the
  idle-resume entry (`0xfffffff007194000`, continues in
  `0xfffffff0072ded70`). The kernel does not force power-gating on or off for
  idle (the helper that would, `0xfffffff007194d98`, has no caller); the
  device tree gives `cpu-power-gate-latency-us` = 50000. Whether cpu1 really
  power-gates in idle on this phone is a live question, and not needed.

**Offline path [B]:**

- `processor_exit` (`0xfffffff0071e13e4`) tail-calls `processor_shutdown`
  (`0xfffffff0071dc91c`). Also reachable from the Mach `processor_exit` call
  (`0xfffffff00723bed4`) and from a routine that takes every secondary core
  down or up (`0xfffffff0071e13f4`, processor table
  `0xfffffff0078527d0`, one pointer per CPU).
- The offlined core runs `0xfffffff0072dbce0`: sets its reset handler to the
  cold-start entry (`0xfffffff00719400c`), then the platform quiesce, which
  ends in `ml_arm_sleep` and the forced power-down `wfi` (`7194d90`).
- Bring-up for the scheduler is `processor_start` (`0xfffffff0071e0db4`). We
  do not use it.

**Simplest sequence:**

1. Userland (root): Mach `processor_exit` on cpu1's processor port. Or kernel
   call `0xfffffff0071dc91c`(`[0xfffffff0078527d8]`); it blocks, so the call
   primitive must tolerate that.
2. Start one busy-loop thread so cpu0 never idles.
3. Write `lockdown_done` = 0.
4. Kernel call: object = `[cpu1 data + 0x40]`, function =
   `[[object] + 0x560]`, arguments (object, 0, 0).
5. cpu1 powers up, enters the reset vector, parks at `7190438`.
6. Write `lockdown_done` = 1.

What cpu0 is left with: a scheduler that has one processor, as during the
last phase of system sleep. No cross-call targets cpu1 (it is offline). The
one thing that must not happen afterwards is system sleep (it would try to
start cpu1 and wait for it): hold a wake assertion and keep the phone on
power.

### 10.2 `AppleARMLightEmUp` and the other readers

- **Gate:** `start` calls `PE_parse_boot_argn("light-em-up", &flag, 1)`
  (`0xfffffff0059828cc`..`e4`, import slot `0xfffffff006cdf498` ->
  `0xfffffff0077ddc78`) and returns if the flag is 0. **[B]** No
  production-status check; it relies on boot-args being unavailable on retail
  phones.
- **What it does when armed:** registers `AppleARMLightEmUpIgnite`; `ignite`
  (`0xfffffff005982c90` onward) powers up the GPU and the DART mappers, then
  runs the halt expressions from the device tree. A bring-up aid (everything
  powered, CPUs stopped). The display and AOP drivers reference the same
  boot-arg name (`0xfffffff005b4801c`, `0xfffffff005c26050`).
- **Kernel readers of the per-core blocks [B]:** the mapping code
  (`72dc0b8`, production-gated), `ml_arm_sleep` (unlock + power control
  write, only if mapped), the halt routines (`72dd4b8`, `72dd62c`, panic path
  only). On a retail phone none of them touches the blocks.
- **`0x202f50000` block:** addressed only through the device-tree properties
  `cpu_halt`, `enable_trace`, `trace_halt`. The kernel looks the node up at
  `0xfffffff0077ded80` and needs a `reg` property; this build's node has
  none, so that path does nothing here. **[B]+[DT]**
- **iBoot:** no access to any of these (section 8.7).

### 10.3 A11 versus T8010

| | A11 (iPhone X, 16.7.10) | T8010 (19H422) |
|---|---|---|
| `reg-private` cpu0, step | `0x208010000`, + 0x100000 | `0x202010000`, + 0x100000 |
| `coresight-reg` size | 0x40000 | 0x40000 |
| `cpu-impl-reg` | + 0x40000, size 0x10000 | + 0x40000, size 0x1000 |
| `light-em-up` | `0x208040000`: `0x80000000`, then `0x10000000` | `0x202040000`: same values |
| `cpu_halt` | `0x208ed0000` + 0xb0 = `0xff` | `0x202f50000` + 0xb0 = `0xf` |
| trace enable | separate blocks, + 0x60 and + 0xd8 | `0x202f50000` + 0x50, and halt block + 8 |
| kernel production gate | present (`0xfffffff00730b7b0`) | present (`0xfffffff0072dc7e8`) |
| `AppleARMLightEmUp`, halt routine | present | present |

Nothing the A11 software does is missing on T8010, so there is nothing to
replicate. The only A10-specific items are the trace-control word at halt
block + 8 and the single cluster block at `0x202f50000`; both are listed as
optional probes below.

### 10.4 Procedure

Conventions: `S` = KASLR slide. Map each physical page once with `ml_io_map`
(`0xfffffff0072e8abc`+S, size 0x1000). 32-bit read `0xfffffff0071dd09c`+S,
32-bit write `0xfffffff0071dd158`+S; the halt register is 64-bit (kernel
write primitive on the mapped address). cpu1 blocks: debug `ED1` =
`0x202110000`, halt `H1` = `0x202140000`. cpu0: `ED0` = `0x202010000`, `H0` =
`0x202040000`.

| # | Action | Expected | Abort if |
|---|---|---|---|
| 1 | Live device tree: `reg-private` of cpu0/cpu1 | `0x202010000`, `0x202110000` | different: recompute every address |
| 2 | Read `lockdown_done` (`0xfffffff00787c6a4`+S), the two bounds (`0xfffffff007103340`+S) | 1; two non-zero addresses | not 1 |
| 3 | Read u64 at `H1`, u64 at `H0` | stable values | panic: blocks not readable while cores run; stop |
| 4 | Read u32 `ED1+0x314`, `ED0+0x314` | bit 0 set | zero: write `1<<3` to `ED+0x310`, retry once |
| 5 | Read u32 `ED1+0xfb8` | low two bits = 3 (A11 read `0xf`) | not 3: record, continue to 6 and 12 once; if 12 fails, stop for good |
| 6 | Write `0xc5acce55` to `ED1+0xfb0`; read `ED1+0xfb4` | bit 1 clear | bit 1 set |
| 7 | Reserve memory for the loader: wired, physically contiguous, outside the AMCC range; copy the loader in; note its physical entry `E` | | |
| 8 | Take cpu1 offline (10.1 step 1) | processor state offline; `ED1+0x314` bit 0 clears | call fails or does not return in 5 s |
| 9 | Busy thread on; write `lockdown_done` = 0 | | |
| 10 | Start cpu1 through the CPU driver (10.1 step 4) | `ED1+0x314` bit 0 set within 100 ms | not set in 1 s: write `lockdown_done` = 1, stop |
| 11 | Write `lockdown_done` = 1 | read back 1 | |
| 12 | Halt: write `0x80000000` to `H1`; poll `H1` bit 28 and `ED1+0x314` bit 4 for 1 s | both set | neither: try 12b |
| 12b | Fallback: take cpu1 down again, write `1<<29` to `H1`, start it | `ED1+0x314` bit 4 set | not set: debug route dead on this phone |
| 13 | Write 0 to `ED1+0x300` | | |
| 14 | Execute through `ED1+0x084`, after each poll `ED1+0x088` bit 24: `movz x0` / `movk x0` x3 to build `E` (`0xD2800000`, `0xF2A00000`, `0xF2C00000`, `0xF2E00000`, each `\| imm16<<5`), then `msr dlr_el0, x0` (`0xD51B4520`) | bit 24 after each | bit 6 (error): write `1<<2` to `ED1+0x090`, stop; leave the core halted |
| 15 | Check: `mrs x1, dlr_el0` (`0xD53B4521`), `msr dbgdtr_el0, x1` (`0xD5130401`), read `ED1+0x080` (high) and `ED1+0x08c` (low) | equals `E` | differs: stop (if the transfer registers do not work, skip the check, not the route) |
| 16 | Restart: write `1<<30` to `H1` (optionally `\| 1<<26`) | `ED1+0x314` bit 4 clears; the loader writes its sign-of-life word | still halted after 1 s: no restart on this hardware; route dead |

**What the loader on cpu1 must do first.** It starts at EL1h, MMU and caches
off, all interrupts masked, lock registers unwritten, system registers in
reset state except the two permission registers.

- Set its own stack and VBAR before anything can fault.
- Never write `s3_4_c15_c2_2` (the lock) and never branch into XNU's reset
  code.
- Forbid power-gating on this core before the first `wfi`: set bit 25 and
  clear bit 24 of `s3_5_c15_c5_0` (the value XNU's unused helper at
  `7194d98` uses). A state-losing idle sends the core back into XNU's vector.
- Apply the core's errata/chicken settings (our m1n1 does this for
  Hurricane-Zephyr), then build its own page tables and turn the MMU on.
- Treat `[rorgn_begin, rorgn_end]` as reserved, never written.
- While cpu0 still runs XNU: touch only the reserved loader memory; do not
  touch the interrupt controller, timers, PMGR or any device; do not write
  XNU's memory except the few words of the cpu0 takeover.

**cpu0.** Driven from cpu1, same mechanism:

1. Write `lockdown_done` = 0 (cpu1 can write XNU's data directly).
2. Halt cpu0: `0x80000000` to `H0`, wait for bit 28. XNU stops here.
3. Reset cpu0. Either through the instruction register: build a value in a
   register, write `s3_5_c15_c5_0` with bits 25:24 = 3, set the resume
   address to the power-down loop `0xfffffff007194d88`+S, restart; or arm
   `1<<29` in `H0` first and let any reset catch it.
4. Wake it (PMGR start write, or any pending interrupt). It enters the reset
   vector and parks, or halts at reset.
5. Halt, set PC to the loader's secondary entry, restart.

Step 3 is the unproven part: the boot core has never been powered down
outside system sleep. If it fails, Linux runs on one core and cpu0 stays
halted.

**Open after this pass:** whether the Mach `processor_exit` call is permitted
from a jailbroken root process on 15.8.8; the exact PMGR start register (only
needed if the driver call is not used); everything hardware (steps 3 to 6,
12, 14, 16).

## 11. Debug registers: experiment matrix (A9 now, A10 next)

Added 2026-11-26, sixth pass. Inputs: the iPad 5 kernelcache
(`build/kc/20H350__iPad6,11/kernelcache.release.iPad6,11_12`, read with the
same script, not through Ghidra), its live device tree text
(`build/firmware/private/IODeviceTree.txt`), KTRW's source, and the ARMv8-A
manual (ARM DDI 0487, part H "External debug": H2 Debug state, H3 Halting
debug events, H4 Debug communication channel and instruction transfer, H5
Embedded cross-trigger, H6 Debug reset and powerdown, H8/H9 register
descriptions). **The ARM register layouts below are from my knowledge of that
manual; I did not re-fetch it, so chapter numbers are given but not
subsection numbers, and none of it is checked on Apple hardware.** Marked
**[ARM]**.

### Answer first

- **The iPad is a valid stand-in.** Its device tree has the same blocks at
  the same addresses as the iPhone 7: debug `0x202010000` / `0x202110000`,
  halt register `0x202040000` / `0x202140000` with the same halt and
  acknowledge bits. Its kernel has the same halt routine, the same production
  gate and the same CPU-data offsets. **[B]+[DT]**
- **Each core has four blocks, 0x10000 apart:** + 0 debug, + 0x10000 (skipped
  by the kernel; cross-trigger by XNU's own comment), + 0x20000 (mapped and
  unlocked by the kernel even on retail devices), + 0x30000 halt register.
  **[B]** The + 0x20000 block is already mapped on a retail phone, so the
  first reads need no mapping call at all.
- **Best explanation for Azad's A10 address.** On A9 the region
  `0x2022xxxxx` holds the cluster blocks (`0x202240000`, `0x202250000`). On
  A10 those moved to `0x202f40000` / `0x202f50000`, and the SoC-level halt
  mask is `0xf`: four cores. So `0x2022xxxxx` and `0x2023xxxxx` are very
  likely the blocks of the second physical core behind each logical CPU, and
  the device tree only names the first pair. **[I]** If so, "partially
  functional" on A10 can simply mean: the block of a physical core that is
  powered down does not answer, and which one is live changes with load. The
  matrix tests all four.
- **The first step that can hang the iPad is the halt write** (A9 step 9).
  Everything before it is reads, plus one lock-access write the kernel itself
  performs on the neighbouring block.
- I corrected one earlier reading: bit 5 of debug block + 0x314 is the OS
  lock status, not "debug access disabled".

### 11.1 Capabilities and their preconditions

`ED` = debug block, `CTI` = `ED`+0x10000, `B2` = `ED`+0x20000, `H` =
`ED`+0x30000 (halt register, 64-bit). All `ED`/`CTI` registers 32-bit.

| # | Capability | Register, bits | Working looks like | Failure looks like | Source |
|---|---|---|---|---|---|
| P1 (dropped, see 11.6: unimplemented offsets panic) | Block answers | `ED+0xfbc` (device architecture), `ED+0xfcc` (device type), `ED+0xfe0`..`0xffc` (ID) | architecture low 16 bits `0x6a15`, type `0x15`, component ID `0x0d,0x90,0x05,0xb1` | all zero, all ones, or a bus fault (panic) | [ARM] H9 |
| P2 | Core powered | `ED+0x314` bit 0 | 1 | 0: core off; most other registers then unreadable | [ARM] H6 |
| P3 | Power-up request | `ED+0x310` bit 3 (write 1), bit 0 = no-power-down request | P2 becomes 1 and stays | no change | [ARM] H6; XNU writes 0 here before sleep [B] |
| P4 | Lock access | write `0xc5acce55` to `ED+0xfb0`; `ED+0xfb4` bit 0 = lock implemented, bit 1 = locked | bit 1 clear after the write | bit 1 stays 1: writes to the block are ignored | [ARM] H8; KTRW; XNU [B] |
| P5 | OS lock | `ED+0x314` bit 5; clear by writing 0 to `ED+0x300` | bit 5 = 0 | 1: XNU's own routine refuses here | [ARM] H6; XNU clears it in the reset vector [B] |
| P6 | OS double lock | `ED+0x314` bit 6 | 0 | 1: halts ignored. No kernel code sets it (no `msr osdlr_el1` in either kernelcache) [B] | [ARM] H6 |
| P7 | Authentication | `ED+0xfb8`: bits 1:0 non-secure invasive, 3:2 non-invasive | bits 1:0 = 3 (A11: `0xf`) | 2 = implemented, disabled; 0 = not implemented | [ARM] H9; KTRW post |
| P8 | Halt request, Apple | write `0x80000000` to `H`; `H` bit 28 = acknowledge | bit 28 set within ms | never set | XNU [B]; device tree `light-em-up` [DT] |
| P8' | Halt request, ARM | `CTI`: unlock `+0xfb0`; `+0x000`=1; `+0x140`=0; `+0x0a0`=1; pulse `+0x01c`=1; acknowledge `+0x010`=1 | P9 shows halted | block absent or no effect. XNU's comment says the cross-trigger block is absent on production chips [S] | [ARM] H5 |
| P9 | Halted status | `ED+0x314` bit 4; `ED+0x088` bits 5:0 | bit 4 = 1; status `0x13` (external request) | bit 4 = 0; status `0x02` (running) | [ARM] H2, H9; KTRW |
| P10 | Execute | write instruction to `ED+0x084`; `ED+0x088` bit 24 = done, bit 6 = sticky error; clear error with `ED+0x090` = `1<<2` | bit 24 returns to 1, bit 6 stays 0 | bit 6 set, or bit 24 never set | [ARM] H4; KTRW |
| P11 | Data transfer | `ED+0x080` (to core, low/high as KTRW uses), `ED+0x08c` (from core); `ED+0x088` bits 29, 30 = full flags | value written by `msr dbgdtr_el0` appears | stays zero | [ARM] H4; KTRW |
| P12 | PC read | execute `mrs xN, dlr_el0`, then P11 | plausible kernel address | needs P10 + P11 | [ARM] H2; KTRW |
| P13 | Restart, Apple | write `1<<30` to `H` | `ED+0x314` bit 4 clears, bit 11 (sticky restart) sets | stays halted | KTRW |
| P13' | Restart, ARM | `CTI+0x0a4`=2; pulse `CTI+0x01c`=2 | same | no effect | [ARM] H5 |
| P14 | Halt at reset | `H` bit 29; ARM way `ED+0x024` bit 1 | halted at the reset vector | runs through | KTRW; [ARM] H3 |
| P15 | Single-step | `ED+0x024` bit 2 | not needed by us | | KTRW |

Our route needs P1, P2, P4, P5, P8, P9, P10, P13. P11/P12 are only for
checking.

### 11.2 Failure patterns and what to vary

| Pattern | Variations, most plausible first |
|---|---|
| Reads return zero / fault | (1) the core is powered down: probe the core you are running on, or one kept busy; (2) A10 only: try the other physical core's block (+ 0x200000); (3) power-up request P3; (4) read `B2` through the kernel's existing mapping first, to learn whether any block of that core answers |
| Reads fine, writes ignored | (1) lock access P4 not done or done on the wrong block (each block has its own); (2) OS lock P5; (3) authentication P7 says disabled: then only the Apple halt register can still work |
| Halt never acknowledged | (1) target core in `wfi` or power-gated: keep it busy, or use P14 instead; (2) A10: wrong physical core, write `H` of the other one; (3) the SoC-level halt (A9 `0x202250000`+0xb0, A10 `0x202f50000`+0xb0, value = core mask); (4) trace enable first (A9: `0x82008000`-style word at `0x202250000`+0x50, then `5` and `0x1080003` at `H`+8; A10: `0x8200c000` at `0x202f50050`, same two writes at `H`+8); (5) ARM way P8'; (6) halt cpu0 from cpu1 instead of cpu1 from cpu0 |
| Halted, instruction register ignored | (1) OS lock P5 (write 0 to `ED+0x300` after the halt, as KTRW does); (2) sticky error from an earlier attempt: clear with `ED+0x090`; (3) try a different instruction class (A11: MSR/MRS work, load/store do not) |
| Everything but restart | (1) clear bit 31 in `H` before or together with bit 30; (2) ARM way P13'; (3) SoC-level block: write 0 to + 0xb0; no further idea. A core that cannot be restarted ends the session (reboot) |

**A10 physical cores.** What is known: device tree lists two CPUs
(`apple,hurricane-zephyr`), blocks at `0x2020xxxxx` and `0x2021xxxxx`
**[DT]**; SoC-level halt value `0xf` **[DT]**; cluster blocks moved from
`0x2022xxxxx` (A9) to `0x202fxxxxx` (A10) **[DT]**; Azad saw something at
`0x202210000` **[D]**. Inference: four per-core block sets at `0x2020`,
`0x2021`, `0x2022`, `0x2023` (each + `0x1`..`0x5` × 0x10000), two per
logical CPU. Which pair is the performance core is not known. P1 on all four
answers this in one pass.

### 11.3 A9 iPad map

| Item | iPad 5, 20H350 | iPhone 7, 19H422 |
|---|---|---|
| `ED` cpu0 / cpu1 | `0x202010000` / `0x202110000` **[DT]** | same |
| `CTI` | `0x202020000` / `0x202120000` | same |
| `B2` | `0x202030000` / `0x202130000` | same |
| `H` | `0x202040000` / `0x202140000` **[DT]** `light-em-up` | same |
| Reset-address block | `0x202050000` / `0x202150000` **[DT]** | same |
| Cluster debug block | `0x202250000`: + 0xb0 halt `0xf`, + 0x50 trace, + 0x78 trace halt **[DT]** | `0x202f50000`: + 0xb0 `0xf`, + 0x50 trace |
| Production status (live) | 1 **[DT]** | expect 1 |
| CPU data table | `0xfffffff007894388`, 16 bytes per CPU, pointer at + 8 | `0xfffffff00787c968` |
| CPU data offsets | + 0x1a0 `ED` map, + 0x1b0 `B2` map, + 0x1b8 `H` map, + 0x1c0 block base | same |
| Production gate flag | `0xfffffff0078d9db8` (set at `0xfffffff0072d861c`) | `0xfffffff0078bb948` |
| Halt routine | `0xfffffff0072d9494` | `0xfffffff0072dd4b8` |
| Halt-and-read-state | `0xfffffff0072d9620` | `0xfffffff0072dd62c` |
| `ml_io_map` | `0xfffffff0072e3910` | `0xfffffff0072e8abc` |
| 32-bit read / write | `0xfffffff0071d82ac` / `0xfffffff0071d8368` | `0xfffffff0071dd09c` / `0xfffffff0071dd158` |
| 64-bit read / write | `0xfffffff0071d82b4` / `0xfffffff0071d8370` | kernel read/write on the mapping |
| `processor_exit` / `processor_start` | `0xfffffff0071dbd7c` / `0xfffffff0071dc408` | `0xfffffff0071e13e4` / `0xfffffff0071e0db4` |
| OS lock cleared at reset | yes, `0xfffffff007189400` | yes, `0xfffffff007190400` |
| Lock registers, KTRR | none (KPP) | present |

Differences that matter: only the cluster debug block address, and that the
A9 has one physical core per CPU (no second block set to try).

### 11.4 A9 test, step by step

`S` = slide. "map(p)" = call `ml_io_map`(p, 0x1000) once and keep the
address. r32/w32/r64/w64 = the gadgets above on the mapped address. Target is
cpu1, driven from a thread on cpu0; keep one busy thread running so cpu1 is
not idle (two busy threads keep both cores awake).

| # | Step | Expected | Abort if |
|---|---|---|---|
| 1 | Kernel read: u64 at `[0xfffffff007894388+S + 16 + 8]` = cpu1 data; then u64 at + 0x1a0, + 0x1b0, + 0x1b8, + 0x1c0 | + 0x1a0 = 0, + 0x1b8 = 0, + 0x1b0 = a mapped address, + 0x1c0 = `0x202110000` | + 0x1c0 differs: recompute |
| 2 | Kernel read through the existing + 0x1b0 mapping: u32 at + 0xfb4, + 0xfbc, + 0xfcc | lock status bit 1 = 0 (the kernel unlocked it); a device architecture/type value | all zero: note it, continue |
| 3 | map(`0x202110000`); r32 `ED+0xfbc`, `+0xfcc`, `+0xff0`..`0xffc` | P1 values | panic here = block not accessible on retail A9; route dead for A9 |
| 4 | r32 `ED+0x314` | bit 0 = 1; bits 5, 6 = 0; bit 4 = 0 | bit 0 = 0: w32 `ED+0x310` = 8, repeat once |
| 5 | r32 `ED+0xfb8`, `ED+0xfb4`, `ED+0x088` | `0xfb8` bits 1:0 = 3; status `0x02` | record whatever it is; continue |
| 6 | map(`0x202140000`); **r32** `H` (32-bit; see 11.6) | stable value, bits 31 and 28 clear | panic |
| 7 | dropped (cross-trigger probe: no evidence for any offset in that block) | | |
| 8 | Keep two busy threads running. Write the `H` mapping address into cpu1 data + 0x1b8 and the `ED` mapping into + 0x1a0 (kernel write; this is what KTRW does). r32 `ED+0x314` twice, 5 s apart | second read: bits 1 and 3 clear = cpu1 did not power-cycle while busy | bits 1/3 set again: cpu1 still power-gates; do not continue until it stays up |
| **9** | **Kernel call `0xfffffff0072d9494+S`(1, 10000000)**: the kernel's own halt of cpu1 (32-bit write of `0x80000000` to `H`, polls bit 28, 10 ms) | returns 0 = halted; 1 = was already halted | **first risky step.** -6 = the calling thread was on cpu1: just retry. -1 = no acknowledge: w32 `H` = 0, stop. -4: write `0xffffffff` to the u32 at `0xfffffff007843880+S` and retry. -5: step 8 writes missing |
| 10 | r32 `ED+0x314`, r32 `ED+0x088` | bit 4 set; status bits 5:0 = `0x13` or another halted code, bit 6 = 0 | not halted although step 9 returned 0: go to 14 |
| 11 | w32 `ED+0xfb0` = `0xc5acce55`; r32 `ED+0xfb4` (was 3) ; w32 `ED+0x084` = `0xD5130400`; poll r32 `ED+0x088` bit 24; r32 `ED+0x080` (high), `ED+0x08c` (low) = saved x0 | `0xfb4` bit 1 clear; bit 24 set; a value | `0xfb4` still 3, or bit 6 of `0x088` set: go to 14 (x0 untouched) |
| 12 | w32 `ED+0x084` = `0xD5380000` (`mrs x0, midr_el1`), poll, then `0xD5130400`, poll; r32 `ED+0x08c` | cpu1's MIDR | wrong value: go to 13 anyway |
| 13 | Restore x0: w32 `ED+0x08c` = high half, w32 `ED+0x080` = low half, w32 `ED+0x084` = `0xD5330400` (`mrs x0, dbgdtr_el0`), poll | bit 24 | failure: cpu1 resumes with a wrong x0 |
| 14 | **w32** `H` = `0x40000000`; poll r32 `ED+0x314` | bit 4 clear, bit 11 set; system responsive | still halted: w32 `H` = 0; still halted: reboot |
| 15 | Write `0xffffffff` to the u32 at `0xfffffff007843880+S` (the routine's "halting CPU" latch, never released by the kernel). Repeat 9 to 14 ten times | same | |

Outcome reading: 3 to 6 tell "accessible at all"; 9 tells "halt"; 11 tells
"execute"; 12 tells "data transfer"; 14 tells "restart". Each "partially
functional" variant is one of these failing, with the variations in 11.2.

### 11.6 Measured on the A9 iPad (2026-11-26) and corrections

**Measured (cpu1, `ED` = `0x202110000`, 32-bit reads):**

| Register | Value | Decoded [ARM] | Meaning |
|---|---|---|---|
| `B2+0xfb4` | `0x1` | lock implemented, not locked | the kernel's unlock of that block took effect |
| `B2+0xfbc` | **panic** (L2C PIO, "address map hole or size mis-match") | | unimplemented offsets fault; nothing reads as zero |
| `ED+0xfb4` | `0x3` | lock implemented, **locked** | the unlock write (step 11) is required before any write to `ED` |
| `ED+0x314` | `0x20b` | bit 0 powered; bit 1 sticky power-down; bit 3 sticky reset; bit 9 PMU access disabled; bits 4, 5, 6, 7, 8 clear | core up, not halted, OS lock clear, double lock clear, debug access not disabled. Bits 1 and 3 say cpu1 was powered down and reset since the last read: **idle power-gating is real on A9**, and the read clears them |
| `ED+0xfb8` | `0xaf` | non-secure invasive = 3, non-secure non-invasive = 3, secure invasive = 2, secure non-invasive = 2 | **invasive debug is enabled for the normal world on a retail A9**; disabled for the secure world (the KPP monitor). A halt request arriving while the core is in the monitor will wait |
| `ED+0x088` | `0x2013c02` | status `0x02` running; bits 13:10 all AArch64; bit 16 secure debug disabled; bit 25 pipeline advancing; error bit 6 clear; halting-debug enable bit 14 clear | textbook running core, no sticky error |
| `H` (64-bit read) | **panic** | | wrong access width, my error, below |

Nothing unexpected in the four values. They are the best case short of the
halt itself: block live, authentication on, only the lock-access write
missing.

**Correction, halt register width.** On the A9 kernel the halt routine uses
32-bit accesses at offset 0 of the + 0x30000 block: `ldr w11, [x11]` at
`0xfffffff0072d9514` (test bit 28), `mov w11, #0x80000000; str w11, [x10]` at
`0xfffffff0072d951c`..`20` (plain write, not read-modify-write), poll
`ldr w12, [x10]` at `0xfffffff0072d955c`. **[B]** The iPad device tree agrees:
`light-em-up` entries are {u64 address, u32 value, u32 mask}. **[DT]** On
T8010 the same routine uses 64-bit accesses (`ldr x11, [x11]`,
`str x11, [x10]`, `0xfffffff0072dd538`..`44`) and its device-tree entries are
{u64 address | 1, u64 value, u64 mask}. **[B]+[DT]** So: A9 = 32-bit at
`0x202040000` / `0x202140000`; T8010 = 64-bit at the same addresses. My step
6 asked for a 64-bit read on the A9; that caused the panic. KTRW's 64-bit
writes are right for A11/A10 only.

**Evidence per register (after the hole finding):**

| Register | Evidence at this exact offset and width |
|---|---|
| `H+0`, 32-bit (A9) / 64-bit (T8010): bit 31, bit 28 | kernel routine [B], device tree [DT] |
| `H+0` bit 30 restart, bit 29 halt-at-reset, bit 26 | KTRW source only (A11, 64-bit). Offset is proven; the bits are not |
| `ED+0xfb0` write, `ED+0x314` read | kernel routine [B]; `0x314`, `0xfb4`, `0xfb8`, `0x088` now measured readable |
| `ED+0x088`, `ED+0x080`, `ED+0x08c` reads | kernel routine [B] (`0xfffffff0072d9734`, `9780`, `9784`) |
| `ED+0x084` write | XNU source and KTRW; the store was not located at an instruction in this pass |
| `ED+0x080` / `ED+0x08c` writes, `ED+0x300`, `ED+0x090`, `ED+0x024` | KTRW source only (worked on A11) |
| `ED+0x310` | kernel writes 0 there before sleep [B] |
| `ED+0xfbc`, `0xfcc`, `0xfe0`..`0xffc`; everything in the + 0x10000 block; `B2` beyond `0xfb0`/`0xfb4` | ARM manual only. **Dropped** (rows P1, P8', P13' and old step 7) |
| T8010 `0x2022xxxxx` / `0x2023xxxxx` | inference only. Each probe may cost a panic; postponed until the device-tree blocks have been exercised |

Steps 11 to 14 no longer write `ED+0x300`: the OS lock already reads clear.
`ED+0x090` is used only if the error bit sets.

**Running the halt safely from one process.**

- The kernel's halt routine refuses to halt the CPU it runs on: it compares
  the current CPU number with its argument and returns -6
  (`0xfffffff0072d94b0`..`c8`). **[B]** Using it for step 9 makes the
  self-halt impossible; a -6 is simply retried.
- It needs cpu1 data + 0x1b8 to hold a mapping; on a retail device that field
  is 0, so write our `ml_io_map` result there first (KTRW does the same).
- After it returns 0, cpu1 is stopped, so the calling thread and every later
  kernel call run on cpu0 until the restart.
- The routine latches the halting CPU's number in a global and never clears
  it; reset it to `0xffffffff` between runs (`0xfffffff007843880`).
- No thread-binding function is exported in 20H350 (`cpu_number` is
  `0xfffffff0072d9074`, usable only as a hint).
- Do not use the halt-and-read-state routine (`0xfffffff0072d9620`) for the
  test: it is the panic path and does not restore the scratch register.

**Measured later the same day: the whole cycle works on the retail A9.**
(cpu1, kernel halt routine with CPU data + 0x1b8 / + 0x1a0 pointed at our
mappings, two user spinner threads.)

| Step | Reading | Decoded |
|---|---|---|
| halt routine(1, 10000000) | returns 0; `H` = `0x10000000`; `ED+0x314` = `0x21b`; `ED+0x088` = `0x3053c13` | acknowledge bit 28; halted bit 4; status `0x13` (external request), instruction register empty (bit 24), exception level bits 9:8 = 0 (halted in user code) |
| unlock `ED+0xfb0` | `ED+0xfb4`: `0x3` -> `0x1` | lock released |
| `0xD5130400` (`msr dbgdtr_el0, x0`) | `ED+0x088` = `0x23053c13`; `ED+0x080` high, `ED+0x08c` low | execute works; transfer-full bit 29; data transfer works |
| `0xD2824680` (`movz x0, #0x1234`), then `0xD5130400` | `ED+0x08c` = `0x1234`, `ED+0x080` = 0 | register write by instruction works |
| restore: `ED+0x08c` = high, `ED+0x080` = low, `0xD5330400` | `ED+0x088` = `0x3053c13` | no error |
| restart: w32 `H` = `0x40000000` | `ED+0x314` = `0xa0b`; `ED+0x088` = `0x3053c02`; iPad normal | halted clear, sticky restart bit 11 set, status running. **Restart bit 30 works on A9 as a 32-bit write** |
| `0xD5380000` (`mrs x0, midr_el1`) while halted at EL0 | `ED+0x088` = `0x3053d53` | error bit 6: an EL1 register is not accessible from a core halted at EL0. Expected |
| two other attempts | iPad hung at or after the halt, no panic log | cpu0 needed cpu1 while it was stopped. **Halting a core XNU is using is a race; the core must be offline first** |

All of P2, P4, P5, P7, P8, P9, P10, P11, P13 of 11.1 are now **measured
working** on retail A9 hardware. Not yet measured: halting at EL1, the resume
address register, halt-at-reset (bit 29), a core that is offline.

### 11.5 T8010 test

**The phone is on iOS 14.1 (18A8395): use the addresses and CPU-data offsets of section 15, not the 19H422 ones in this section.**

Same steps with the iPhone 7 column of 11.3 and these changes:

| # | Change |
|---|---|
| 1 | CPU data table `0xfffffff00787c968+S` |
| 3 to 7 | run P1/P2 on all four candidate sets first: `0x202010000`, `0x202110000`, `0x202210000`, `0x202310000` (and their + 0x30000 halt registers). Record which answer and which show "powered". A fault on an unbacked address panics the phone, so do the two device-tree sets first and the other two last |
| 6, 9, 14 | the halt register is **64-bit** on T8010 (r64/w64); halt routine `0xfffffff0072dd4b8+S`, latch `0xfffffff00782b198+S` |
| 9 to 14 | first on a running cpu1 exactly as on the A9 (same risk, same one-second budget). Use whichever block set showed "powered" for cpu1 |
| after 15 | only if 9 to 14 pass: the parking sequence of section 10.4 (steps 8 to 16) |
| 12 | (corrected in 15.8: the physical core type is bit 16 of `MPIDR_EL1`, not the MIDR) |

What carries over from the A9 result: if the iPad passes 9 to 14, the Apple
halt register, instruction execution and restart work on retail hardware of
the generation before A10 with the same block layout, and the A10 question
narrows to "which block". If the iPad fails at 9 with every variation, the
A10 is unlikely to do better, but not ruled out (Azad lists both as partial,
at different addresses).

## 12. Debug route on the A9 iPad, staged to m1n1

Added 2026-11-26, seventh pass. Read first: `docs/kpp/STATUS.md` (2026-11-09,
CPU1 warm continuity), `docs/kpp/CPU1-WARM-CONTINUITY-DESIGN.md`,
`docs/kpp/M1N1-ORCHARD-WARM-ENTRY.md`. Marks: **[B]** iPad kernelcache 20H350,
**[M]** measured today, **[K]** KTRW source (A11), **[P]** proven earlier in
this project per those documents, **[ARM]** manual from memory, **[A]**
assumed.

### Answer first

- **Stage A has a race-free form that also rehearses the iPhone 7 exactly.**
  Take cpu1 offline with the existing `processor_exit` call **[P]**, write 0
  into its reset-handler field, start it through `PE_cpu_start`. The reset
  vector then spins at `0xfffffff007189484` (`b .`) because the handler is
  not one of the two accepted values **[B]**. cpu1 is powered, at EL1, MMU
  off, and XNU believes it is offline: nothing can need it. This is the A9
  twin of the `lockdown_done` loop on T8010.
- **Stage B needs only instructions already shown to work** (`movz`, system
  register moves) plus two untested system registers: the resume address
  (`dlr_el0`) and the saved state (`dspsr_el0`) **[K]**.
- **Stage C reuses the existing pen and m1n1 secondary entry.** The debug
  route replaces only the way cpu1 reaches the pen (today a redirected
  virtual call during `processor_exit`); everything after "PARKED" is the
  path that already passed on this iPad **[P]**.
- **Stage D on the A9 has a shortcut that the iPhone 7 will not have:**
  cpu0 can be redirected, MMU on, into the existing warm gateway. The
  iPhone-shaped variant (force cpu0 through a reset and catch it in the
  spin) is harder and is its own stage.
- **The one thing the A9 cannot tell us** is whether T8010's blocks answer.
  Everything else transfers.

### Stage A: cpu1 offline, powered, halted

Addresses (+S): CPU data table `0xfffffff007894388` (cpu1 pointer at + 0x18);
cpu1 data fields: + 0x40 CPU driver object, + 0xb8 reset handler (physical),
+ 0x1a0 / + 0x1b8 our mappings, + 0x1c0 block base, + 0x1c8 physical CPU id;
`PE_cpu_start` `0xfffffff00779456c` (tail-calls the driver's method at
+ 0x560 **[B]**); halt routine `0xfffffff0072d9494`; latch
`0xfffffff007843880`; `ED` = `0x202110000`, `H` = `0x202140000` (32-bit).

| # | Step | Expected | Abort if | Basis |
|---|---|---|---|---|
| A1 | Map `ED` and `H`; write the mappings into cpu1 data + 0x1a0 / + 0x1b8; clear the latch | | | [M] |
| A2 | Take cpu1 offline with the existing scheduler-safe `processor_exit(cpu1)` (`0xfffffff0071dbd7c`), plain, no pen redirect | call returns; processor count 1 | does not return in the usual time | [P] |
| A3 | r32 `H`; r32 `ED+0x314` | `H` bits 31, 28 clear; `0x314` bit 0 = 0 (core off) | **risk: a powered-down core's block may fault.** XNU's source says these two are safe to read in all states [A]. If this panics, skip A3 in later runs | [A] |
| A4 | Read and save u64 cpu1 data + 0xb8; write 0 | saved value = physical address of `0xfffffff00718b00c`+S (cold-start entry, set by the offline path) | saved value is neither accepted handler: stop, restore | [B] |
| A5 | Kernel call `PE_cpu_start`(`[cpu1 data + 0x40]`, 0, 0) | returns 0 at once | | [B] T8010 `cpu_start` shows no wait; same tail call here |
| A6 | Poll r32 `ED+0x314` for 1 s | bit 0 = 1, bits 1 and 3 set once (it just powered up and reset) | bit 0 stays 0: core did not start; restore + 0xb8, stop | [M] for the register |
| A7 | r32 `ED+0x088` | status `0x02`, running | | [M] |
| A8 | Halt: kernel routine(1, 10000000) | 0; `H` = `0x10000000`; `ED+0x314` bit 4; `ED+0x088` status `0x13` **and bits 9:8 = 1 (EL1)** | -1: w32 `H` = 0, go to A8' | [M] halt; EL1 is new |
| A8' | Fallback: w32 `H` = `0x20000000` before A5 (halt at reset), then A5 | `ED+0x314` bit 4 right after power-up | not halted: use the pen method below | [K], untested on A9 |
| A9 | Unlock `ED+0xfb0`; `0xD5130400` and read both transfer registers (save x0) | as measured | error bit 6: `ED+0x090` = 4, stop | [M] |
| A10 | Read the resume address: `0xD53B4520` (`mrs x0, dlr_el0`), `0xD5130400`, read transfer registers | physical address of `0xfffffff007189484`+S | anything else: record; it tells where the core really is | [K] |
| A11 | Read state: `0xD53B4500` (`mrs x0, dspsr_el0`), `0xD5130400` | `0x3c5` (EL1h, all masked) | | [K] |
| A12 | Read `0xD5381000` (`mrs x0, sctlr_el1`), `0xD5380000` (`mrs x0, midr_el1`), each followed by `0xD5130400` | SCTLR bit 0 = 0 (MMU off); Twister MIDR | error bit: EL1 registers not accessible although EL1: record | [M] instruction class |

End of a Stage A run: either go on to B, or leave cpu1 halted and reboot.
Returning cpu1 to XNU (restore + 0xb8, set the resume address to the physical
address of `0xfffffff007189400`+S, restart, then `processor_start`) is a
separate experiment [A].

If the spin cannot be reached (A6 fails), the proven alternative is the
existing pen: Gate 2 "ENTERED" leaves cpu1 offline, powered, at EL1 in our
identity pen with the MMU on **[P]**; halt it there with A8.

### Stage B: redirect

cpu1 is halted at EL1 from Stage A. To load a 64-bit value `V` into x0:

```
0xD2800000 | (V[15:0]  << 5)     movz x0, #V0
0xF2A00000 | (V[31:16] << 5)     movk x0, #V1, lsl #16
0xF2C00000 | (V[47:32] << 5)     movk x0, #V2, lsl #32
0xF2E00000 | (V[63:48] << 5)     movk x0, #V3, lsl #48
```

(`0xD2824680` = `movz x0, #0x1234` was measured.) After each word poll
`ED+0x088`: bit 24 set, bit 6 clear.

| # | Step | Expected | Abort if | Basis |
|---|---|---|---|---|
| B0 | Experiment, no redirect: load a scratch physical address into x0, a marker into x1 (same words with register field 1), execute `0xB9000001` (`str w1, [x0]`) | either the marker appears (load/store work in debug state on A9) or error bit 6 (as on A11) | | [K] says it fails on A11; cheap to learn |
| B1 | Stub page: one wired page with known physical address `P` (the existing pen/mailbox allocation). Stub at `P`: load marker address, store marker, `b .`. Position-independent, no stack | | | [P] for the page |
| B2 | Load `P` into x0; `0xD51B4520` (`msr dlr_el0, x0`) | bit 24 | error bit: stop, core stays halted | [K] |
| B3 | Verify: `0xD53B4520`, `0xD5130400`, read transfer registers | = `P` | differs: stop | [K] |
| B4 | State: leave `dspsr_el0` as read in A11 (`0x3c5`). Only if it is not EL1h-masked: load `0x3c5`, `0xD51B4500` (`msr dspsr_el0, x0`) | | | [K] |
| B5 | Restart: w32 `H` = `0x40000000` | `ED+0x314` bit 4 clear, bit 11 set; marker visible through the physical read the pen tooling uses | no marker within 1 s: halt again (A8), read resume address to see where it is | [M] restart |
| B6 | MMU-on variant: start from the pen "ENTERED" state instead of the spin (MMU on, XNU's tables plus our identity mapping); same B2 to B5 with `P` = the identity address of the stub | marker | | [P] state, [K] registers |

MMU-off first is the natural order here (the spin is MMU-off) and is the
iPhone 7 case; B6 is the extra.

### Stage C: m1n1 on cpu1

What exists **[P]**: cpu0 enters the m1n1 warm body through the `mboots`
gateway; cpu1 reaches a physical pen (EL1, own stack, MMU and caches off,
status `PARKED` in the mailbox), waits with `wfe` for `RELEASE`, then
branches to m1n1's warm secondary entry, which sets stack, VBAR and thread
register itself and joins the spin table. m1n1 adopts cpu1 only if the
mailbox shows a valid `PARKED`.

| # | Step | Basis |
|---|---|---|
| C1 | Build a pen variant whose entry is the point after the MMU-off transition (pen step 6: record `PARKED`, wait for `RELEASE`). The debug route delivers the core already MMU-off, so steps 1 to 5 of the pen (stack select, checks, MMU-off transition) shrink to: select SP_EL1, set the pen stack, check CurrentEL and MPIDR, validate the mailbox | [P] design; new entry point [A] |
| C2 | Stage A, then B2 to B5 with `P` = that entry | [M]/[K] |
| C3 | Expected: mailbox `PARKED` with affinity 1, read physically by the loader, exactly as Gate 3 reads it today | [P] |
| C4 | Run the existing `smp` experiment from that point (cpu0 through `mboots`, m1n1 adoption, affinity-1 call) with the vtable redirect disabled | [P] |
| C5 | Pass = the existing Gate 4 proof (`cpu1_before = 1`, `cpu1_after = 1`, MPIDR 1) reached with cpu1 delivered by debug registers | |

KPP: nothing new is asked of it. cpu1 runs the same pen and the same m1n1
entry as today; the rules (what the warm body must not write while the
monitor is live) are those of `M1N1-ORCHARD-WARM-ENTRY.md` and are already
met. Two debug-specific points: the monitor's world has invasive debug
disabled (`0xfb8` = `0xaf` **[M]**), so a halt request is held while a core is
inside the monitor, and a core being started passes through the monitor
before the kernel's reset vector [D]; A6 to A8 simply see it later.

### Stage D: cpu0

cpu0 blocks: `ED0` = `0x202010000`, `H0` = `0x202040000` (32-bit), same
offsets. Driver is cpu1, now running our code (the pen or m1n1), which maps
nothing: with the MMU off it writes the physical addresses directly.

**D1, A9 shortcut (MMU stays on, uses the proven gateway):**

1. cpu1: w32 `H0` = `0x80000000`; poll bit 28. XNU stops; nothing else is
   running, so there is no race.
2. r32 `ED0+0x088` bits 9:8. If not 1 (halted in user code): w32 `H0` =
   `0x40000000`, wait a moment, repeat. With no user load cpu0 sits in the
   kernel's idle loop most of the time [A].
3. Unlock `ED0+0xfb0`. Load the gateway's argument registers and its virtual
   entry (what the `mboots` kernel call passes today), `msr dlr_el0`,
   restart.
4. cpu0 runs the existing warm entry into m1n1 as primary [P]; m1n1 releases
   cpu1 from the pen as in Stage C.

**D2, iPhone-shaped (cpu0 through a reset):**

1. Halt cpu0 at EL1 as above. Write 0 into cpu0 data + 0xb8.
2. Through the instruction register: set the power-down override
   (`s3_5_c15_c5_0`, bits 25:24 = 3) as the kernel's sleep routine does,
   set the resume address to that routine's `wfi` loop
   (`0xfffffff00718bbc4`+S region on this build), restart.
3. cpu0 powers down; wake it (`PE_cpu_start` equivalent from cpu1 is not
   available without XNU: PMGR start write [D], or a pending interrupt).
4. cpu0 spins at `7189484`; halt, redirect to the pen, restart.

D2 has three untested parts (the override register on A9, waking the boot
core without XNU, PMGR start from our code). Do D1 first; D2 only as
rehearsal for the iPhone 7.

What happens to XNU: from the first write to `H0` it never runs again. Its
memory is intact; m1n1's existing quiesce list handles the devices [P].

### Stage E: translation to T8010

| Item | A9 iPad | iPhone 7 |
|---|---|---|
| Halt register | 32-bit, `0x202040000` / `0x202140000` [M] | 64-bit, same addresses [B] |
| Halt routine, latch | `0xfffffff0072d9494`, `0xfffffff007843880` | `0xfffffff0072dd4b8`, `0xfffffff00782b198` |
| CPU data table | `0xfffffff007894388` | `0xfffffff00787c968` |
| Where the started core must stop | zero handler -> `b .` at `7189484`, after nothing that matters | must stop **before** the lock writes: `lockdown_done` = 0 -> spin at `7190438`. The zero-handler spin (`71904e4`) is after the lock and useless there |
| Hazard while armed | none | cpu0 must not idle while `lockdown_done` = 0 |
| Core offline call | `processor_exit` `0xfffffff0071dbd7c` [P] | `0xfffffff0071e13e4` [B], untested |
| Start call | `PE_cpu_start` `0xfffffff00779456c` | `0xfffffff007784680` |
| Monitor | KPP at EL3; halts held while inside it | none |
| Blocks that answer | device-tree blocks [M] | unknown; maybe a second pair at `0x2022…` / `0x2023…` |
| Stage C | pen variant + existing warm secondary entry | same pen variant, but cpu1 must become m1n1's **primary**: there is no `mboots` on a locked cpu0 |
| Stage D | D1 shortcut available | D1 impossible (cpu0 is locked: our code cannot run there with the MMU on). Only D2, or single-core with cpu0 left halted |
| Entry code extra duties | none | never write the lock register; forbid power-gating before the first `wfi`; reserve the AMCC range |

### Run order

1. A1 to A12 (one run; reboot after).
2. A + B0 to B5 (stub marker, MMU off).
3. A + C (pen variant, `PARKED`, existing `smp` experiment).
4. D1.
5. D2 pieces, one per run.
6. iPhone 7: section 11.5 reads, then this plan with the Stage E column.

### Stage A and B: measured on the A9 iPad (2026-11-26) [M]

First try, no hang, iPad alive throughout.

| Step | Reading | Meaning |
|---|---|---|
| A2 plain `processor_exit(cpu1)` | "CPU1 synchronously offlined" | existing path |
| A3, cpu1 offline | `H` = 0; `ED+0x314` = `0x2ae` | **readable while powered down, no fault**: bit 0 clear (off), bit 2 (in reset), bit 5 (OS lock), bit 7 (access disabled), sticky bits 1, 3 |
| A4 | + 0xb8 was `0x803d5b00c`, written 0; + 0x40 = `0xfffffff55e1f5200` | cold-start handler, as predicted |
| A5 `PE_cpu_start` | 0 | no wait |
| A6/A7 | `ED+0x314` = `0x20b` at once, 0.2 s, 1 s; `ED+0x088` = `0x2013c02`; `H` = 0 | powered, running, stays up |
| A8 halt | 0; `H` = `0x10000000`; `ED+0x314` = `0x21b`; `ED+0x088` = `0x3053d13` | halted, **bits 9:8 = 1: EL1** |
| A9 | `ED+0xfb4` = `0x1`; x0 = 0 | |
| A10 | `dlr_el0` = `0x803d59484` | **the spin, as predicted** |
| A11 | `dspsr_el0` = `0x600003c4` | EL1 with SP_EL0 selected (not `0x3c5` as I expected), all masked, Z and C set |
| A12 | `sctlr_el1` = `0x30d50800`; `midr_el1` = `0x611f0050` | MMU, D-cache, I-cache all off; EL1 register reads work in debug state |
| B2/B3 | `msr dlr_el0, x0` no error; read back `0x854fd4000` | **resume address is writable** |
| B5 restart | `ED+0x314` = `0xa0b`; `ED+0x088` = `0x3053c02`; marker `0xC0DEBEEF` at `P+0x100` | **redirect works, MMU off** |
| re-halt | `dlr_el0` = `0x854fd4018`; x1 = `0xC0DEBEEF`; x2 = 4; x3 = `0x30d50800` | stub ran at EL1 and reached its spin |

Not run: B0 (load/store through the instruction register).

### Stage C implementation spec

Files: `tools/ios-kpp-probe/mboots-v9.S`, `tools/ios-kpp-probe/kcall16.m`.

**C.1 Entry point: `_mboots_v9_cpu1_pen_start`, unchanged.**

- Load the resume address with `pen->pen_pa` (the pen template is copied to
  offset 0 of the pen page; the label is at offset 0 after `.p2align 4`;
  assert `mboots_v9_cpu1_pen_start` is the first byte copied).
- No `dspsr_el0` change. The pen's first three instructions are
  `msr daifset, #0xf; msr spsel, #1; isb`, which is legal at EL1 and selects
  SP_EL1 itself. Leave `0x600003c4`.
- No register setup from the debugger. The pen initialises everything it
  uses: x20/x21 from PC-relative literals, `sp`, x22 (MPIDR), x23
  (generation), w25 (flags), w24 (error).
- The MMU-off transition (label `1:` to the `PARKED` store) is a no-op on the
  measured state: `sctlr_el1` = `0x30d50800` already has bits 0, 2 and 12
  clear, so the three `bic` and the `msr` rewrite the same value; `dc cvac`,
  `ic iallu`, `tlbi vmalle1` are legal with the MMU off. No new label is
  needed.
- Mailbox must be exactly as `mboots_prepare_cpu1_pen` leaves it: command
  `ARM`, flags 0 (or `STOP_ENTERED` for a Gate 2 style stop at label `78`).

**C.2 Loader changes (`kcall16.m`).**

| Where | Change |
|---|---|
| new option | `--cpu1-debug` next to `--warm-smp` (implies warm-smp); new stage `cpu1-pen-debug` beside `cpu1-pen` |
| `mboots_prepare_cpu1_pen` | after the final `memcpy` of the pen code and after the mailbox is filled: `sys_dcache_flush(pen->user_page, MBOOTS_CPU1_PEN_SIZE)` + `dsb`. **Required:** cpu1 now reads code, literals, stack and mailbox with its caches off, straight from DRAM. Today only the mailbox struct is flushed. The fake-vtable clone can stay (unused) |
| `mboots_offline_secondary_cpu` | in debug mode call it with `pen == NULL`: the plain path (signature guards, `ml_is_quiescing` 0 -> 1 -> 0, synchronous `processor_exit`, second-call proof). Do **not** call `mboots_arm_cpu1_intercept`, `mboots_restore_cpu1_intercept`, the exit worker thread, or touch halt site 0 / the 60 pivot bytes for cpu1 |
| new `mboots_deliver_cpu1_by_debug(pen)` | the sequence below |
| `stage_mboots` call site (`mboots_offline_secondary_cpu(warm_smp ? &cpu1_pen : NULL, ttep)`) | debug mode: `mboots_offline_secondary_cpu(NULL, ttep); mboots_deliver_cpu1_by_debug(&cpu1_pen);` |
| `WARMSMP1` patch | unchanged (`mailbox_pa`, `generation`) |
| terminal checks | reuse the block at the end of `mboots_offline_secondary_cpu`: status == `PARKED`, `observed_generation` and its inverse, `observed_mpidr & 0xff == 1`, `ERROR` -> die with `mailbox->error` |
| `g_cpu1_fail_closed_reboot` | set true immediately before the `PE_cpu_start` call and never cleared |

`mboots_deliver_cpu1_by_debug`, in order (all values as measured in Stage
A/B; `S` = slide):

1. Before the offline call: `ml_io_map(0x202110000, 0x1000)` -> `ed`,
   `ml_io_map(0x202140000, 0x1000)` -> `h`. Read cpu1 data pointer
   (`pen->discovery`), check + 0x1c0 == `0x202110000`.
2. After the offline call: save cpu1 data + 0x1a0, + 0x1b8 (expect 0, 0) and
   + 0xb8 (expect physical of `0xfffffff00718b00c+S`); write `ed`, `h`, 0.
   Write `0xffffffff` to the latch (`0xfffffff007843880+S`).
3. `PE_cpu_start`(`0xfffffff00779456c+S`)(`[cpu1 data + 0x40]`, 0, 0) ->
   expect 0.
4. Poll r32 `ed+0x314` up to 1 s for bit 0. Die (fail-closed) if absent.
5. Halt routine `0xfffffff0072d9494+S`(1, 10000000) -> expect 0. On -6 retry;
   anything else die.
6. r32 `ed+0x088`: require `(v & 0x3f) == 0x13`, `(v >> 8) & 3 == 1`, bit 6
   clear. r32 `h`: bit 28.
7. w32 `ed+0xfb0` = `0xc5acce55`; r32 `ed+0xfb4` bit 1 clear.
8. Read `dlr_el0` (`0xD53B4520`, `0xD5130400`, transfer registers): require
   == physical of `0xfffffff007189484+S`. This is the "core is where we think
   it is" gate.
9. Census (see C.3; **corrected in section 13: the `cpacr_el1` read is expected to set the error bit on this core, because the monitor's trap is armed. Read it last, treat the error bit as the result, clear it with `ed+0x090` = 4 and continue; do not die on it**): read and log `cpacr_el1` (`0xD5381040`), `sctlr_el1`
   (`0xD5381000`), `vbar_el1` (`0xD538C000`), `tcr_el1` (`0xD5382040`),
   `ttbr1_el1` (`0xD5382020`), `actlr_el1` (`0xD5381020`). Require
   `sctlr & 0x1005 == 0`.
10. `movz`/`movk` x0 = `pen->pen_pa`; `0xD51B4520`; read back; require equal.
11. w32 `h` = `0x40000000`. r32 `ed+0x314`: bit 4 clear, bit 11 set.
12. Poll `mboots_mailbox_status(pen)` for `PARKED` or `ERROR`, 1 s.
13. Hygiene, only after a terminal status: restore cpu1 data + 0xb8, + 0x1a0,
    + 0x1b8 to the saved values; latch to `0xffffffff`; r32 `h` and log it
    (expected 0; if bit 30 or 31 is still set, write 0).

After every instruction word: poll `ed+0x088` bit 24, require bit 6 clear;
on bit 6 write `ed+0x090` = 4 and die.

**C.3 What is new compared with the vtable route.**

| Item | Risk | Handling |
|---|---|---|
| cpu1 never ran the kernel's start path | Everything `common_start`/`arm_init_cpu` programs is at reset value on this core: `cpacr_el1` (FP/SIMD enable), `vbar_el1`, `tcr`/`ttbr`/`mair`, `actlr`, the core's implementation-defined tuning registers, timer and PMU control. On the vtable route cpu1 arrived with all of these set by XNU. **This is the main open item.** The pen uses none of them. m1n1's warm secondary entry sets stack, VBAR and thread register itself [P]; whether it relies on FP being enabled or on the tuning registers is not something I checked | Step 9 logs the values. If `cpacr_el1` is not `0x300000`: do not write it through the instruction register (on the A9 that write traps into the monitor, from debug state, with the monitor's debug disabled: untested); have the m1n1 secondary entry do what its cold secondary path does for a fresh core, in the place the warm build already allows a CPACR write |
| Monitor per-core setup | cpu1 passed through the monitor's reset entry before reaching the kernel vector (it arrived at EL1 with sane state [M]). Whether the monitor expects a later call from that core (the first CPACR trap) before it considers the core initialised is unknown [A] | watch for a monitor panic at the first CPACR write on cpu1; that is the m1n1 step above, not the pen |
| + 0xb8 = 0, mappings in CPU data | harmless after cpu0 leaves XNU; while XNU still runs, a non-null + 0x1a0 makes the sleep and panic paths write to the block | step 13 restores them |
| Debug block left unlocked, latch set | cosmetic; the latch blocks a later halt by the kernel routine | step 13; relocking is not needed |
| Status after restart | `0x3053c02`, `0xa0b` measured: normal | step 11 |
| Driver object state | `PE_cpu_start` told the CPU driver the core is started while the scheduler says offline. The warm handoff does not go through per-CPU driver calls afterwards (the reboot path goes straight to the platform halt [P]) | none |
| Pen page | user page, wired; must stay until m1n1 owns cpu1, as today [P]. The identity mapping in the loader's TTBR0 is no longer used by cpu1 but is still checked by the existing code; leave it | none |
| Stale data on cpu0's side | cpu1 writes status with caches off; the loader already reads the mailbox after a flush and this is how `PARKED` is read today [P] | none |

**C.4 Proof.**

- **Gate 3 by debug delivery** (stage `cpu1-pen-debug`, then the deliberate
  reboot as in `stage_cpu1_pen`): step 8 shows `dlr_el0` = the spin; step 10
  reads back `pen_pa`; mailbox status `0x5041524b` with valid inverse,
  `observed_generation == generation`, `observed_mpidr & 0xff == 1`,
  `trace_sequence == 2`, `last_pc` inside the pen page. No vtable or text
  write happened.
- **Gate 4** (`warm-experiment.sh smp` with `--cpu1-debug`): unchanged
  criteria: `cpu1_before = 1`, `cpu1_after = 1`, synchronous call returns
  `MPIDR_EL1 = 1`, `cpu1_still_alive = 1`.

## 13. Can the debug route neutralise the EL3 monitor on A9?

Added 2026-11-26, eighth pass. Sources: the monitor facts are from this
project's own audit of the exact 20H350 image
(`docs/kpp/WATCHTOWER-MONITOR-RE.md`, `WATCHTOWER-FUNCTION-MAP.md`; marked
**[W]**, not redone). Architecture rules are from Arm's published
machine-readable pseudocode and register descriptions, fetched today
(2026-03 release, mirrored at
<https://www.scs.stanford.edu/~zyedidia/arm64/shared_pseudocode.html> and
<https://df.lth.se/~getz/ARM/SysReg/ext-edscr.html>, `AArch64-cpacr_el1.html`,
`AArch64-mdcr_el3.html`). **I could not fetch the manual PDF, so I cite the
pseudocode function or register field by name instead of section numbers.**
Marked **[ARM: name]**. None of it is checked on Apple hardware.

### Answer first

- **Not directly.** With secure debug disabled, Debug state gives no access
  to EL3 at all: the instruction that would trap to EL3 becomes UNDEFINED,
  `DCPS3` is UNDEFINED, and a halt cannot land inside EL3. The monitor's own
  registers (`SCR_EL3`, `CPTR_EL3`) cannot be reached. **[ARM]**
- **But the monitor has a per-core state in which it is already off, and the
  debug route can capture a core in it.** Right after an accepted handshake a
  core has `CPTR_EL3 = 0`, `CPACR_EL1 = 0x300000` (full FP), and nothing
  traps; the only thing that re-arms it is the next IRQ taken on that core
  **[W]**. A halted core takes no interrupts. So: halt the core at that
  point, steer the interrupt controller away from it, redirect it. That core
  then never enters the monitor again. It works only as long as no IRQ
  exception reaches that core; FIQ is never routed to EL3 **[W]**.
- **Debug state gives a safe probe of the monitor's trap state.**
  `mrs x0, cpacr_el1` on a halted EL1 core: a value means "not armed", the
  error bit means "armed". Neither enters the monitor **[ARM]**. From EL1 the
  same read is an unknown access and sets the monitor's sticky fault **[W]**.
- **One cheap experiment decides whether Apple's core follows the rule**
  (E2 below). If it does not, the outcome is better than anything above.
- **Warning for the Stage C run in progress:** my census reads `cpacr_el1` on
  the debug-delivered cpu1. That core is in the "armed" state, so the read is
  expected to set the error bit. The spec said "die on the error bit"; that
  is wrong for this one read. Corrected in the spec (step 9).

### 13.1 Architecture

| # | Question | Rule | Source |
|---|---|---|---|
| a | Halt request while in EL3, secure debug disabled | Halting is allowed only if invasive debug is enabled for the *current* security state. In EL3 (secure) it is not, so the request stays pending and the core halts at the first instruction after it returns to the normal world | [ARM: `HaltingAllowed`] |
| b | In Debug state at EL1, `msr cpacr_el1, x0` with `CPTR_EL3.TCPAC` = 1 | **UNDEFINED.** No exception to EL3, register not written. With `TCPAC` = 0 it is an ordinary write. The same holds for the read | [ARM: `CPACR_EL1` access pseudocode, `EL3SDDUndef`] |
| b | FP/SIMD instruction with `CPTR_EL3.TFP` = 1 | UNDEFINED in the same way | [ARM: `AArch64_CheckFPAdvSIMDTrap`] |
| b | What "UNDEFINED in Debug state" does | exception "taken" to EL1 without leaving Debug state: no vector, `ESR_EL1` written, `ELR_EL1`/`SPSR_EL1` become arbitrary, cumulative error bit set | [ARM: `AArch64_TakeExceptionInDebugState`] |
| b | An exception to EL3 from Debug state at all | asserted impossible while `EDSCR.SDD` = 1 | [ARM: same function, `assert target_el != EL3 \|\| EDSCR().SDD == '0'`] |
| b | `smc` | UNDEFINED when `SCR_EL3.SMD` = 1; otherwise a monitor call. The pseudocode has no secure-debug-disabled branch for it, and the assert above says it cannot be taken: not defined for our case. Do not execute `smc` in Debug state | [ARM: `AArch64_CheckForSMCUndefOrTrap`] |
| c | `DCPS3` with `SDD` = 1 | UNDEFINED | [ARM: `DCPSInstruction`] |
| d | Any difference between Debug state and normal execution for EL3 traps | exactly this one: every EL3 trap becomes UNDEFINED. Which wins when two traps apply is implementation defined | [ARM: `EL3SDDUndefPriority`] |
| e | Can external debug mask the interrupts that enter EL3 | no. `EDSCR.INTdis` masks interrupts taken to the normal world; those taken to the secure world only if secure invasive debug is enabled. (A halted core takes no interrupts at all.) | [ARM: `EDSCR.INTdis`, `ExternalDebugInterruptsDisabled`] |
| f | Halt on reset with secure debug disabled | the reset catch is recorded, the halt happens "if halting is allowed", i.e. not in EL3: the core runs the monitor's reset code and halts at its first normal-world instruction | [ARM: `CheckResetCatch`] |
| | `EDSCR.SDD` | read-only; in Debug state entered from the normal world it is the inverse of "secure invasive debug enabled" (the authentication signals), not a writable control | [ARM: `EDSCR.SDD`] |

Measured and consistent: `ED+0xfb8` = `0xaf` (secure invasive = 2, disabled),
`EDSCR` bit 16 set on the halted EL1 core **[M]**.

### 13.2 The monitor, as far as it matters here [W]

- Image: `ExtraData` of the kernelcache im4p, already extracted
  (`build/kpp/watchtower-20H350/watchtower-monitor.macho`). Nothing to fetch.
- It writes no debug register and not `MDCR_EL3`. Debug behaviour is decided
  by the hardware authentication signals alone.
- Per core it owns `SCR_EL3`, `CPTR_EL3`, `TPIDR_EL3`, `CPACR_EL1` and a
  stack. Everything else is global.
- Three per-core states:

| State | `SCR_EL3` | `CPTR_EL3` | `CPACR_EL1` | IRQ goes to | Next monitor entry |
|---|---|---|---|---|---|
| R: after reset entry (secondary init) or any other entry | `0x631` | trap armed | `0x100000` (FP at EL1 only) | EL1 | only a CPACR access or `smc #0x11` |
| I: after an IRQ taken in state H | `0x431` | trap armed | `0x100000` | EL1 | same |
| H: after an accepted handshake | `0x6b3` | 0 | `0x300000` (full FP) | **EL3** | the next IRQ (-> state I); `smc` is disabled |

- A check runs only inside a handshake (the exact `msr cpacr_el1, x0`). No
  timer, no periodic work. A core that never executes a CPACR access and
  never calls the monitor is never checked.
- Checks compare `SCTLR`, `TCR`, `TTBR1`, `VBAR` with the lockdown values and
  walk and hash XNU's image; half of the handshakes (trap-counter bit 2) and
  those arriving while the other core holds the lock are accepted without
  work.

### 13.3 Candidates

| # | Idea | Verdict | Experiment |
|---|---|---|---|
| i | Never touch CPACR (state R or I forever) | Works today and is what the monitor leaves a debug-delivered core in: IRQs normal, monitor never entered. Cost: no FP in user space, which a real Linux userland cannot do without | E1 confirms the state of the delivered core |
| ii | Write `CPACR_EL1` from Debug state | **By the rule: UNDEFINED, no effect, no trap** (armed core). On an unarmed core it is an ordinary write and gains nothing. Only a non-conforming core would make this a win | **E2** |
| iii | A core the monitor never armed | No such core: every reset passes the monitor's entry, which arms the trap before the first EL1 instruction [W]; and the reset catch cannot stop earlier (13.1 f) | E1 |
| iv | Something `MDCR_EL3` leaves open | Nothing found: the monitor does not use it, and secure debug is off in hardware | none |
| v | Halt request pending while the core is in EL3 | Useful, not a bypass: the core halts at the first EL1 instruction after the monitor returns. If the request is made around a handshake, that is exactly the first instruction of state H | part of E3 |
| **vi** | **Capture a core in state H and keep IRQs away from it** | **The candidate.** In state H nothing traps and FP is fully on. The monitor returns only through an IRQ exception on that core. FIQ is never routed to EL3 [W] | **E3**, then E4 |

**E1 (safe; part of Stage C).** On cpu1 halted in the reset spin:
`0xD5381040` (`mrs x0, cpacr_el1`). Expected: error bit 6 in `ED+0x088`
(armed, state R). Clear with `ED+0x090` = 4. If it returns a value instead,
record it: `0x100000` with no error would mean the trap is not armed on a
fresh core, which contradicts [W] and would be a finding.

**E2 (cpu1 only, offline; cannot hurt iOS; decides compliance).** Same state.
Load `0x300000` into x0, execute `0xD5181040` (`msr cpacr_el1, x0`).

| Outcome | Reading | Meaning |
|---|---|---|
| error bit set, still halted at EL1 | `ED+0x088` bit 6, bits 9:8 = 1 | conforming. Idea ii dead |
| no error, still EL1; later FP use at EL0 works on that core | | the write went through with the trap armed: **the monitor's only lever on this core is gone** (state R keeps IRQs at EL1). Full neutralisation of a debug-delivered core |
| bits 9:8 = 3 | halted in EL3 | the trap was taken in Debug state: we would have Debug state at EL3 and could write `CPTR_EL3`/`SCR_EL3` directly. Not expected |
| core unresponsive | | reboot; nothing learned beyond "do not" |

**E3 (cpu1 under XNU; same race risk as the first halt tests, so do it on a
core that is online but idle-pinned, or accept a few hangs).** Halt cpu1 at
EL1 while XNU runs on it; `mrs x0, cpacr_el1`. Value `0x300000` = state H
(not armed); error bit = state I (inside interrupt handling). Repeat to
measure how often each occurs. This validates the probe and shows that state
H is the normal resting state of a running XNU core.

**E4 (the real test of vi; after Stage C).** Take cpu1 while it is in state H
instead of through a reset:

1. From cpu0, retarget every interrupt source away from cpu1 at the interrupt
   controller (per-source target mask), so no IRQ can be asserted to it.
2. Halt cpu1 at EL1; probe (E3). If armed, restart and retry.
3. In state H: redirect to the pen / m1n1 as in Stage B.
4. In our code on cpu1: use FP at EL1 and EL0, write `CPACR_EL1` freely.
   Expected: no trap, ever.
5. Negative control: let one IRQ reach cpu1. Expected: the next CPACR write
   traps (state I).

XNU must already consider cpu1 gone, as in Stage A, but without a reset
(a reset puts the core back in state R). That needs a way to take a running
core out of the scheduler and leave it powered: the existing pen route does
exactly this [P]. So E4 = existing pen "ENTERED" + probe + interrupt
retargeting, and the debug route contributes the probe and the guarantee
that the core is caught between interrupts.

### 13.4 What a positive result means

- **vi positive:** a core can run a normal Linux kernel image (its own
  `TTBR1`, `TCR`, `VBAR`, full FP) with the monitor dormant. The constraint
  moves from "keep XNU's translation state" (C\*) to "this core never takes
  an IRQ exception". Interrupts would have to arrive as FIQ, be polled from
  the FIQ timer tick, or be handled by another core. Whether the A9's
  interrupt controller can deliver ordinary sources as FIQ I did not check;
  without that, at least one core must stay IRQ-capable and therefore
  monitor-bound, or the system polls.
- **E2 positive (unlikely):** no constraint at all on a debug-delivered core.
  C\* would no longer be needed on the A9.
- **Neither:** nothing changes; C\* remains the way.
- **A8 (iPod):** same monitor family, so the state table should carry
  (not re-audited for the A8 image here). Whether the A8's debug blocks
  answer on retail hardware is unknown; KTRW names only A9, A10, A11. The
  section 11 reads are the first step there too.

### Gate 3 by debug delivery: measured (2026-11-26) [M]

- Census at the spin: `dlr` = `0x803c09484`, `dspsr` = `0x600003c4`, `sctlr`
  = `0x30d50800`, `vbar` = `0x803c0a000`, `tcr` = `0x140008000`, `ttbr1` = 0,
  `actlr` = 0.
- `mrs x0, cpacr_el1` in Debug state set the error bit (`0x3053d53`), cleared
  with `ED+0x090` = 4 (`0x3053d13`): the monitor's trap is armed on a freshly
  reset core and the access is UNDEFINED in Debug state, as section 13
  predicted.
- Resume address set to the pen and read back; restart `0xa0b` / `0x3053c02`.
- Mailbox `0x5041524b` (`PARKED`), MPIDR `0x80000001`, error 0, trace 2.
  Hygiene done, `H` = 0. No vtable or text write.

## 14. KTRR-clean route on the iPad: cpu1 primary, cpu0 by debug

Added 2026-11-26, ninth pass. Owner's rule: the rehearsal may use only steps
legal on a KTRR device. Read for this: `kcall16.m` (`stage_mboots`,
`mboots_*`), `mboots-v9.S` (pivot, gateway, trampoline, pen), m1n1 branch
`warm-entry-2` (`start.S`, `warm_start.inc.S`, `warm_entry.c`), iPad
kernelcache. Marks as in section 12, plus **[m]** = m1n1 source.

### Answer first

- **Almost all of today's `mboots` writes go away.** What remains is: user
  memory, four words of writable kernel data, one flag, calls of existing
  kernel functions, and the debug blocks.
- **The final handoff no longer needs a text patch.** XNU reaches its
  platform halt through a virtual call on a heap object (`0xfffffff007791d54`
  ..`70`: object at `0xfffffff0078e6f60`, slot + 0x648) **[B]**. Give that
  object a cloned vtable whose slot points at an instruction that already
  exists in kernel text: the `b .` at `0xfffffff007189484`. After its normal
  shutdown XNU then parks cpu0 by itself, in locked code. Data-only.
- **cpu1 becomes the entry core with one new assembly stub** (pen page,
  MMU off): it waits until cpu0 is parked, halts it, turns off the watchdog,
  copies the staged payload to the canvas and enters m1n1's normal `_start`.
- **m1n1 needs three changes:** do not require inherited `TCR`/`MAIR` (a
  debug-delivered core has reset values **[M]**), make the boot-CPU index 1,
  and skip the kernel-text restore record.
- **cpu0 is recovered from m1n1 over the USB proxy**, not from stub code:
  redirect the halted cpu0 into XNU's own power-down routine, start it with
  the PMGR write m1n1 already uses for this SoC family, catch it in the
  zero-handler spin. Every step can be typed from the Mac.
- First risky step of the whole route: the vtable swap + `reboot()` (D4).
  D1 to D3 are reversible or cpu1-only.

### 14.1 Audit of the existing path

| Write | Where | Under KTRR |
|---|---|---|
| Pen page: user allocation, `mlock`, template copy, mailbox | `mboots_prepare_cpu1_pen` | legal, kept |
| Identity alias of pen/canvas in the loader's pmap (`p_pmap_map_in`) | same, `stage_mboots` | legal call, **not needed** (nothing of ours runs with the MMU on) |
| `mboots_lock_range_el1`, `mboots_lock_ttbr0_code_page` (leaf permission edits so EL1 can execute our pages) | `stage_mboots` | **illegal purpose**, drop |
| Cloned L1/L2/L3 tables for the canvas (`mboots_wired_store64`) | `stage_mboots` | old cpu0 route only, drop |
| Fake CPU-driver vtable + vptr swap | `mboots_arm_cpu1_intercept` | data-only, legal, but old cpu1 route; drop |
| 60 pivot bytes over the halt functions (`mboots_write_halt_site`) | arm + `stage_mboots` | **illegal** (kernel text) |
| Pivot: `msr ttbr0_el1`, branch to gateway | `mboots-v9.S` | **illegal** (own code, EL1, MMU on) |
| Gateway: late copy, cache clean, jump | `mboots-v9.S` | **illegal** as run today; the copy moves to cpu1 |
| Direct gateway in `kalloc` memory with the no-execute bits cleared (`p_physwrite8(g_pte + 6, ...)`) | `stage_mboots` | **illegal** |
| Restore record for the patched text sites | m1n1 `warm_restore_loader_sites` | not needed |
| `ml_is_quiescing` 0 -> 1 -> 0 | `mboots_offline_secondary_cpu` | legal, kept |
| `processor_exit`, `cpu_to_processor`, `PE_cpu_start`, halt routine, `ml_io_map` | kernel calls | legal, kept |
| cpu1 data + 0xb8, + 0x1a0, + 0x1b8; halt latch | debug delivery | legal, kept |
| Trampoline: `SCTLR` off, watchdog stores, `x0` = boot args, jump | `mboots-v9.S` | legal **on cpu1** (MMU already off); reused |
| `mboots_preserve_adbe_scanout` | `stage_mboots` | not audited here; keep only if it is kernel calls and data |
| `sync()`, `reboot(0)` | `stage_mboots` | legal, kept |

**New minimal set:** pen page (user, flushed); stage buffer (user, wired,
flushed) plus its page list; `ml_is_quiescing`; cpu1 data + 0xb8 / + 0x1a0 /
+ 0x1b8; halt latch; one `kalloc` block holding a copy of the platform
object's vtable; that object's vptr; debug-block registers of both cores.

### 14.2 cpu1 as m1n1's entry core

**What `_start` needs [m]:** EL1, MMU and caches off, `x0` = physical address
of the boot-args block, body already at its physical place, nothing else. It
selects SP_EL1 and its own stack, relocates itself, and is position
independent. `warm_cstar_capture` only reads four registers and two words of
the boot args.

**What breaks on a debug-delivered core [m] + [M]:**

| Item | Today | Change (m1n1) |
|---|---|---|
| `m1n1_main`: requires inherited `TCR` (16K, T0SZ 25) and `MAIR` = `0x0c08044f00bb44ff`, then `mmu_init_warm` | cpu0 arrives with XNU's values | measured on cpu1: `tcr` = `0x140008000`, translation registers reset. Add a handoff flag "fresh core": skip the two checks and use the cold `mmu_init()` (own tables, own `TCR`/`MAIR`) |
| `warm_cstar_capture` record | XNU's `TTBR1`/`TCR`/`SCTLR`/`VBAR` | on a fresh core it records reset values; mark the record invalid when the flag is set so nothing later builds on it |
| `warm_restore_loader_sites` | restores patched text | no record exists; it already returns on "missing". No change |
| Boot CPU identity (`boot_cpu_idx`, `boot_cpu_mpidr` in `smp.c`; spin-table slot; `smp_warm_release_cpu1`) | boot core is affinity 0, the parked secondary is 1 | set from `MPIDR_EL1` at entry instead of assuming 0; make the "release parked secondary" target "the other core"; `WARMSMP1` record gains the secondary's CPU index |
| FP | inherited `CPACR` = `0x300000` | state after reset is `0x100000` [W]: FP works at EL1, which is all m1n1 needs. **Never write or read `CPACR_EL1`** on this core (trap is armed). The warm build already avoids it |
| Watchdog | trampoline turns it off before the jump | the new stub does the same stores |
| Display, USB, PMGR bring-up | assumes XNU is stopped | true once cpu0 is halted (stub step 4) |

**Who places the body:** the cpu1 stub, MMU off, after cpu0 is halted. The
canvas (`MBOOTS_V6_CANVAS_PA`, 12 MiB, the last framebuffer bank) is being
scanned out and is not ordinary kernel memory; today the gateway copies into
it at the last moment for the same reason. The loader keeps building the
stage (trampoline slot, ADT, boot args, body) in wired user memory exactly as
now, flushes it, and passes a **page list** (the user buffer is not
physically contiguous) in the pen page.

**New template `_mboots_v9_cpu1_primary_start`** (`mboots-v9.S`, same page
layout as the pen: code at 0, mailbox, stack; entered by debug with the
resume address = `pen_pa`):

1. As the pen, lines 119 to 200: mask, `spsel`, stack, EL/MPIDR checks,
   mailbox validation, publish `ENTERED` (reuse verbatim).
2. Publish `PARKED`. Wait (`wfe` + poll) for command `TAKE` (new, same
   inverse/generation checks as `RELEASE`). In test stages the command
   selects D1/D2 actions instead.
3. Poll cpu0: w32 `0x202040000` = `0x80000000`; wait bit 28; unlock
   `0x202010fb0`; execute `mrs x0, dlr_el0` + `msr dbgdtr_el0, x0`
   (`0x202010084`, poll `0x202010088` bit 24, read `0x202010080`/`08c`);
   compare with the expected park address from the mailbox (virtual address
   of `0xfffffff007189484+S`). Not equal: restore x0, w32 `0x202040000` =
   `0x40000000`, wait, repeat. Equal: leave cpu0 halted, publish `CPU0_HELD`.
4. Watchdog stores as trampoline lines 244 to 262 (`wdt_base` literal).
5. Copy the stage: for each page-list entry, 16 KiB from source page to
   `canvas + i * 0x4000`. Publish `COPIED`.
6. `x0` = boot-args address, branch to the m1n1 entry (both from the
   mailbox, inverse-checked, inside the canvas).

Everything in step 3 uses only offsets and widths measured on this iPad.
The stub must save cpu0's x0 before clobbering it only in the "not yet
parked" case (it restarts XNU there).

### 14.3 cpu0 from cpu1

| Option | Verdict |
|---|---|
| (a) Halt cpu0 wherever it is and reuse it | Halt: fine [M for cpu1]. Reuse without reset: not allowed by the rule (a locked core cannot run our code with the MMU on). Halt is used, reuse is not |
| (b) Let XNU take cpu0 down | Not as a processor exit (it is the boot processor) and not as system sleep (that needs every core idle, and cpu1 is ours). **But XNU can park it**: the vtable swap above makes the end of `reboot()` an endless loop in kernel text. That is the handoff point |
| (c) Reset cpu0 and catch it | The plan below |

**cpu0 reset and catch, driven from m1n1 on cpu1 (proxy `read32`/`write32`,
MMU on, device memory mapped by m1n1; exact offsets only, a hole is an SError
on our own core):**

| # | Step | Basis |
|---|---|---|
| 1 | cpu0 is halted at the park loop, EL1, MMU on (left so by the stub) | [M] mechanism |
| 2 | Write 0 to cpu0 data + 0xb8 (physical address recorded by the loader in the mailbox) | [B], [M] on cpu1 |
| 3 | Through `0x202010084`: `movz x0, #1`; load the virtual address of the kernel's sleep routine into x1 with `movz`/`movk` (register field 1), `msr dlr_el0, x1` (`0xD51B4521`). The routine is the one ending in the `wfi` at `0xfffffff00718bbc4` (iPad; T8010 `0xfffffff007194d44`): with x0 = 1 it sets deep-sleep and "may power down", then `wfi` forever | [B] T8010 body; iPad entry address to be confirmed from the kernelcache before the run |
| 4 | Restart: w32 `0x202040000` = `0x40000000`. Poll `0x202010314` bit 0 until clear (core off) | [M] registers; power-down of the boot core outside sleep [A] |
| 5 | Start: m1n1's own `smp_start_cpu` writes for this SoC family: PMGR base (ADT `/arm-io/pmgr` `reg[0]`) + `0xd4000`: + 0x4 = `1 << 0`, + 0x8 = `1 << 0` | [m] used for cpu1 on every cold boot; for core 0 [A] |
| 6 | Poll `0x202010314` bit 0 set; halt (bit 31, wait bit 28); read `dlr_el0`: expect the physical address of `0xfffffff007189484+S` | [M] on cpu1 |
| 7 | Redirect to m1n1's secondary entry (`_warm_secondary_start`: x1 = stack top, then `msr dlr_el0`), restart; core joins the spin table | [P] entry, [M] redirect |

Alternatives if step 4 or 5 fails: the architectural warm-reset request
(`ED+0x310` bit 1; the offset exists [B], the function is [ARM] and
untested); halt-at-reset (`H` bit 29 [K], untested on A9) set before step 4
instead of relying on the zero handler.

First risky step: 3/4 (boot core power-down by redirected kernel code). A
failure leaves cpu0 halted or dead and m1n1 single-core: still a usable
state.

On T8010 the same table holds with: 64-bit halt register; step 2 is
`lockdown_done` = 0 instead of the zero handler (physical write from our
core; XNU is dead, so the idle hazard is gone); the catch address is the
physical address of `0xfffffff007190438`.

### 14.4 Order, and what cpu1 must cover alone

1. Loader: build stage and page list, pen page with the primary stub, flush
   both; clone the platform object's vtable into `kalloc` memory with slot
   + 0x648 = `0xfffffff007189484+S`; record cpu0 data physical address,
   park address, canvas, boot args, entry, watchdog base in the mailbox.
2. Loader: cpu1 offline, zero handler, start, halt, redirect to the stub,
   restart; wait `PARKED`; restore cpu1 data fields.
3. Loader: display preparation as today, `sync()`.
4. Loader: swap the platform object's vptr (read back), set command `TAKE`,
   flush, `sync()`, `reboot(0)`. Nothing from the loader runs after this.
5. XNU: normal shutdown (drivers quiesced, filesystems unmounted), then the
   halt call lands in the loop. cpu0 is alive but inert.
6. cpu1 stub: step 3 of 14.2 detects the park, holds cpu0, watchdog off,
   copy, enter m1n1.

During the gap (from `reboot()` until m1n1 is up) only XNU's own shutdown
runs; the watchdog is still serviced by iOS until late in shutdown and has a
deadline of about a minute after that [m comment], so the stub's poll loop
must not wait longer than a few seconds once shutdown has finished, and must
do the watchdog stores before the copy. AOP and PMU are left as XNU's
shutdown leaves them, as in the existing warm handoff [P].

### 14.5 Staged tests

| Stage | What runs | Pass evidence |
|---|---|---|
| D1 | Stub delivered as in Gate 3; command `D1`: r32 `0x202010314`, `0x202010088`, `0x202040000`, `0x202010fb4` into mailbox words; back to `wfe`. iOS keeps running | mailbox: `0x20b`-like power status, `0x...02` status, 0, `0x3`; iPad alive; loader then reboots normally |
| D2 | Command `D2`: halt cpu0, unlock, save x0, read `dlr_el0` and `dspsr_el0`, restore x0, restart; results in mailbox | mailbox: acknowledge seen, a kernel or user PC, error bit clear; **iOS continues** after the restart. Repeat 100 times |
| D3 | Command `D3` = D2 but with cpu0's handler zeroed and the redirect of 14.3 steps 3 to 6 done by the stub; ends with cpu0 halted at the spin and `CPU0_CAUGHT` in the mailbox | mailbox word + recorded `dlr` = spin address. iOS is dead after this; read the mailbox through a second boot is not possible, so the stub also paints a framebuffer strip (reuse the trampoline's milestone-6 code) |
| D4 | Full order of 14.4 with the m1n1 changes of 14.2; cpu0 left halted in the park loop | m1n1 USB device enumerates on the Mac; `iodev_whoami`; proxy `mrs MPIDR_EL1` = `0x80000001`; proxy r32 `0x202010314` shows cpu0 halted (bit 4) |
| D5 | From the Mac through the proxy: 14.3 steps 2 to 7 | each read as listed; finally the spin-table call on the other core returns `MPIDR_EL1` = `0x80000000` |

**Measured on the A9 iPad since (reported 2026-11-26) [M]:**

- D1 and D2 pass: cpu1, delivered by debug registers with no kernel text
  write, halted, inspected and restarted cpu0 100 times with iOS alive.
- The m1n1 debug-entry body runs on cpu1 next to a live iOS up to "MMU
  ready" (recorder stages 10 12 13 20 21 22 25 26, no fault).
- Full takeover (cpu0 halted by cpu1, then copy and enter m1n1): two flights,
  no m1n1 USB device. Stages after 0x26 (power manager, USB) not observed.
  That simplified take halts cpu0 without letting XNU shut down first; the
  14.4 handoff (data-only vtable swap) is not implemented yet.

D1 and D2 cost nothing if they fail (reboot). D3 is the first that ends iOS.
D4 is the first that depends on the vtable swap and on the m1n1 changes.

## 15. iPhone 7 on iOS 14.1 (18A8395)

Added 2026-11-26, tenth pass. Input:
`build/kc/iphone7/18A8395__iPhone9,3/kernelcache.release.iPhone9,1_3`
(xnu-7195.0.46, RELEASE_ARM64_T8010, same file for iPhone9,1 and 9,3). All
addresses unslid, **[B14]** = read in this kernelcache with the same script
as before. "How found" says how to re-check each one. No device tree or iBoot
of 18A8395 was fetched; hardware addresses are taken from the 19H422 device
tree and must be confirmed by the first read (R0).

### Answer first

- **The plan does not change.** 14.1 has the same lock code, the same reset
  vector shape, the same `lockdown_done` spin before the lock writes, the
  same halt routine with a 64-bit halt register, and the same production
  gate on the debug mappings.
- **Every address differs, and four CPU-data offsets differ** (all + 8
  compared with 15.8.8): reset handler + 0xc0, debug map + 0x1a8, halt map
  + 0x1c0, block base + 0x1c8. Using the 15.8.8 offsets would write the wrong
  fields.
- **One layout difference:** in 14.1 `__KLD` sits after `__LAST` and is
  writable; the CPU range ends at the end of `__TEXT_EXEC`. No effect on the
  plan.
- **Taking a core offline needs a flag set first**, as on the iPad
  (`0xfffffff007814ae8`, the gate inside `processor_shutdown`).
- **Kernel access:** unc0ver and Taurine both list iOS 14.0 to 14.3 on all
  devices; checkra1n lists A10 on 14.x. A phone booted with checkra1n is
  **not a valid test of the reset-address lock**, because checkra1n's loader
  removes that lock at boot.

### 15.1 KTRR layout [B14]

| Item | Address | How found |
|---|---|---|
| Segments, in address order | `__PRELINK_TEXT` `0xfffffff00564c000`, `__PLK_TEXT_EXEC` `0xfffffff005c9c000`, `__PLK_DATA_CONST` `0xfffffff006d68000`, `__TEXT` `0xfffffff007004000`, `__DATA_CONST` `0xfffffff00709c000`, `__TEXT_EXEC` `0xfffffff007128000`, `__LASTDATA_CONST` `0xfffffff00776c000`, `__LAST` `0xfffffff007770000`, then writable: `__KLD` `0xfffffff007774000`, `__DATA` `0xfffffff007778000` | load commands |
| `__LAST.__pinst` | `0xfffffff007770000`, 0x40 bytes: the seven of 15.8.8 plus `msr s3_4_c15_c2_6, x0` | disassembly |
| Lock writes (lower, upper, lock) | boot: `0xfffffff007271ee0`, `ee4`, `eec`; reset path: `0xfffffff00713845c`, `460`, `468` | scan for the three register encodings; exactly two sites |
| CPU range bounds (`ctrr_begin`, `ctrr_end`) | `0xfffffff0070e3b20`, `0xfffffff0070e3b28` (`__DATA_CONST`) | loaded just before both lock sites |
| CPU range end computation | `0xfffffff007271674`..`b8`: phys(`[0x70e3f78]`) + ~`[0x70e3f90]`, the same "start of `__LAST` minus size of `__LASTDATA_CONST` minus 1" form | so the last executable byte is `0xfffffff00776bfff`, end of `__TEXT_EXEC` |
| AMCC range (`rorgn_begin`, `rorgn_end`) | `0xfffffff007814a00`, `0xfffffff007814a08` (writable `__DATA`) | written at `0xfffffff007271618`, `630` from the limit registers |
| Lock-register table (from `/chosen/lock-regs`) | `0xfffffff0070e3a38`; page-size shift at + 0x9c (`0x70e3ad4`); DRAM base `0xfffffff0070e3e68` | lockdown loop `0xfffffff007271e00` onward; same layout as 15.8.8 |
| Lockdown function | `0xfffffff007271db8`; called once, at `0xfffffff007198a28` | `bl` before the flag store |
| **`lockdown_done`** | **`0xfffffff0077d0e98`** (u32, writable `__DATA`), set at `0xfffffff007198a44` | loaded at `0xfffffff007138434` |
| Reset vector | table `0xfffffff007138000` (`b 0x7138400`), entry `0xfffffff007138400` | first instruction `msr oslar_el1, xzr` |
| **Spin when `lockdown_done` is 0** | **`0xfffffff007138438`** (`cbz w17, .`), before the lock writes | reset path |
| Spins on zero bounds | `0xfffffff007138448`, `0xfffffff007138458` | same |
| Spin on bad/zero reset handler | `0xfffffff0071384e4` (`b .`), **after** the lock: not usable as the catch point | same |
| Accepted reset handlers | `0xfffffff00713c000`, `0xfffffff00713c00c` (as physical addresses) | compared at `0xfffffff0071384b8`..`d4` |

Reset path order is identical to 15.8.8: two permission-register writes
through `__pinst`, one load of `lockdown_done`, the two bounds from locked
memory, the three lock writes, then CPU-data lookup by MPIDR and the handler
check.

### 15.2 CPU data [B14]

| Item | 14.1 | 15.8.8 | How found |
|---|---|---|---|
| CPU data table | `0xfffffff0077d0e18`, 16 bytes per CPU, virtual pointer at + 8 | `0xfffffff00787c968` | halt routine `0xfffffff007273a30`..`3c` |
| CPU driver object | + 0x40 | + 0x40 | `cpu_start` `0xfffffff007272c20` |
| Reset handler (physical) | **+ 0xc0** | + 0xb8 | reset vector `0xfffffff0071384b0` |
| Physical CPU id | + 0x1d0 | + 0x1c8 | reset vector `0xfffffff00713848c` |
| Debug block mapping | **+ 0x1a8** | + 0x1a0 | mapping code `0xfffffff0072726e4`..`710` |
| Block + 0x20000 mapping | + 0x1b8 | + 0x1b0 | `0xfffffff00727271c`..`750` |
| Halt register mapping | **+ 0x1c0** | + 0x1b8 | `0xfffffff007272768`..`a8`, halt routine |
| Block base (physical) | **+ 0x1c8** | + 0x1c0 | `0xfffffff0072726c0` |
| Processor table | `0xfffffff0077b4c80`, one pointer per CPU | `0xfffffff0078527d0` | `0xfffffff007188a74` |

### 15.3 Functions and gadgets [B14]

| Item | Address | How found |
|---|---|---|
| Halt routine (cpu, timeout) | `0xfffffff007273a30` | called from the "Attempting to forcibly halt cpu" site `0xfffffff007281920` |
| its accesses | 64-bit: `ldr x10, [x10]` (`3ab0`, test bit 28), `str x10, [x9]` (`3abc`), poll `ldr x10, [x8]` (`3b3c`) | |
| its returns | 0 halted, -1 timeout, -4 latch held, -5 no mapping, -6 own CPU | `3a60`, `3b38`, `3b68`..`3b78` |
| Halt latch | `0xfffffff007780090` (u32; free = `0xffffffff`) | `0xfffffff007273a68`..`90` |
| Production gate flag | `0xfffffff007814a18` (byte), set only at `0xfffffff007272eb0` when `effective-production-status-ap` is 0 | string reference `0xfffffff007272e6c` |
| Debug mapping code | `0xfffffff0072726a0` onward: debug block and halt block only if the flag is 1; block + 0x20000 always | |
| `ml_io_map` | `0xfffffff00727ef84` | symbol |
| 32-bit read / write | `0xfffffff0071847a0` (`ldr w0, [x0]; ret`) / `0xfffffff00718482c` (`str w1, [x0]; ret`) | byte search |
| 64-bit read / write | `0xfffffff0071847a8` (`ldr x0, [x0]; ret`) / `0xfffffff007184834` (`str x1, [x0]; ret`) | byte search |
| `PE_cpu_start` | `0xfffffff0076fafd8` (tail call, driver method + 0x560) | symbol |
| `cpu_start` call of the driver | `0xfffffff007272c20`..`38` | |
| `processor_exit` | `0xfffffff007188a24` -> `processor_shutdown` `0xfffffff00718405c` | symbol |
| Exit-permission flag | `0xfffffff007814ae8` (u32): zero makes `processor_shutdown` return 5 (`0xfffffff0071840d0`..`f8`) | expect 0 at rest; set 1 around the call, restore 0 (as the iPad loader does with its equivalent) |
| `processor_start` | `0xfffffff00718844c` | symbol |
| `ml_phys_read_double_64` / `write` | `0xfffffff0072789e4` / `0xfffffff007278bec` | symbols |
| Sleep routine's `wfi` / idle `wfi` | `0xfffffff00713cea8` / `0xfffffff0072725d4` | scan |
| Platform halt pointer | `PE_halt_restart` `0xfffffff0077f0bb0`, `PEHaltRestart` `0xfffffff0076f8d08` | symbols; dispatch not re-read for 14.1 |

### 15.4 What the kernel maps on a retail phone

Same as 15.8.8 **[B14]**: block base = `reg-private` of the CPU node; the
kernel maps base + 0 and base + 0x30000 only on development-fused devices
and base + 0x20000 always. On the retail phone CPU data + 0x1a8 and + 0x1c0
are expected to be 0, + 0x1b8 a mapped address, + 0x1c8 = `0x202010000`
(cpu0) / `0x202110000` (cpu1) per the 19H422 device tree. `0x202210000`
(Azad) is not referenced by anything in this kernel; whether a second pair
of blocks exists there stays an open hardware question (section 11.2).

### 15.5 First reads and Stage A for 14.1 (corrected 2026-11-27)

**Superseded in part by 15.9: `0x202310000` / `0x202340000` are NOT cpu1 (they alias cpu0's block; a halt written there stops cpu0). Do not run steps R4, A4 to A10 with those addresses. cpu1's block is not located yet.**

Rewritten after the live results of 15.7/15.8: access is by route A (leaf
entries in our own page table), not `ml_io_map`; the debug blocks that
answer are at `0x2022x0000` / `0x2023x0000`; core offline/start is by the
Mach calls of 15.8. `S` = slide. Debug block = 32-bit, halt register =
64-bit, only the offsets of 11.6. **Never touch `0x2020x0000`..`0x2021x0000`
+ 0 / + 0x30000 (they faulted), and never read a debug block while the
cluster p-state is below 4** (15.8).

Blocks for the performance cores **[M]** for the base, **[I]** for the
pairing: cpu0 `ED0` = `0x202210000`, `H0` = `0x202240000`; cpu1 `ED1` =
`0x202310000`, `H1` = `0x202340000`.

| # | Step | Address / value | Expected | Abort if |
|---|---|---|---|---|
| R1 | `lockdown_done`; CPU range; AMCC range | u32 `0xfffffff0077d0e98+S`; 2 x u64 `0xfffffff0070e3b20+S`; 2 x u64 `0xfffffff007814a00+S` | 1 [M]; ranges consistent | |
| R2 | latch, exit flag | u32 `0xfffffff007780090+S`; u32 `0xfffffff007814ae8+S` | `0xffffffff`; 0 | |
| R3 | Map `0x202f20000` (one page); r64 at + 0x20 = cluster p-state register | bits 4:0 | 1..3 = efficiency states, 4..10 = performance states [I from device tree]; with two busy threads expect >= 4 | reads as 0 or changes meaning: stop and report |
| R4 | Two busy threads; confirm R3 >= 4; then r32 `ED1+0x314`, `+0xfb4`, `+0xfb8`, `+0x088`; r64 `H1` | | `0x20b`, `0x3`, `0xf`, `0x2013c02`; 0 [M for `0x202310000` + 0x314/+ 0x088 and for `0x202240000`] | |
| R5 | Reset-address registers: r64 at `0x202050000`, `0x202150000` (map each page) | | bit 0 = 1; address bits = physical page of `0xfffffff007138000+S` | **untested read on this phone**; the page is mapped by the PMGR driver [DT] and written by iBoot [iB], so it should exist. Do it after R4, alone |
| A1 | Exit flag = 1; Mach `processor_exit`(cpu1 port); exit flag = 0 | 15.8 | success; processor state offline | error: stop, flag back to 0 |
| A2 | cpu0 busy (keeps the cluster in a performance state and keeps cpu0 out of the reset vector); `lockdown_done` = 0 | | | |
| A3 | Mach `processor_start`(cpu1 port) | | returns at once | |
| A4 | Check R3 >= 4, then poll r32 `ED1+0x314` bit 0 (up to 1 s); then `lockdown_done` = 1 | | powered | not powered after 1 s: `lockdown_done` = 1, stop. **Do not go and read `0x202110314`** |
| A5 | Halt: w64 `H1` = `0x80000000`; poll r64 `H1` bit 28 and r32 `ED1+0x314` bit 4 (100 ms) | | both set | neither: w64 `H1` = 0, stop |
| A6 | r32 `ED1+0x088` | | status `0x13`, bits 9:8 = 1 | |
| A7 | w32 `ED1+0xfb0` = `0xc5acce55`; r32 `ED1+0xfb4` | | bit 1 clear | |
| A8 | Through `ED1+0x084` (poll `ED1+0x088` bit 24, bit 6 clear): save x0 (`0xD5130400`, read `+0x080`/`+0x08c`); `mrs x0, dlr_el0` (`0xD53B4520`) + `0xD5130400` | | physical address of `0xfffffff007138438+S`: **the core is in the loop before the lock writes** | another address: record it; restore x0; go to A10 |
| A9 | Identify the core: `mrs x0, mpidr_el1` (`0xD53800A0`) + `0xD5130400`; `mrs x0, sctlr_el1` (`0xD5381000`) + `0xD5130400` | | MPIDR bit 16 set = performance core, low byte 1; SCTLR bit 0 clear | |
| A10 | First run: restore x0 and restart (w64 `H1` = `0x40000000`); the core goes back to its loop. Later runs: set the resume address (12, Stage B) before the restart | | `ED1+0x314` bit 4 clear, bit 11 set | still halted: w64 `H1` = 0 |

The lock registers themselves are never read or written. Recovery after a
first run: cpu1 stays in the loop forever (the value was loaded once);
reboot the phone.

### 15.6 Kernel access on 14.1

From public documentation read today; no exploit or loader code here.

| Jailbreak | Supports iPhone 7 on 14.1? | Interface for a third-party tool | Verified / not |
|---|---|---|---|
| unc0ver | Site: "works on all devices on iOS versions between 11.0 and 14.3" | not stated on the site. Historically the kernel task port (host special port 4) | support statement verified (<https://unc0ver.dev/>); iPhone 7 on 14.x is not in its "tested" list (iPhone 7 Plus 14.2 is); the interface on 14.x **not verified** |
| Taurine | README: "All A8-A14 devices on iOS 14.0-14.3" | `libkernrw` (Procursus): `requestKernRw`, `kernRW_read32/64`, `write32/64`, `readbuf/writebuf`, `getKernelBase`, `getKernelProc`, `getAllProc`; header says it falls back to the kernel task port. **Read/write only: no kernel-call function in the header** | README and header verified (<https://github.com/Odyssey-Team/Taurine>, <https://github.com/ProcursusTeam/libkernrw>) |
| checkra1n | Release notes: "Official support for iOS 14.1 and 14.2", "Official support for A10/A10X devices on iOS 14.x"; known issue for A10 only on 14.3 and above | restores the kernel task port (libkrw README: "we of course patched this back into place") | verified (<https://checkra.in/releases/>, <https://github.com/Siguza/libkrw>) |
| libkrw (API, not a jailbreak) | | `kbase`, `kread`, `kwrite`, `kmalloc`, `kdealloc`, `kcall(func, argc, argv, ret)`, `physread`, `physwrite`; default backend is the kernel task port, jailbreaks may install plugins in `/usr/lib/libkrw/` | header verified. Which calls each backend actually implements (especially `kcall` and the physical ones) **not verified**: the tool must test each at start |

Consequences for the booter:

- A kernel-call primitive is required (`ml_io_map`, the accessor gadgets,
  `processor_exit`, `PE_cpu_start`, the halt routine). None of the documents
  read guarantees one on 14.1. If the jailbreak gives read/write only, the
  tool has to build the call itself from read/write, which is tool code for
  the orchestrator, not covered here.
- **checkra1n changes what is measured.** It enters through the boot chain
  and its loader removes the reset-address lock and edits the sleep sequence
  (section 8.1). On such a boot R9 will read "unlocked", which says nothing
  about a phone jailbroken from inside iOS. KTRR itself: whether a
  checkra1n-booted kernel still applies both locks was not checked; read R1
  to R3 before relying on it. For a representative test use an in-iOS
  jailbreak (unc0ver or Taurine).
- The exact model (9,1 or 9,3) does not change any address here.

### 15.7 Live results (2026-11-27) and reaching the debug registers with read/write only

**Measured on the phone [M]** (iPhone9,3, D101AP, 14.1 18A8395, Taurine with
`libkernrw`: kernel read and write, no kernel call; slide `0x144b0000` on
that boot):

- CPU data table at `0xfffffff0077d0e18` is {physical, virtual} per core.
  `lockdown_done` reads 1.
- Per core: + 0x40 driver object present; + 0xc0 = `0x8035ec000` on both
  cores (the idle-resume handler `0xfffffff00713c000` as a physical address);
  + 0x1a8 = 0 and + 0x1c0 = 0 (debug and halt blocks not mapped, as
  predicted); + 0x1b8 = a mapping; + 0x1c8 = `0x202010000` (cpu0),
  `0x202110000` (cpu1). **The block bases are the device-tree ones.**
  (+ 0xb8 holds a kernel virtual address, unslid `0xfffffff0070d8000`; that
  is the page of the reset-handler data the vector uses, not a field we
  need.)

All addresses below are unslid, **[B14]** unless marked.

#### A. Mapping the blocks into our own process

**Walk.**

| Step | Offset | How found |
|---|---|---|
| kernel proc pointer | global `kernproc` `0xfffffff007108240` | symbol |
| pid hash (alternative to the list) | table pointer `0xfffffff0077ea270`, mask `0xfffffff0077ea268`, chain link at proc + 0xa8 | `proc_find` `0xfffffff00755f6a8`..`d4` |
| proc list link | proc + 0 (next), + 8 (previous) | standard list head at the start of the struct **[S]**, not separately checked; the pid field below lets each step be verified |
| proc -> pid | + 0x68 (u32) | `proc_pid` `0xfffffff00755f780` |
| proc -> parent pid | + 0x20 | `proc_ppid` |
| proc -> task | + 0x10 | `proc_task` `0xfffffff007560634` |
| task -> proc (check) | + 0x390 | `get_bsdtask_info` `0xfffffff0071c84cc` |
| task -> vm_map | + 0x28 | `get_task_map` `0xfffffff0071c88f0` |
| vm_map -> pmap | + 0x48 | `get_task_pmap` `0xfffffff0071c8b1c` |
| pmap -> root table, virtual / physical | + 0 / + 8 | **[S]** (xnu-7195 `struct pmap`); check on the phone with the kernel pmap: `[[0xfffffff0070e39a8]]` and `+ 8` must be the kernel root as virtual and physical, consistent under the conversion below |

**Geometry.** `TCR_EL1` = `0x226519a519` (built at `0xfffffff00713040c`):
T0SZ = 25 (39-bit user space), 16 KiB granule. Three levels:

| Level | Index bits | Entries | Covers per entry |
|---|---|---|---|
| L1 (root) | 38:36 | 8 | 64 GiB |
| L2 | 35:25 | 2048 | 32 MiB |
| L3 (leaf) | 24:14 | 2048 | 16 KiB |

Table address in an entry: bits 47:14. Valid table entry: low two bits = 3.

**Physical to kernel virtual** (`phystokv` `0xfffffff007275890`): a table
of up to four 24-byte entries {physical base, virtual base, length} at
`0xfffffff007104120`; if the address falls in an entry, virtual = address
- physical base + virtual base. Otherwise virtual = address
- `[0xfffffff0070e3e98]` + `[0xfffffff0070e3ea0]` (physical and virtual
base of the kernel's linear map).

**Leaf entry for a device mapping in a user process.** Memory attributes:
`MAIR_EL1` = `0x0c08044f00bb44ff` (`0xfffffff00713c2fc`..`340`), so
attribute index 3 is `0x00`, device memory, the index XNU uses for I/O
mappings **[S]**. The entry XNU's `pmap_enter` builds for such a page **[S]**,
bit by bit:

| Bits | Field | Value |
|---|---|---|
| 1:0 | valid page | 3 |
| 4:2 | attribute index | 3 |
| 7:6 | access permission | 1 (read/write at EL1 and EL0); 3 for read-only |
| 9:8 | shareability | 0 |
| 10 | access flag | 1 |
| 11 | not global | 1 |
| 47:14 | physical page | block address |
| 53 | privileged no-execute | 1 |
| 54 | no-execute | 1 |
| software bits | wired etc. | 0 |

Read/write: `physical | 0x0060000000000c4f`. Read-only:
`physical | 0x0060000000000ccf`. Before writing one, read the kernel's own
leaf for the + 0x20000 block (the + 0x1b8 mapping, through the kernel root)
and confirm it has attribute index 3 and bits 53/54; ours differs only in
the access permission and bit 11.

**Where to put it.** In a leaf table that already exists: allocate a region,
touch one page so the L3 table is created, and use the empty slot of an
untouched page of the same region. Writing a valid entry into an empty slot
needs no TLB flush.

**Exit and unmap.** `pmap_enter` counts every mapping it adds in the leaf
table's reference count; `pmap_remove` subtracts what it finds. An entry we
wrote by hand is not counted, so if it is still there when the range is
unmapped or the process exits, the count goes wrong and the kernel panics
("over-release of ptdp" `0xfffffff007044ed3`, or "non-zero pagetable
refcount" `0xfffffff007044df6` when the table is freed). **[S] + strings
[B14].** The page being unmanaged is itself not the problem (I/O mappings are
normal). So: **write 0 back to the slot before `munmap` or exit.** That is
sufficient as far as the page tables go; a stale TLB entry for that address
may survive until the next context switch, so do not reuse the address. If
the process dies with the entry in place, expect a panic.

**Why it could fail.**

- Nothing in the kernel forbids device memory at EL0 (I/O mappings to user
  space are ordinary) and A10 has no page-table protection layer, so I see
  no software obstacle.
- Hardware: an unimplemented offset or a wrong access width panics the
  whole phone even when the access comes from user space (the bus error is
  taken by the kernel). Same rules as on the iPad: only the offsets of
  11.6, 32-bit for the debug block, **64-bit for the halt register**. Force
  the width in the tool (a compiler may split or widen an access).
- The process may run on either core. Reads are harmless. A halt of cpu1
  must not be issued while the process can be on cpu1; take cpu1 offline
  first (below).

#### B. Kernel call from read/write (description and offsets)

The usual path on devices without pointer authentication is the user-client
trap: user space calls the IOKit "connect trap" on a user client it has
opened, and the kernel calls a function chosen through that object's
vtable.

- Dispatcher in 14.1: the function around `0xfffffff00770f940`..`0xfffffff00770fa7c`.
  It calls the object's virtual method at vtable **+ 0x5c8** with
  (object, &target, index) (`fa00`..`fa10`), takes the returned record as
  {+ 8 function, + 0x10 adjustment} (`fa24`), requires the returned record
  and the target to be non-zero (`fa18`..`fa20`), loads six arguments from
  the trap's argument block (+ 0x10 .. + 0x38, `fa44`..`fa4c`) and calls
  function(target, a1..a6) (`fa50`).
- The base-class method behind + 0x5c8 obtains the record from the virtual
  method one slot earlier, + 0x5c0 **[S]**. The well-known technique gives
  the object a copied vtable in which that slot points at a tiny existing
  function returning "argument + constant"; in 14.1
  `csblob_get_cdhash` `0xfffffff007532200` is `add x0, x0, #0x48; ret`. The
  record is then read from the object itself at + 0x48: target at + 0x48,
  function at + 0x50, adjustment (0) at + 0x58.
- Finding the object from a port name needs task -> port space -> entry ->
  port -> kernel object. Those four offsets were **not** read from this
  kernelcache; take them from a public iOS 14.0 to 14.3 offset set and check
  each step on the phone (the object's first word must be a vtable inside
  `__PLK_DATA_CONST` or `__DATA_CONST`).
- The copied vtable needs kernel-readable memory at a known address. With no
  allocator call, a page of the tool's own process seen through the linear
  map (A: physical to virtual) serves.
- Limits: 7 arguments (target + 6); **the first argument cannot be 0**; the
  return value reaches user space as 32 bits **[D]** (the dispatcher keeps
  64 internally, `fa54`); one call at a time per object; the calling thread
  is an ordinary thread and may block.
- Not analysed: before the dispatch the function consults a per-object list
  at + 0x88 against the current task (`f9d4`..`f9f0`) and a lock at + 0xb8.
  If a call is refused on the phone, look there first.
- Consequences for our four calls: the halt routine for cpu1 is (1, timeout):
  fine; for cpu0 the first argument would be 0: not callable this way.
  `PE_cpu_start`(object, 0, 0) and `processor_exit`(processor) are fine.
  `ml_io_map` returns a 64-bit address: only the low half comes back; with
  route A it is not needed at all.

#### Taking cpu1 offline and back with no kernel call

**Yes, by ordinary Mach calls plus one data write.** The Mach processor
interface is served in this kernel: the server routines convert the
processor port (`0xfffffff0071741ac`) and call `processor_shutdown`
(`0xfffffff0071db9c4`) and `processor_start` (`0xfffffff0071db8e8`).
**[B14]** From a root process: get the host privileged port, list the
processor ports (`host_processors`), then `processor_exit` on cpu1's port
and later `processor_start`.

1. Write 1 to the exit-permission flag `0xfffffff007814ae8` (otherwise
   `processor_shutdown` returns failure, `0xfffffff0071840d0`..`f8`).
2. Mach `processor_exit`(cpu1). Write the flag back to 0.
3. Keep cpu0 busy; write `lockdown_done` = 0.
4. Mach `processor_start`(cpu1). It calls `cpu_start`
   (`0xfffffff007188534` -> `0xfffffff007272b60`) and returns without
   waiting for the core **[B14]**.
5. cpu1 parks at `0xfffffff007138438`. Write `lockdown_done` = 1.

Differences from the driver-method call used on the iPad: the scheduler
knows a start was requested and will consider cpu1 "starting" forever. I
found no wait or timeout in `processor_start`; whether something later
notices is **[A]**. Not verified: that a jailbroken root process on 14.1 is
allowed to obtain the host privileged port and use these two calls.

With this and route A, the whole Stage A of 15.5 (offline, park, halt,
read state, redirect, restart) needs no kernel call: the halt is a 64-bit
write of `0x80000000` to `0x202140000` through our own mapping instead of
the kernel routine.

### 15.8 The two physical cores behind each CPU (2026-11-27)

**Corrected by 15.9:** the reading below that `0x2023` is cpu1's performance core is wrong (measured: `0x2023` mirrors `0x2022`, both are cpu0), and the device-tree block of cpu1 is a hole even with the core busy. The p-state register, the MPIDR bit and the Mach sequence stand.

**Measured on the phone [M]** (route A; walk and leaf format as written in
15.7; the kernel's own leaf for the + 0x20000 block is `0x60000202030c0f`):

| Read | Result |
|---|---|
| r32 `0x202110314` (cpu1, device-tree block) | **panic**: "L2C PIO error (addr map hole/size mis-match) ... addr=0x202110314" |
| after a 400 ms busy loop: `0x202210000` + 0x314 / + 0xfb4 / + 0xfb8 / + 0x088 | `0x20b` / `0x3` / `0xf` / `0x2013c02` |
| `0x202310000` + 0x314 / + 0x088 | `0x20b` / `0x2013c02` |
| r64 `0x202240000` | 0 |

So on a retail T8010 the debug blocks answer at `0x2022x0000` /
`0x2023x0000` (Azad's address), with invasive debug enabled for all states
(`0xf`, as he measured on A11; the A9 has `0xaf` because of its monitor), and
the lock-access register locked (`0x3`) as on the A9.

#### 1. Is it "one block per physical core, the idle one is the hole"?

**Supported, not proven.** Evidence:

| Fact | Source |
|---|---|
| Each CPU node is `apple,hurricane-zephyr`: two physical cores per logical CPU | [DT] |
| The SoC-level halt value is `0xf`: four cores | [DT] |
| The power manager has two separate operating-point tables: `ecore-static-vvfc` (3 points: 396, 732, 1092 MHz) and `pcore-static-vvfc` (7 points: 756 to 2340 MHz) | [DT] |
| The kernel distinguishes the running core by **bit 16 of `MPIDR_EL1`** and reads a migration-status register (`s3_4_c15_c0_4`): the code before the "Unhandled Hurricane implementation specific error ... p-core?%d migsts=%p" message, `0xfffffff00727c418`..`38` | [B14] |
| Our m1n1's note for this SoC: "fused cluster, kernel expects E-core entry"; boot p-state 4 | [m] |
| The blocks that answered did so after a busy loop, i.e. in a performance state | [M] |
| On the A10X the third logical CPU's blocks start at `0x202200000` (pongoOS table), so `0x2022` / `0x2023` are real per-core slots in this family | [D] |

Reading: `0x2020` / `0x2021` = efficiency cores (the device tree and the
kernel's CPU data name these; "E-core entry"), `0x2022` / `0x2023` =
performance cores. cpu0 = cores at `0x2020` + `0x2022`, cpu1 = `0x2021` +
`0x2023`. The hole is the block of whichever physical core is powered off.
**What is not proven:** the alternative that `0x2020` / `0x2021` never
answer on this SoC and `0x2022` / `0x2023` serve whichever core is active.
The two differ only in what happens in an efficiency state, which we do not
need to enter. A9 confirms it (step A9 of 15.5): the halted core's MPIDR
bit 16 says which type owns the block.

**Who switches, and how to know the state.**

- The p-state is one value for the whole cluster (both CPUs switch type
  together): register at cluster base `0x202f00000` + `0x20020`, current
  state in bits 4:0, 64-bit **[m]**; the page `0x202f20000` is in the power
  manager's `reg` list **[DT]**. States 1 to 3 are the efficiency points,
  4 to 10 the performance points **[I]** from the two device-tree tables and
  m1n1's boot state 4.
- The state is chosen by the kernel's performance controller through the
  power-manager driver; the move between the two cores of a pair is done
  below the kernel (it only reads a migration status) **[I]**. I did not
  locate the driver code.
- Safe rule: read the p-state register first; touch `0x2022` / `0x2023`
  only when it is >= 4, and keep it there with busy threads. Do not touch
  `0x2020` / `0x2021` at all until an efficiency state is deliberately
  tested (cost of a wrong guess: one panic).
- Not available from user space: `MPIDR_EL1` (EL1 register). In Debug state
  it is one instruction (`0xD53800A0`).

**Which physical core runs the reset vector after a restart:** not visible
in the binaries. Expected: the type that matches the cluster's p-state at
that moment **[A]**; with cpu0 kept busy that is the performance core, so
the block to watch is `0x202310000`. Step A4 polls only that block; if it
never shows "powered" the assumption is wrong and the answer would be at
`0x202110000`, which must not be read blind. Decide that case with the
p-state register, not by trying.

#### 2. Consequences

- **Stage A:** use `0x202310000` (debug) and `0x202340000` (halt, 64-bit)
  for cpu1, `0x202210000` / `0x202240000` for cpu0, in a performance state.
- **The kernel's halt routine would use the wrong block.** It takes the
  halt mapping from CPU data + 0x1c0, which the kernel builds from the
  device-tree base (+ 0x30000 = `0x202140000`). In a performance state that
  is the powered-off core's block: a hole. On a retail phone the field is 0
  and the routine returns -5, so nothing calls it; we must not point it at
  a mapping either. Route A with our own writes replaces it. (Apple's own
  panic-time halt therefore cannot work on a retail A10 in a performance
  state; consistent with it being disabled on production devices.)
- **Reset address and its lock.** iBoot writes and locks exactly two
  registers, `0x202050000` and `0x202150000` (section 8.1 [iB]), and the
  power manager maps exactly those two pages [DT]. A performance core with
  no reset address could not start, so the register is shared by the pair
  **[I]**: one per logical CPU. The lock analysis of sections 5 to 8 stands.
  The untested possibility of separate, unprogrammed registers at
  `0x202250000` / `0x202350000` is a hole-or-treasure read; do not probe it
  casually.
- **The parked core and p-state changes.** While cpu1 sits in the loop or
  is halted, the cluster must not drop to an efficiency state: what a type
  switch does to a core in Debug state is unknown. cpu0's busy thread
  covers this.
- **Earlier text corrected:** the MIDR does not tell the two core types
  apart (m1n1 has one part number for the pair); MPIDR bit 16 does.

#### 3. cpu1 offline and back from user space

Sequence for a root process (standard Mach interfaces; routine numbers of
the `processor` subsystem are 3000 start, 3001 exit):

1. `mach_host_self()`. For a uid-0 task the kernel installs the privileged
   host port as the task's host port **[S]**, so this is already the
   privileged port; `host_get_host_priv_port` is the explicit form.
2. `host_processors(host_priv, &list, &count)`: one send right per
   processor. Identify cpu1 with `processor_info(port,
   PROCESSOR_BASIC_INFO)`: `slot_num` = 1, `running` = true.
3. Kernel write: exit-permission flag `0xfffffff007814ae8+S` = 1.
4. `processor_exit(port1)`. Kernel side: server stub `0xfffffff0071db9a0`
   converts the port and calls `0xfffffff00718405c` **[B14]**. Flag back to 0.
5. Later `processor_start(port1)`: stub `0xfffffff0071db8c4` ->
   `0xfffffff00718844c` **[B14]**.

Checks that apply: the privileged host port (uid 0); the exit-permission
flag; the target must not be the boot processor and must be running. I found
no entitlement check in the two stubs. Whether Taurine's environment
(sandbox profile of the tool's process) lets these messages through is
**not verified**; an unsandboxed root tool should be fine.

**What "start" does here compared with `PE_cpu_start`:** `processor_start`
does the scheduler bookkeeping (marks the processor as starting, prepares
its first thread) and then calls `cpu_start` (`0xfffffff007188534` ->
`0xfffffff007272b60`), which sets the core's reset handler to the cold-start
entry and calls the same driver method (`0xfffffff007272c20`..`38`) that
`PE_cpu_start` calls. The core then powers up through the hardware reset
address into the same reset vector, so it takes the same `lockdown_done`
check and parks in the same loop. The difference is only on XNU's side: it
believes a start is in progress. It returns without waiting **[B14]**.

### 15.9 Where is cpu1's debug block? (2026-11-27, second set of results)

**Measured [M]:**

- Mach path works as root under Taurine: `processor_exit(cpu1)` (flag set)
  and `processor_start(cpu1)` return 0. A second `processor_exit` in the
  same boot returns 5.
- Cluster p-state register `0x202f20020` reads `0x610f9c09` with busy
  threads (state 9): readable, and in the performance range.
- `0x2023x0000` mirrors `0x2022x0000`: transfer register content identical,
  sticky bits cleared by a read of the other, marker written on cpu1 never
  visible in either. Both are cpu0.
- w64 `0x80000000` to `0x202340000` after the Stage A sequence hangs the
  phone (watchdog reset): it halted cpu0. With cpu1 offline, halt and
  restart written back to back survive and leave `0xa01` / `0x3053c02`: the
  halt and restart bits work on T8010 as 64-bit writes.
- `0x202110000` + 0x08c with both cores busy: reset. cpu1's device-tree
  debug block is a hole even when cpu1 is certainly running.

#### Answer first

- I cannot name cpu1's block from the binaries. Three ranked candidates
  below, one read each.
- **Before spending reboots on candidates, check whether cpu1 really comes
  back after `processor_start`.** In this kernel `processor_info`'s
  "running" is only "state is not 0" (`0xfffffff007188324`..`2c`), and the
  only ways `processor_shutdown` returns 5 are "flag is 0" and "state is 2
  = starting" (`0xfffffff0071840d0`..`f8`) **[B14]**. With the flag set, a
  5 means the processor was still in the starting state: it had not
  finished coming up. If that also holds with `lockdown_done` = 1, cpu1 is
  not returning to XNU after a restart on this phone, and that changes what
  to look for.

#### Per-core register clues

| Source | cpu0 | cpu1 | Used on a retail phone? |
|---|---|---|---|
| [DT] `reg-private`, `coresight-reg` (0x40000) | `0x202010000` | `0x202110000` | kernel maps only + 0x20000 |
| [DT] `cpu-impl-reg` (0x1000); power-manager `reg` (0xa000) | `0x202050000` | `0x202150000` | iBoot writes the reset address there [iB]; power manager maps it |
| [iB] iBoot tunables for base `0x202000000` (table at image offset `0x77040`, 51 entries) | offsets `0x050030`, `0x050038`, `0x052030` | `0x150030`, `0x150038`, `0x152030` | written at every boot. **No entry at `0x25xxxx` / `0x35xxxx`, none in the debug blocks.** All other entries are cluster blocks at `0xf2xxxx` / `0xf3xxxx` |
| [DT] `acc-impl-reg` | `0x202f40000` (shared) | same | |
| [DT] power-manager `reg`, cluster part | `0x202f20000` (0x11000), `0x202f40000`, `0x202f50000`, `0x202f80000` | | p-state register lives in the first |
| [DT] `cpu-debug-interface` | halt `0x202040000`, trace `0x202040008` | `0x202140000`, `0x202140008` | only with the `light-em-up` boot-arg |
| [B14] kernel, at every CPU start | writes `0xc5acce55` to `0x202030fb0` | to **`0x202130fb0`** | **yes**: `cpu_start` calls the mapping routine for the target core (`0xfffffff007272c14` -> `0xfffffff007272694`, store at `0xfffffff007272758`), from the calling core |
| [M] | `0x202210000` debug, `0x202240000` halt (aliases at `0x2023`) | unknown | |

Two things follow:

1. **`0x202130000` + 0xfb0 exists for cpu1 and is alive in a performance
   state**: the kernel wrote it during your `processor_start` at p-state 9
   without a fault. So the `0x2021` megabyte is not a hole as a whole; only
   its + 0x10000 block is. The same should hold for `0x202030000` (your
   kernel leaf `0x60000202030c0f`).
2. Everything per-CPU that Apple's own code uses is at `0x2020` / `0x2021`,
   one megabyte per logical CPU. The only blocks seen at `0x2022` are the
   debug and halt blocks of cpu0. So the debug/halt blocks were moved out of
   the per-CPU megabyte into a separate window in which bit 20 is not
   decoded. cpu1's pair must be in that window at another offset, or
   outside it.

Azad's "partially functional" on A10 now reads as "only one core
reachable", which is what you see.

#### Candidates for cpu1

cpu0 in the window: debug at + 0x10000, halt at + 0x40000 (so one core
occupies + 0x10000 .. + 0x4ffff, the same relative layout as the device
tree).

| Rank | Debug block | Halt register | Reasoning | Confirming read |
|---|---|---|---|---|
| 1 | `0x202290000` | `0x2022c0000` | bit 20 is ignored, so the window is 1 MiB; the natural second-core select inside it is bit 19, keeping the same low offsets | r32 `0x202290314`; if it answers, repeat the marker test on + 0x08c |
| 2 | `0x202250000` | `0x202280000` | cores packed back to back (0x40000 each) | r32 `0x202250314` |
| 3 | `0x202410000` | `0x202440000` | 2 MiB per core (`0x2022`+`0x2023` = core 0, `0x2024`+`0x2025` = core 1) | r32 `0x202410314` |
| 4 | `0x202010000` | `0x202040000` | untested device-tree block of cpu0. Low odds for cpu1, but one read tells whether the + 0x10000 block is a hole in both per-CPU megabytes (then the device-tree debug bases are simply dead on retail T8010) | r32 `0x202010314` |

For each: map the page, keep both cores busy, read + 0x314 first (the one
offset that answered everywhere so far), then + 0x08c for the marker test.
Do not write a halt anywhere until the marker test has shown the block is
cpu1's.

A read that costs nothing and tests clue 1: r32 `0x202130fb4` and
`0x202030fb4` (expect `0x1`, as the iPad's kernel-unlocked block read).
If `0x202130fb4` faults in a performance state, clue 1 is wrong and the
kernel's write went somewhere I misread.

If none of 1 to 3 answers, cpu1's debug block is probably not reachable on
this SoC. Then the route has to capture cpu0 instead (its block is known):
the tool, running on cpu1, halts cpu0, redirects it into the kernel's own
power-down routine with `lockdown_done` = 0, and restarts it with the
power-manager start write. That kills iOS at the halt and needs the tool to
keep running on cpu1 for the few steps after; not designed further here.

#### Does `processor_start` take cpu1 through the reset vector?

By the code, yes **[B14]**: `processor_start` -> `cpu_start`
(`0xfffffff007272b60`), which for another core sets up the core's CPU data,
unlocks the + 0x20000 block, and calls the CPU driver's start method
(`0xfffffff007272c20`..`38`); there is no warm path. But nothing in the
reset vector before the handler call writes memory, so "reached the reset
vector" cannot be seen in kernel data. What can be seen:

| Read | Offline (after exit) | Start requested | Fully back in XNU |
|---|---|---|---|
| processor state: u32 at `[0xfffffff0077b4c80+S + 8]` + 0 | 0 | 2 | another value (idle or running) |
| cpu1 data + 0xc0 (reset handler) | physical of `0xfffffff00713c00c` (cold start) | same | physical of `0xfffffff00713c000` (idle resume), as you read on a normal boot |

Do this once with `lockdown_done` left at 1: exit, read, start, read after
1 s. State 2 and the cold-start handler still there = the core did not
complete its start (it is powered and stuck somewhere, or never powered).
State other than 2 and the idle handler = it came back, and the second
`processor_exit` failure has another cause that I did not find.

#### Second `processor_exit` returns 5

`processor_shutdown` (`0xfffffff00718405c`) **[B14]**:

| Processor state | Result |
|---|---|
| 0 (offline) | success, nothing to do (`40c8` -> `4190`) |
| flag `0xfffffff007814ae8` = 0 | 5 (`40d8` -> `40e8`) |
| 2 (starting) | 5 (`40e0`) |
| 5 (dispatching) | waits and retries (`4104`..`4184`) |
| 1 (shutting down) | success (`4188`) |
| otherwise | does the shutdown |

So with the flag set, 5 means state 2. What to write: nothing safe makes a
"starting" processor exit. To be able to call `processor_start` again
without a reboot, the state word can be set back to 0 (the start routine
proceeds only from 0, `0xfffffff0071884ec`..`f0`); the physical core is
then started a second time while possibly still powered, which is untested
**[A]**. For the parking experiment this is the expected situation: the
parked core stays "starting" forever.

**Results for 15.9 [M]:** r32 `0x202130fb4` = `0x1`, no fault (the kernel's
unlock write was read correctly; the `0x2021` megabyte is alive at
+ 0x20000). `0x202290000` + 0x08c: hole. `0x202250000` + 0x08c: hole.
`0x202410000`: answers, but is cpu0 again (400 rounds: marker in
`0x202210000` 192 times and in `0x202410000` the same 192 times, in neither
208). So `0x2022`, `0x2023` and `0x2024` all show cpu0. Scan of
`0x2025`..`0x202e` and `0x202010000` running.

### 15.10 Fallback: capture cpu0, with our code on cpu1

Static check of the idea against the 14.1 kernel. All addresses unslid,
**[B14]** unless marked. No tool code.

#### Answer first

- **The idea holds in the kernel code.** Every reset of any core, idle wake
  included, runs the one vector; the `lockdown_done` test and the lock
  writes come before the per-CPU handler is even looked up.
- **The loop does not reread the variable**, so writing 1 does not release
  the core. But a core halted there can be put back cleanly: set its resume
  address to the instruction that loads the variable. That makes a
  capture-inspect-release cycle that leaves iOS running.
- **The dangerous part is not cpu0, it is cpu1.** While `lockdown_done` is
  0, a cpu1 that goes idle and power-gates parks too, and we have no block
  for it. One busy thread must sit on cpu1 for the whole window, and it must
  be ours.
- **One unknown must be measured before the first real run:** whether
  cpu0's block can be read from cpu1 while cpu0 is power-gated (15.10.3,
  test T0). Everything else uses accesses already seen to work.
- The + 0x20000 block is the performance-monitor view. It cannot halt or
  redirect a core.

#### 15.10.1 Does an idle wake take the same path?

- One reset vector: table `0xfffffff007138000`, entry `0xfffffff007138400`.
  There is no second entry for idle; the difference between "cold start"
  and "idle resume" is only the handler address stored in CPU data + 0xc0,
  read at `0xfffffff0071384b0`, **after** the lock writes at `713845c`..`68`.
- The gate, exactly:

```
7138430  adrp x17, 0x77d0000
7138434  ldr  w17, [x17, #0xe98]     ; lockdown_done, loaded once
7138438  cbz  w17, 0x7138438         ; branches to itself, no reload
713843c  adrp x17, 0x70e3000 ...     ; range bounds, then the three lock writes
```

- Two kinds of idle exist. The kernel's idle is a plain `wfi`
  (`0xfffffff0072725d4`) and continues after it if the core kept its state;
  if the hardware power-gated the core, it comes back through the vector
  with the idle-resume handler. Which one happens is decided below the
  kernel. Your sticky power-down/reset bits on cpu0's block say the gated
  kind does occur **[M]**. A retention idle never reaches the vector, so
  the capture can take several idle periods to happen.

#### 15.10.2 Sequence

1. Preparation with `lockdown_done` = 1: map (route A) cpu0's debug block
   `0x202210000`, halt block `0x202240000`, and the kernel data page that
   holds `lockdown_done` (physical page of `0xfffffff0077d0e98+S`; an
   ordinary-memory leaf: attribute index 0, inner-shareable, read/write,
   no-execute; clear it before exit like the others). With that page mapped
   the tool can flip the variable with a plain store, without a kernel-write
   call that might block.
2. Make the tool the only busy thread, lock its memory, raise its priority,
   and confirm with the marker test that it is on cpu1.
3. Store 0 to `lockdown_done`.
4. Loop, never blocking: marker test (still on cpu1?); read `ED0+0x314`;
   when it shows "powered" and the sticky reset bit, halt (w64 `H0` =
   `0x80000000`, wait bit 28), unlock `ED0+0xfb0`, read `dlr_el0`.
   - `dlr` = physical address of `0xfffffff007138438+S`: caught. Go to 5.
   - anything else: cpu0 was merely running. Restore x0, restart (w64 `H0`
     = `0x40000000`), continue the loop. (This is the iPad's D2 cycle.)
5. Caught. Read what is wanted (`mpidr_el1` `0xD53800A0`, `sctlr_el1`).
6. Release (test runs): store 1 to `lockdown_done`; set the resume address
   to the physical address of `0xfffffff007138430+S` (the `adrp` before the
   load; x17 is scratch there); restart. cpu0 reloads the variable, writes
   its lock, and resumes idle as if nothing had happened.
7. Leave the loop, clear the three leaf entries.

For a real takeover step 6 is replaced by the redirect of section 12
Stage B. Then cpu0 is ours and unlocked, and cpu1 is still XNU's and locked
(see 15.10.5).

#### 15.10.3 How long can cpu0 be away, and how to see that it is caught

- **Tolerance.** Nothing in XNU times out in the sub-millisecond range.
  What stops while cpu0 is held: its timers, interrupts routed to it, and
  any thread the scheduler hands to it (cpu0 looks idle, so it is the
  preferred target; the thread just waits). The iPad ran 100 halt/restart
  cycles of cpu0 from cpu1 with iOS alive **[M]**. The limit is the
  watchdog (your hang at the mis-addressed halt ended in a watchdog reset,
  not a panic), i.e. seconds, not milliseconds. A capture that takes a few
  milliseconds from wake to release is inside the margin.
- **What must be true to survive:**
  - the tool's thread is never descheduled inside the window. If it is put
    on cpu0's queue it never runs again and nothing releases cpu0. No
    blocking call, no page fault, no logging to a file between steps 3
    and 6; keep results in memory and write them afterwards;
  - cpu1 never idles in the window (the tool's spin covers that);
  - the tool is on cpu1 when step 3 executes. If it is on cpu0, cpu0 never
    idles and cpu1 is the one that parks: unrecoverable without cpu1's
    block. The marker test immediately before step 3 and in every loop
    iteration is the guard; if it ever shows cpu0, store 1 at once.
  - a scheduler-level guard (telling XNU not to use cpu0 through its
    "recommended cores" data) would be better than hoping the thread stays
    put. I did not locate those variables in this kernel.
- **Detection without reading a powered-off block.** There is no kernel
  data to watch: the vector writes no memory before the loop. The only
  observable is cpu0's own block. Whether that block can be read while cpu0
  is power-gated is **not known for T8010**: on the A9 an offline core's
  block read fine (`0x2ae`), but T8010 has already shown holes where the A9
  had none.
- **T0, before anything else, with `lockdown_done` left at 1:** tool
  spinning on cpu1, system otherwise idle, read `ED0+0x314` continuously
  for some seconds and record every distinct value.
  - values with bit 0 clear appear and nothing faults: the block is
    readable while cpu0 is gated; step 4 is safe as written, and bit 0
    tells when cpu0 is up.
  - a reset: the block is a hole while cpu0 is gated. Then step 4 may only
    read the block when cpu0 is known to be up. I see no data-only way to
    know that, so the fallback would need a different trigger (halt first,
    ask later: write the halt request and poll only the halt register,
    which is a different block and equally untested when gated). Report
    back in that case before going further.

#### 15.10.4 The + 0x20000 block

- By XNU's own numbering the four blocks at 0x10000 steps are: external
  debug, cross-trigger, performance monitor, and the Apple block with the
  halt register **[S]**. On a production device the kernel skips the first
  and the last and never maps the cross-trigger block, which leaves
  + 0x20000 = the performance monitor's external view.
- The only access the kernel makes is the lock-access write at + 0xfb0, at
  every start of that CPU (`0xfffffff007272758`). The device tree names
  nothing inside it. Measured: + 0xfb4 = `0x1` (lock present, open).
- The architecture's layout for that view is counters, event selectors and
  control **[ARM, from memory]**; it has no halt, no instruction register
  and no resume address. It cannot stop or redirect cpu1. I would not read
  other offsets in it: nothing here needs them and each unimplemented one
  is a reset.
- Side note for the scan: three megabytes in a row showing the same core
  fits "the debug window is not selected by address at all" better than
  "per-core blocks at a larger stride". If the scan finds only cpu0
  everywhere, either a select register exists somewhere (the cluster debug
  block `0x202f50000` is the place the device tree associates with
  all-core halt and trace; only its + 0x50 and + 0xb0 are named, both
  write-type, neither tested) or cpu1 is simply not exposed. I have no
  evidence for a selector and would not probe for one blind.

#### 15.10.5 Where it breaks

| Point | Problem |
|---|---|
| T0 | cpu0's block may be a hole while cpu0 is gated; decides whether polling is possible |
| Step 3 | if the tool is on cpu0, or migrates there, cpu1 parks instead: unrecoverable |
| Step 4 | retention idles never reach the vector: the window can be long, and the longer it is, the more likely the tool is preempted |
| Any time in the window | a third party that makes cpu1 idle for one power-gated period parks cpu1 |
| After a real takeover | cpu1 still runs XNU, locked, and we cannot halt it. It only stops being XNU's when it idles into the same loop (the variable is still 0), and from there we cannot move it either: the result is Linux on cpu0 alone, with cpu1 parked for good, unless its block is found. XNU also keeps running on cpu1 until that idle happens, next to our code on cpu0, with no way for us to stop it at a chosen moment |

The last row is the real limit of the fallback: it proves the capture on
this SoC and gives one core, but the handoff (stopping XNU on cpu1 at a
defined point) has no mechanism yet.

### 15.11 Results on the iPhone 7 after 15.10 (2026-11-27) [M]

- cpu0's block (`0x202210000`) stays readable while cpu0 is power-gated: 37
  million reads of + 0x314 from cpu1 in 30 s, no fault. Values: `0x201`
  (running), `0x2ae` / `0x286` (down, about a third of the time), `0x2af`
  and `0x2ab` on the way up, `0x20b` after a power-up (about 300 per second
  on a quiet system; none under high load right after boot).
- A user mapping of the kernel data page of `lockdown_done` works (plain
  load/store, no system call).
- `lockdown_done` = 0 with the single busy thread on cpu1: **cpu0 parks.**
  Proof: panic "WDT timeout: CPU 0 failed to respond" on cpu1, preceded by
  "Attempting to forcibly halt cpu 0 / cpu 0 failed to halt with error -5:
  halt not supported for this configuration".
- w64 `0x80000000` to `0x202240000` from cpu1 halts the parked cpu0: halt
  register `0x10000000`, debug status `0x3053d13` (as on the iPad). Halting
  too early (power status `0x2af`) gives `0x1053d13`.
- **Instruction execution on the halted cpu0 fails in every state tried.**
  - (a) halted in the loop, unlocked (`+0xfb4` = `0x1`): the write to
    + 0x084 is accepted, then + 0x088 shows the error bit (`0x3053d53`) for
    every instruction (`nop`, `movz x0`, `msr dbgdtrtx_el0`,
    `msr dbgdtr_el0`, `mrs x0, dlr_el0`). Clearing the error first and
    writing 0 to + 0x300 first make no difference.
  - (b) halt-after-reset (`1 << 29`), cpu0 halted at its next reset, unlock,
    + 0x300 = 0, first write to + 0x084: panic "L2C PIO error (addr map
    hole/size mis-match) ... addr=0x202210084 cmd=0x8".
  - (c) halt of a normally running cpu0 from cpu1, then a `nop`: phone died,
    log not read yet.
- So on the A10: halt, restart and halt-after-reset work; running an
  instruction on the halted core does not. On the A9 the same sequence
  works.

### 15.12 No instruction execution on the halted core: why, and what is left

Architecture statements are from Arm's published pseudocode and register
descriptions (fetched for section 13) or, where marked **[ARM, memory]**,
from my knowledge of the manual's access-permission rules, not re-read.
Kernel statements **[B14]**.

#### Answer first

- **Question 3: no.** Without the instruction register I find no way to
  change where a stopped core goes, and nothing in the 14.1 reset path
  takes a branch target or a system-register value from writable memory
  before the lock writes or before the MMU is on.
- The failure pattern (halt fine, every instruction errors, nothing
  executes) matches no architectural condition that your reads leave open.
  It is most likely how this SoC is built or fused. It is also the simplest
  reading of Azad's "partially functional" for A10. I found no software
  switch for it in the kernel, iBoot or the device tree.
- Case (b) has an ordinary explanation (the OS lock after reset) and is not
  the same failure as (a).
- **What remains for A10** is a boot-time entry. One variant keeps the
  "jump from a running iOS" idea: a checkra1n boot leaves the per-core reset
  address unlocked, and then the reset address itself does what the debug
  registers could not (15.12.4).

#### 15.12.1 Architectural conditions

| Condition | Effect on the instruction register | Where to see it | Your readings |
|---|---|---|---|
| Core powered down | access error (a bus error, i.e. the "hole" panic) | + 0x314 bit 0 | 1 in (a) |
| OS double lock | access error | + 0x314 bit 6 | clear (`0x20b`, `0x201`) |
| **OS lock set** | **access error** [ARM, memory] | + 0x314 bit 5 | clear in (a): the vector's first instruction clears it. **Not reported for (b)** |
| External debug access disabled | access error | + 0x314 bit 7 | clear in (a) (set only in the "down" values) |
| Lock access (software lock) | writes ignored | + 0xfb4 bit 1 | clear after the unlock |
| Not in Debug state | write ignored, sticky error | + 0x088 bits 5:0 | `0x13`, halted |
| Sticky error already set | further instructions ignored until cleared | + 0x088 bit 6 | clear before the first instruction |
| Instruction register not empty | overrun flag | + 0x088 bit 24 (empty), bit 28 (overrun) | empty; no overrun in `0x3053d53` |
| Memory-access mode on | the register is not used as described | + 0x088 bit 20 | clear |
| Instruction raises an exception (UNDEFINED, trap, abort) | "taken" inside Debug state: sticky error, nothing else visible [ARM: `AArch64_TakeExceptionInDebugState`] | + 0x088 bit 6 afterwards | **this is what (a) looks like** |
| Illegal-state bit in the halted core's PSTATE | every instruction raises an exception | only through `dspsr_el0`, i.e. needs an instruction | not observable |
| Authentication | halting itself would be refused | + 0xfb8 | `0xf`: non-secure invasive and non-invasive enabled, secure "not implemented" |

- **`0xf` versus `0xaf`:** no. The upper four bits describe the secure
  world. The A9 has one (its monitor), disabled for debug: `0xa`. The A10
  has none: `0x0`. The non-secure half, which is what halting and
  instruction execution depend on, is `0xf` on both. `0xf` is also what
  Azad read on the A11, where it works.
- **Case (b):** a core halted at its first instruction after reset still
  has the OS lock set (the kernel clears it with the vector's first
  instruction, `msr oslar_el1, xzr` at `0xfffffff007138400`). With the lock
  set, the instruction register answers with an error, and on this SoC a
  bus error is the "L2C PIO" panic. That the external write to + 0x300 did
  not clear it is new information (KTRW relies on it on A11); read + 0x314
  bit 5 right after the halt and again after the + 0x300 write to confirm.
  It does not matter for the result: letting the core run that first
  instruction lands in case (a).
- **Case (a)** then has no architectural cause left that a register shows:
  halted, powered, both locks clear, access enabled, no stale error, not in
  memory-access mode, and the instruction does not execute (for
  `msr dbgdtrtx_el0` the transfer-full bit 29 stays clear in `0x3053d53`).
  Remaining explanations: the implementation rejects every instruction in
  Debug state on this chip (design or production fuse), or the halted
  core's state makes every instruction fault (illegal-state bit), which
  cannot be read without the thing that is broken. (c), a core halted in
  normal operation, would separate the two if its log shows the same error
  bit rather than a different fault.

#### 15.12.2 Apple-specific gates

- **Kernel:** on a retail phone it never touches the debug or halt blocks
  (15.3, 15.4). The "halt not supported for this configuration" text is the
  -5 return of the halt routine: CPU data + 0x1c0 is 0 because the
  production gate (`0xfffffff007814a18`) is not set. It checks nothing in
  hardware. The halt-and-read-state code that feeds instructions exists but
  is dead on retail hardware, so Apple's own software does not tell us
  whether instructions work there.
- **Device tree:** `cpu-debug-interface` only describes halt (bit 31 /
  bit 28) and the trace words at halt block + 8 (`5`, then `0x1080003`;
  `0x1080001` to stop). The iPad's tree has the same trace words and
  instruction execution works there without them, so they are not an
  enable. No property names an instruction-execution control.
- **iBoot:** writes nothing in the debug blocks. Its only per-core writes
  are three registers in the block next to the reset address, the same for
  both cores: + 0x30 (mask `0x7000000002000000`, value
  `0x1000000002000000`), + 0x38 (bit 44 set), + 0x2030 (bit 3 cleared)
  (15.9). Their meaning is unknown. They are the only per-core
  configuration Apple applies, and the page is writable from our mapping,
  so they are the one place a production switch could sit; that is a guess
  with no evidence, and changing unknown core-configuration bits on a
  running core is a blind experiment.
- **Writable register that turns it back on:** none identified.

#### 15.12.3 What can be done with no instruction execution

**Debug side.** Everything that changes a halted core's PC, registers or
system registers goes through the instruction register: the resume address
and saved state are system registers (`dlr_el0`, `dspsr_el0`), reachable
only by executing `msr`.

| Facility | Could it redirect? |
|---|---|
| Halt, restart, halt-after-reset, disable-reset | no: they stop and continue at the same PC |
| Breakpoints, watchpoints, halting step | no: they only cause further halts |
| Reset-catch control (+ 0x024) | no: same as halt-after-reset |
| Warm-reset request (+ 0x310) | no: a reset goes to the locked reset address |
| Memory-access mode (status bit 20, then writes to the transfer register) | no. In that mode a transfer-register write makes the core perform "store to [x0], x0 += 4" by executing the corresponding instructions internally [ARM, memory]; it is instruction execution under another name, and load/store was the class that did not work in Debug state even on A11 [K]. Also x0 at the loop is `0x4545010167670101` (the second permission-register value, left by `0xfffffff00713841c`..`2c`): predictable, and not an address |
| PC sample / other read-only views | read-only |

**Kernel side: the 14.1 reset path, every load from memory up to MMU-on.**

```
7138400  msr oslar_el1, xzr ; msr daifset, #0xf
7138408  movk x0, ... ; bl 0x713c58c     ; permission register 1 through __pinst
713841c  movk x0, ... ; bl 0x713c564     ; permission register 2
7138430  adrp x17 ; ldr w17, [x17, #0xe98]   ; (1) lockdown_done   WRITABLE
7138438  cbz  w17, .                         ;     zero: spin, nothing else
713843c  ldr  x17, [0x70e3b20]               ; (2) range begin     locked
713844c  ldr  x19, [0x70e3b28]               ; (3) range end       locked
713845c  msr lower ; msr upper ; msr lock = 1   ; LOCK WRITTEN
713846c  adrp x19, 0x70d8060 ; ldr x1, [x19, #8]  ; (4) table pointer  locked
7138484  ldr  x21, [x1]                      ; (5) CPU data address   WRITABLE
713848c  ldr  w2, [x21, #0x1d0]              ; (6) CPU id             WRITABLE
71384a8  adrp x20, 0x70e3b80                 ;     boot args          locked
71384b0  ldr  x0, [x21, #0xc0]               ; (7) handler            WRITABLE
71384b8  cmp x0, 0x713c000 / 0x713c00c ; else b .   ; only two values pass
71384d8  ldr  x13, [x21, #0x30] ; msr tpidr_el1     ; (8) WRITABLE, data only
71384e0  blr  x0
713c000  adrp x30, 0x727584c  (or 713c00c: 0x7275638)  ; return target fixed
713c024  bl 0x713c4c4                        ; VBAR through __pinst, low vectors
713c02c  ldr x22/x23/x24, [x20, #8/#0x10/#0x18]      ; boot args, locked
713c040  ldr x0, [x21] ; msr tpidrro_el0             ; (9) WRITABLE, data only
713c048  ldr x0, [x21, #0x28] ; mov sp, x0           ; (10) SP_EL1  WRITABLE
713c05c  ldr x0, [x21, #0x18] ; mov sp, x0           ; (11) SP_EL0  WRITABLE
713c2bc  ldr x1, [0x70e3000 + ...]           ; TCR value            locked
713c2d0..713c3c4                             ; TCR, TTBR0/1, MAIR, VBAR, SCTLR:
                                             ; constants or locked globals
```

- Before the lock write the only writable input is (1), and zero only
  spins.
- After the lock and before the MMU is on, the writable inputs are (5) to
  (11). (7) is compared against two constants. The rest are data: a thread
  pointer, a user-read-only register, two stack pointers. No stack is used
  and no branch is taken through any of them before `msr sctlr_el1`; the
  link register is kept in x1/x30 throughout.
- After the MMU is on the stacks are ours, so the first function return is
  ours, but the core is locked: only code inside the range can run.

So the kernel offers no steering either. **The answer to question 3 is
no.**

#### 15.12.4 What remains for A10

| Route (section) | State |
|---|---|
| Debug registers (9 to 12, 15) | halt/restart work; no instruction execution on this SoC. **Closed unless the instruction register can be made to work** |
| Reset address on a stock or in-iOS-jailbroken boot (8.1) | locked by iBoot per the image; the live read of `0x202050000` / `0x202150000` (15.5 R5) has not been reported yet. Worth doing once: bit 0 = 1 expected |
| Sleep/wake (8.5 b) | replayed from the locked sequence. Closed |
| Range mismatch (T2, section 7) | CPU range vs AMCC range not reported yet (`0xfffffff0070e3b20`, `0xfffffff007814a00`). Unlikely, free to read |
| "EL1 cannot execute outside the range with the MMU on" (T1) | never tested on a device; rests on source comment and the vector handler. One test, costs a panic, needs a kernel call |
| Code run from writable memory by design (8.5 c) | none found |
| **Boot-time entry through the boot ROM exploit** | open and well trodden (the A10 is supported by checkra1n on 14.x and by the pongoOS/m1n1 chain this project already uses on the iPad) |

**The variant that keeps a warm jump:** boot iOS with a boot-ROM-exploit
jailbreak (checkra1n lists A10 on 14.1). Its loader patches iBoot so the
reset address is written but **not locked**, and patches the sleep sequence
so it stays that way (pongoOS `iorvbar_yeet` and the reconfig patch, section
8.1) **[D]**. On such a boot:

- `0x202150000` (cpu1) and `0x202050000` (cpu0) are plain writable
  registers: address in bits 35:11, bit 0 left clear.
- cpu1: point its reset address at our code, then the Mach
  `processor_exit` / `processor_start` pair that already works. cpu1 comes
  out of reset at our address, EL1, MMU off, lock registers unwritten. No
  debug registers, no `lockdown_done` trick.
- cpu0: the same register for cpu0, and its next power-gated idle wake
  (about 300 per second on a quiet system, by your measurement) delivers it.
- XNU on the other core can be stopped with the halt register, which works.

Costs and unknowns: it needs the computer at every boot (tethered), like
the project's present DFU boots; whether a checkra1n-booted 14.1 kernel
still arms KTRR and the AMCC lock was not checked (it does not matter for a
core that starts at our address); whether the reset-address register
accepts a write from a mapped user page is one read and one write to test.
This crosses the earlier rule "no reset-address change", which was written
for a phone jailbroken from inside iOS; whether to allow it is the owner's
decision.

If that is not acceptable, I see no warm route on the A10 from what the
binaries and these measurements show.

### 15.13 Measurements on cpu0's debug unit (2026-11-27) [M]

Block `0x202210000`, halt register `0x202240000`.

- Halt-after-reset (w64 `1 << 29`) works: cpu0 stops about 20 ms later.
  Power status `0x2bb` or `0x2b1`, halt register `0x30000000`, debug status
  `0x1053d27` (status field `0x27`, reset catch). After unlock and + 0x300
  = 0 the power status reads `0x211` (OS lock and access-disabled clear).
  Restart (w64 `1 << 30`) works; the phone stays up.
- With that clean state the write to + 0x084 is still refused, as a 32-bit
  write (panic addr=`0x202210084` cmd=0x8, INF `0x2103`) and as one 64-bit
  write to + 0x080 (addr=`0x202210080`, INF `0x2107`). Same on a core halted
  while running normally. **The OS-lock explanation of 15.12.1 for case (b)
  is ruled out**: the external write to + 0x300 does clear the lock.
- Every such panic is raised by cpu0 after it runs again ("from snoop"):
  the refusal is recorded in the halted core and taken when it resumes.
  While it is held, further accesses cost nothing.
- Full read of the block while held: only the first page has content.
  Non-zero: + 0x020 = `0x2`, + 0x088 = `0x1053d27`, + 0x314 = `0x211`,
  + 0xd00 = `0x611f0061`, + 0xd20 = `0x12`, + 0xd28 = `0x10305f06`,
  + 0xd30 = `0x10011120`, + 0xd38 = `0xf0100001`, + 0xd58 = `0x00111000`,
  + 0xfa0 = `0xff`, + 0xfa8 = `0x80000000`, + 0xfb4 = `0x1`, + 0xfb8 =
  `0xf`, + 0xfbc = `0x09106a15`, + 0xfc4 = `0x2`, + 0xfc8 = `0x01000000`,
  + 0xfcc = `0x15`, + 0xfe0.. = `0xc5 0x83 0x4c`, + 0xff0.. =
  `0x0d 0x90 0x05 0xb1`. The read of + 0x000 is refused (bus error).
- Writes on the held core: + 0x08c <- `0x11111111` reads back; + 0x024 <- 0
  reads back 0. Then + 0x080, + 0x400, + 0x408 were written; the restart
  panicked, panic not yet read.
- Block next to the reset address, both cores identical (r64): + 0x000 =
  `0x102000803594001` (**bit 0 set: the reset address is locked**, as
  section 8.1 predicted), + 0x30 = `0x1000080002100000`, + 0x38 =
  `0x129802000000`, + 0x2030 = `0x27`.

Reading of the ID words **[ARM, memory]**: + 0xd00 is the core's main ID
(Apple, part 6), + 0xd28 the debug feature word (6 breakpoints, 4
watchpoints), + 0xfbc/+ 0xfcc a version-8.0 processor debug unit, + 0x020 =
reset-catch pending. A standard unit. + 0xfa8 is the core's affinity word,
`0x80000000`: affinity 0 and **bit 16 clear**. XNU's headers call bit 16
"pcore not ecore" **[S]**, so by its own ID this block belongs to an
efficiency core, or the bit is not reflected there. That does not fit the
15.8 reading that `0x2022` is the performance core; treat the P/E
assignment of this block as open.

### 15.14 The blocked instruction register: where the policy could be

#### Answer first

- **The per-core registers at + 0x30, + 0x38, + 0x2030 are not identified,
  and the chip comparison gives no hint that they are a debug policy.** A9
  iBoot writes no per-core register at all; A11 iBoot writes three
  different ones. None is common to A10 and A11.
- **No other software-visible home for the policy found.** The form of the
  failure (a bus error from the address decoder for writes at + 0x084 only)
  says the register is simply not there for writing on this unit.
- **Memory-access mode is worth one test, but it cannot steer the core
  before its lock.** It would give stores through x0 and a way to load a
  32-bit value into x1. Before the lock writes the reset path never has an
  address in x0 and never uses x1.

#### 1. The per-core registers

| Source | What it says |
|---|---|
| Public XNU (`pexpert/pexpert/arm64/apple_arm64_regs.h`) | names only two registers in this block, for newer chips: CPU status at + 0x100 (low byte = run state, polled when a core is taken down) and a throttle configuration at + 0x218. Neither is one of ours |
| pongoOS | documents + 0x000 only (reset address; bit 0 lock) |
| Device tree | no tunable property for this block (`acc-impl-tunables` is for the cluster block) |
| iBoot, this build (A10) | + 0x30: field 62:60 := 1, bit 25 := 1; + 0x38: bit 44 := 1; + 0x2030: bit 3 := 0. Same for both cores, applied from the chip-revision tunable tables (two revisions, identical per-core entries) |
| iBoot 20H350 for the A9 iPad (fetched, decrypted with the public keys, compared, deleted) | tunable tables contain **only cluster registers** (`0x2202xx`); no per-core block register is written. Instruction injection works there |
| iBoot 20H350 for the A11 (same) | per-core writes at + 0x110 (field 31:30 := 2), + 0x1840 (bits 41:40 := 0), + 0x9000 (a full 64-bit constant), for six cores. None at + 0x30 / + 0x38 / + 0x2030. KTRW works there |

- Values now read: + 0x30 = bits 60, 43, 25, 20; + 0x38 = bits 44, 41, 39,
  36, 35, 25; + 0x2030 = bits 5, 2, 1, 0. The iBoot-written bits are all
  present as written.
- They are delivered through the same mechanism and tables as clock and
  power tuning values, differ by chip generation, and are not written by a
  "lock then verify" sequence like the reset address or the memory
  controller. That is how tuning values look, not how Apple applies a
  security policy in this iBoot. **Not a debug policy as far as I can
  tell; lockability unknown.**
- So the comparison does not point at them. Flipping them on a live core
  would be a blind experiment on core configuration, with no reason to
  expect an effect on the debug unit.

#### 2. Other places

- **The address decoder of the debug block itself.** Your panics are bus
  errors reported by the halted core's own bus logic for a write at + 0x084
  (and for a 64-bit write spanning it), exactly like the error for the
  unimplemented + 0x000, while writes to + 0x08c, + 0x024, + 0x300, + 0xfb0
  are accepted. The instruction register is absent from the write map.
  Whether that is fixed in the design or switched by a fuse cannot be seen
  from software; no register in the kernel, iBoot or device tree refers to
  it.
- **Fuse-derived values:** iBoot publishes the production status in the
  device tree and writes nothing fuse-dependent into the per-core or debug
  blocks.
- **Halt register:** reads 0 idle; the known bits are 31, 30, 29, 28, 26.
  No evidence for a policy bit; writing unknown bits is blind.
- **+ 0x10000 block (`0x202220000`):** by XNU's numbering the cross-trigger
  unit, untested on this phone. It can raise halt and restart requests
  only. **+ 0x20000:** performance monitor. Neither carries instructions.
- XNU's own injection code (public `osfmk/arm64/dbgwrap.c`) uses plain
  32-bit writes to + 0x084 and nothing else: no enable step exists in
  Apple's software for chips where it works.

#### 3. Memory-access mode and stepping

- **What the mode does [ARM, memory]:** with the control bit (bit 20 of
  + 0x088) set on a halted core, an external write to + 0x080 makes the
  core take the word into x1 and store it at [x0], then add 4 to x0; an
  external read of + 0x08c makes it load from [x0] into x1, publish it, and
  add 4 to x0. The instruction register is not written by the debugger, so
  the missing decode at + 0x084 does not necessarily stop it. Public XNU
  confirms the bit and that + 0x088 is written by Apple's own code (it
  clears the bit before injecting). Whether this chip executes the implied
  load/store is unknown; on A11 explicit load/store instructions failed in
  Debug state **[K]**.
- **What it would give:** a store or load at the address in x0; x0 += 4
  per access; x1 := a chosen 32-bit value (zero-extended), and that
  probably even if the store itself faults (the move into x1 comes first;
  the fault sets the error bit, cleared at + 0x090).
- **x0 and x1 in the 14.1 reset path before the lock writes:**

```
7138400  msr oslar_el1, xzr ; msr daifset, #0xf      x0 = reset value
7138408  movk x0 x4 -> 0x4455405566666677            a constant, not an address
7138418  bl 0x713c58c   (uses x2, x3; then __pinst: msr <perm reg 1>, x0 ; ret)
713841c  movk x0 x4 -> 0x4545010167670101            a constant
713842c  bl 0x713c564   (same, perm reg 2)
7138430  adrp x17 ; ldr w17 ; cbz w17, .             x17 only
713843c..7138458  bounds into x17, x19
713845c  lock writes
```

  x0 is the reset value for two instructions, then partial and full
  constants; none is an address in RAM or in a device. x1 is not read by
  any instruction before the lock. The return addresses are in x30 (plain
  `bl`), which the mode cannot touch. The only thing x0 feeds before the
  lock is the value written to the two permission registers; adding
  multiples of 4 to that value does not move control flow.
- **Stores to memory the vector reads later in the same pass:** the vector
  reads `lockdown_done` (already writable by us), the two bounds and the
  table pointer (locked memory: a store would be refused by the memory
  controller once locked, and it is locked on a running system), and the
  `__pinst` words it compares (locked). Nothing else is read before the
  lock.
- **After the lock** x1 does carry the return address across the
  `__pinst` calls (`mov x1, x30` ... `mov x30, x1`, e.g. `713c020`..`28`),
  so a 32-bit value loaded into x1 at a stepped moment would become the
  return address. Two reasons it does not help: the core is already
  locked, and a 32-bit value cannot name RAM on this SoC (RAM starts at
  `0x800000000`).

**So: no.** Memory-access mode, even if it works, does not give a
redirect before the lock. It is still a cheap way to learn whether the
core executes anything at all in Debug state: set the control bit on the
parked core, write + 0x080 once, and look at the error bit and at whether
x0-relative behaviour is visible (with x0 a constant the store must fault:
expect the error bit, no bus error). That result would only be diagnostic.

The conclusion of 15.12.4 stands: on this A10 the debug route ends at
"halt, restart, halt-after-reset", and the reset-address lock is now
confirmed by a live read (bit 0 set on both cores under an in-iOS
jailbreak).

**Added to 15.13 [M]:** the panic after the held-core writes names + 0x080
(addr=`0x202210080` cmd=0x8, INF `0x2103`). On a held core + 0x024 and
+ 0x08c writes are accepted, + 0x080 and + 0x084 are refused: the inbound
path (data and instructions into the core) is closed, the outbound register
and the control registers are open. With the phone busy (cluster state 9,
power status `0x20b`) + 0xfa8 = `0x80000000` and + 0xd00 = `0x611f0061`,
as at reset: the affinity word does not follow load. (This also closes the
memory-access-mode idea of 15.14: it needs + 0x080.)

## 16. Other A10 routes on iOS 14.1

Added 2026-11-27. Goal to judge against: our own code at EL1 with the MMU
off on one core, from an in-iOS jailbreak, no computer at boot. Marks:
**[B14]** read in the 18A8395 kernelcache, **[iB]** read in this phone
family's iBoot image (19H422 build; the 18A8395 iBoot was not fetched),
**[M]** measured on the phone, **[D]** from a public write-up or source,
not checked, **[A]** assumed.

### Answer first

- Every published KTRR weakness for A10 is closed in 14.1, checked in the
  binary where the write-up allows it. Being on 14.1 instead of 15.8.8
  changes nothing here: the published software holes were fixed in iOS
  10.2.
- There is **no stray instruction**: a scan of every 4-byte word of the
  whole kernelcache, kexts and non-executable segments included, finds
  TTBR1, VBAR and SCTLR writes only in `__LAST.__pinst`.
- **One thing is not settled by anything I can read and is cheap to
  measure: whether the memory controller's read-only lock is still set
  after a system sleep.** XNU sets it once at boot and has no second call
  site. If nothing re-arms it on wake, the kernel's read-only range becomes
  ordinary RAM after the first sleep, including the reset vector. That
  would be a complete route to the goal. I rate it unlikely (it is the
  obvious thing for Apple to get right, and nobody has published it), but
  it is three reads.
- Second measurable unknown, independent of the first: whether the CPU
  side blocks writes to the range from user mode at all. Public
  descriptions disagree.
- If both come back "closed", nothing in-iOS remains that I can name, and
  the checkra1n-boot variant of 15.12.4 is the fallback.

### 16.1 Survey

| # | Weakness | Needs | Fixed | 18A8395 / iBoot |
|---|---|---|---|---|
| 1 | Reset path took the kernel base addresses from a writable boot-args struct (Luca Todesco, iOS 10.0 to 10.1.1) [D: Siguza, Azad] | kernel write | 10.2 | **closed [B14]**: boot args are read from `0xfffffff0070e3b80`, in `__DATA_CONST` (`0xfffffff0071384a8`, `713c02c`..`3c`) |
| 2 | `__pinst` page inside the executable range (same exploit) [D] | kernel call | 10.2 | **closed [B14]**: range end = start of `__LAST` minus `__LASTDATA_CONST` minus 1 (`0xfffffff007271674`..`b8`), stored in locked memory and used unchanged by the vector |
| 3 | Stray protected-register writes in executable code (the reason `__pinst` exists) | kernel call | 10.x | **none [B14]**, table below |
| 4 | "Zero bounds means skip the lock" branch in the vector (present in older sources) | write to the stashed bounds | n/a | bounds are in locked memory and zero now spins (`7138448`, `7138458`) [B14] |
| 5 | External debug: halt at reset, skip the lock by instruction injection (KTRW, A11) [D] | kernel read/write, device mappings | never (hardware) | **A10: halt works, injection is absent [M]** (15.11 to 15.14) |
| 6 | Per-core reset address not locked | boot-chain code execution | n/a | locked: bit 0 set on both cores [M]; iBoot sets it [iB] |
| 7 | Sleep/wake register replay editable | boot-chain code execution | n/a | iBoot rebuilds the reset-address writes with the lock bit in the replay sequence (`0x19014`..`0x191b4`) [iB]; the sequence's own lock [D], not read on the phone |
| 8 | Boot ROM exploit, then never arm the locks (checkm8 / pongoOS) [D] | computer at each boot | cannot be fixed | applies to this phone |
| 9 | Fault injection, row hammer (Siguza's list) [D] | hardware | n/a | not considered |

**Protected-register writes in the whole image [B14]** (range end
`0xfffffff00776bfff`):

| Register | Address | Segment | In executable range? |
|---|---|---|---|
| TTBR1 | `0xfffffff007770000` | `__LAST.__pinst` | no |
| VBAR | `0xfffffff007770008` | `__pinst` | no |
| TCR | `0xfffffff007770010` | `__pinst` | no |
| SCTLR | `0xfffffff007770018` | `__pinst` | no |
| TCR | `0xfffffff00713041c`, `49c`, `51c`, `59c`, `0xfffffff0071319e4` | `__TEXT_EXEC`, exception entry/exit | **yes** (value built from constants just before; known since section 3) |
| CPACR | `0xfffffff00713c3f0` | `__TEXT_EXEC`, start path | yes |
| MAIR | `0xfffffff00713c340` | `__TEXT_EXEC`, start path | yes |

No match anywhere in `__PLK_TEXT_EXEC`, `__PRELINK_TEXT`, `__KLD` or data
for TTBR1, VBAR or SCTLR. TCR alone does not move the kernel's tables or
turn the MMU off.

**Reset, idle and wake paths.** Same code for all three (15.10.1,
15.12.3). Writable inputs: `lockdown_done` before the lock (spin only);
after it the CPU-data address, CPU id, handler (two accepted values),
thread pointer, two stack pointers. Once the MMU is on, the first C
function (`0xfffffff00727584c` idle resume, `0xfffffff007275638` cold
start) runs on a stack we chose, so its returns are ours: control inside
locked code on a locked core. That was the persistence half of the 10.1.1
exploit and is still there; without #2 it leads nowhere.

**Per-core lock registers.** Written at two places only (15.1). Cleared by
a core reset (the vector rewrites them every time). A core can be kept from
resetting with the halt register's bit 26 [D: KTRW], which keeps a lock,
never removes one. A core can be held *before* its lock at will [M], but
not moved.

**Memory controller.**

- The kernel arms the lock in one function with one caller
  (`0xfffffff007271db8`, called at `0xfffffff007198a28`); the register
  table it uses (`0xfffffff0070e3a38`) is referenced only by the parser,
  the read-back and that function. **XNU never arms it again, on wake or
  otherwise. [B14]**
- iBoot describes the registers to the kernel: lower limit `0x7e4`, upper
  limit `0x7e8`, lock `0x7ec` with mask 1 (the code that fills
  `/chosen/lock-regs`, `0x1763c`, `0x17664`, `0x1768c`) relative to the
  controller at `0x200000000` (device tree `mcc`, 0x300000 long). Those
  three constants occur nowhere else in the iBoot code, and the part of the
  wake sequence I traced contains power-manager and reset-address writes
  plus one controller bit (`0x200000794` bit 0, also set and verified at
  boot), not the read-only lock. **[iB]** I did not trace how iBoot
  programs the two limits (data-driven), so "the wake sequence does not
  re-lock" is not established; it is only not contradicted.
- What the lock stops: writes from every bus master [D]. Coprocessors
  (always-on, storage, camera, graphics, security) reach RAM through the
  same controller; none has a documented bypass. Not verified.
- Across system sleep the controller loses power with the rest of the SoC
  [A]. Either the replay sequence re-arms the lock, or the controller's
  lock state is retained, or it is open after wake. **Not known.**

### 16.2 The candidate and its first experiment

**Candidate: the read-only lock after a sleep/wake.** If it is not set,
RAM in the range is writable again while the kernel still believes it is
protected. Chain to the goal, each step with something we already have:

1. Write the reset vector's own instructions in RAM (the page of
   `0xfffffff007138000`), so that the code before the lock writes branches
   to a loader instead.
2. Reset a core: Mach exit/start for cpu1, or an idle wake for cpu0.
3. That core runs the modified vector: EL1, MMU off, lock unwritten.

Step 1 additionally needs a writer the CPU does not stop. That is the
second unknown: the published descriptions disagree on whether the CPU
blocks writes into its range (Azad: the MMU faults writes to the range;
Siguza: the CPU range governs execution, the controller governs writes)
[D]. If the CPU does block them at EL1, user mode through our own mapping
may still not be blocked; and an access through a non-cached mapping goes
straight to RAM.

**Experiment E1 (reads only).**

| Step | Read | Expected if locked |
|---|---|---|
| a | Kernel read: 0x100 bytes at `0xfffffff0070e3a38+S` (aperture count/size at + 0 / + 4, plane count/stride at + 8 / + 0xc, aperture address at + 0x10, page-size shift at + 0x9c, then offset/mask/value triples for lower limit, upper limit, enable, write-disable, lock) | confirms `0x200000000`, `0x7e4`, `0x7e8`, `0x7ec` and gives the plane layout; use these, not my numbers, for b |
| b | Map the controller page; r32 lower limit, upper limit, lock (per plane) | limits consistent with `rorgn_begin` / `rorgn_end` (`0xfffffff007814a00+S`); lock bit 1. The two limits are read by the kernel at boot [B14]; the lock register is only ever written by it, so its read is the one untested access |
| c | Let the phone really sleep (unplugged, screen off, long enough; confirm a wake happened), then repeat b in the same boot | lock bit still 1 |

- Lock bit 0 after a wake: the candidate is alive; go to E2.
- Lock bit 1 before and after: closed. (Whether it was retained or
  re-armed does not matter.)

**Experiment E2 (writes; only if E1 shows the lock clear, or as a
deliberate test of the CPU side).** Map one page of the range into the
process with a non-cached attribute (attribute index 1, `0x44`, in this
kernel's MAIR) and write a spare word, then read it back through the same
mapping.

| Target page | Tests |
|---|---|
| `__LAST` (the `__pinst` page; zeros after its 0x40 bytes). Outside the CPU range, inside the controller's range | the controller alone |
| a padding word in `__TEXT_EXEC` | the CPU side for user-mode writes |

With the lock set, a write into the range may be dropped silently or raise
the controller's error interrupt (the kernel has an "AMCC Error" handler):
possibly a panic. That is why E2 comes after E1.

### 16.3 Ranking

| Rank | Route | Status |
|---|---|---|
| 1 | Read-only lock not re-armed after sleep, then rewrite the reset vector | unknown, E1 decides; unlikely |
| 2 | Find cpu1's debug block / make the instruction register work | scan and 15.14 say no so far |
| 3 | Published software holes (#1 to #4) | closed [B14] |
| last | checkra1n boot, then point the unlocked reset address at our code (15.12.4) | should work by the sources; needs the computer at each boot |
