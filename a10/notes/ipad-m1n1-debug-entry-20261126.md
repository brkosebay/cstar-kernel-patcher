# iPad m1n1 body for a debug-delivered core (2026-11-26)

Implements the three m1n1 changes of `a10-ktrr-locked-20261126.md` 14.2 as a
build variant of the j71t warm body. Host-only: built, audited, not flown.

## Build

| | |
|---|---|
| Fork, branch | `build/third_party/orchard-m1n1` (worktree `orchard-m1n1-dbg`), local branch `warm-entry-debug-entry` = `warm-entry-a8-1` (03f94d9) + the 3 kboot commits of `warm-entry-ldr-gpuclk-sioaop` (heap-peak log) + 3 commits. Head `c15df86`. Not pushed |
| Make flag | `WARM_ENTRY=1 WARM_DEBUG_ENTRY=1` (j71t only; the Makefile refuses it with `WARM_PLATFORM=n102`) |
| Build command | `M1N1_ORCHARD_REF=warm-entry-debug-entry M1N1_WARM_DEBUG_ENTRY=1 M1N1_ORCHARD_STEM=m1n1-warm-debug-entry M1N1_ORCHARD_BODY=m1n1-body-debug-entry.bin scripts/kpp/build-m1n1-orchard-warm.sh` (new env var in that script; no autoboot, proxy only) |
| Body | `build/kcall16/payloads/m1n1-body-debug-entry.bin`, 1294336 bytes, sha256 `9ac173c3ad2e497112aefa659c072b34a9c84e752b5dd0b814f1cce241b8f91d` |
| Symbols, info | `build/kcall16/artifacts/m1n1-warm-debug-entry.{symbols.txt,build-info.txt,fp-audit.txt}` |
| Other variants | Without the flag the same branch builds a body byte-identical to its parent's except the 30-byte version tag, and passes all five j71t audits |
| j71t audits | 4 of 5 hold. `verify-m1n1-warm-debug.py` fails only because `warm_smp_config` (WARMSMP1) and `cpu_nodes` are gone from the symbol table (the linker drops them: the paths that used them refuse on this entry) |

## Entry contract for the cpu1 stub

The layout is the existing `stage_mboots` v9 layout (`tools/ios-kpp-probe/restore/kcall16.m`), unchanged. The body is position-independent and relocates itself.

| Item | Value |
|---|---|
| Core state | EL1, SCTLR_EL1.M = 0 (the body panics if M is set). C/I may be off. DAIF masked (the body does not mask DAIF before `exception_initialize`). Any SPSel. Nothing else is required: no TCR/MAIR/TTBR, VBAR, SP or TPIDR value |
| Never | No CPACR_EL1 access and no FP/SIMD in the stub |
| Branch target | `body_pa + 0x800` (`_start`; `_vectors_start` is at +0) |
| Registers | `x0` = physical address of the boot-args block. No other register is read. No stack is needed: the body uses its own stack inside its image (`_stack_bot` = body + 0x13c000) |
| Memory before the branch | Whole stage in DRAM at its physical place, written to the point of coherency (the stub copies with the MMU off; the loader flushed its user buffer). `ic iallu; dsb sy; isb` before the branch, as the trampoline does |
| Canvas | `0x87e15c000`, 12 MiB (framebuffer bank 2) |
| Boot args | canvas + 0x100000, rv3 exactly as `stage_mboots` builds it: rev 3, ver 222, virt_base = phys_base = `0x800000000`, mem_size `0x7bbe4000`, `top_of_kernel_data` = `align16K(body_pa + blen) + 2 MiB`, video base `0x87c95c000` stride 8192 2048×1536×32, devtree = ADT PA, size, cmdline, boot_flags 0, mem_size_actual `0x80000000`. **Hard stops:** revision ≠ 3 or mem_size_actual = 0 → `wfi` loop |
| ADT | canvas + 0x104000 |
| Body | `body_pa = canvas + align16K(0x104000 + adt_len)`; heap = `top_of_kernel_data` .. + 6 MiB, which must fit in the canvas |
| Trace page | `0x87ed58000` (last 16 KiB of the canvas), mapped Normal-NC by the body |
| Not read | the restore record at canvas + 0x3200, WARMSMP1, the pen mailbox |
| Watchdog | The body does not touch the watchdog until USB and the console are up. It then calls `wdt_disable()` (ADT `/arm-io/wdt`, MMU on) and enters the proxy poll loop. The stub's watchdog stores (trampoline lines 599 to 614) are recommended. If the stub skips them, the iOS deadline (about 60 s) must last until the body's `wdt_disable()` |

### Optional hand-off record `WARMDBE1`

The record is at body + `0x102c80` (symbol `warm_debug_entry`, 8-byte aligned, `.data`). Find it by its magic: there is exactly one copy in the image. As built, it holds magic and version and is zero elsewhere. If the loader leaves it unfilled, the body runs the same way and reports `UNFILLED`.

| Off | Field | Who | Value |
|---|---|---|---|
| 0x00 | magic | body | `0x314542444d524157` ("WARMDBE1") |
| 0x08 | version | body | 1 |
| 0x10 | flags | loader | bit 0 DELIVERED (required in a filled record), bit 1 WDT_STOPPED, bit 2 OTHER_HELD |
| 0x18 | entry_mpidr | loader | MPIDR_EL1 of the entry core (`0x80000001`) |
| 0x20 | held_cpu_mpidr | loader | the held core (`0x80000000`); 0 = none |
| 0x28 | held_cpu_park_pa | loader | informational |
| 0x30 | held_cpu_data_pa | loader | informational (cpu0 data + 0xb8) |
| 0x38 | checksum | loader | `0x444247454e545259 ^ q[0..6]` (the seven u64 from magic to +0x30) |
| 0x40 | checksum_inverse | loader | `~checksum` |
| 0x48 | body_status | body | `0x554e46494c` UNFILLED, `0x4f4b` OK, `0x424144` BAD, `0x4d5049445200` MPIDR |
| 0x50..0x78 | observed MPIDR, CNTFRQ, SCTLR, TCR, TTBR1, VBAR | body | values at entry |
| 0x80 | join_entry | body | address of `_warm_secondary_start` (body + 0x8a8) |
| 0x88 | join_prepare | body | address of `warm_debug_entry_prepare_join` |

A filled record that is BAD, or whose entry_mpidr differs from the real MPIDR, or whose held core is the entry core, stops the body. The stop comes in `_start_c` before any MMIO: stage `0xf5` in red, then `wfi`. The body cleans the record to memory after its checks.

## What changed in the body (all under `WARM_DEBUG_ENTRY`)

1. **MMU.** `m1n1_main` skips the inherited TCR/MAIR checks and logs the entry values. `mmu_init_warm` builds m1n1's own 4-level tables (`mmu_init_pagetables`, cold permission encoding) and keeps the j71t Normal-NC mappings (banks 0/1, canvas prefix, latch page, trace page). `mmu_enable` uses the cold `mmu_configure()` (own MAIR, TCR 48-bit, TTBR0 = TTBR1 = own L0), with the cold SCTLR base value. It keeps the proven staged M → `ic iallu` → DC ISW → C → I transition.
2. **Boot CPU from MPIDR_EL1.** See the list below.
3. **C\* capture invalid.** `warm_cstar_capture` stores `captured = 2` (one instruction, `mov x9,#2`). `kboot_cstar_k2_finalize` returns 19 with "refused: debug-delivered entry …". The C\* loader's `check_entry` (both callers, before anything else) fails with "debug-delivered entry: the entry capture holds reset values …". `warm_restore_loader_sites` does not read the restore record.
4. **No CPACR.** The `msr cpacr_el1` in `warm_roundtrip_restore` is a `nop`, so later offsets are unchanged. The roundtrip probes, whose snapshot reads CPACR, are refused.

### cpu0 assumptions found and handled

| Place | Before | Now |
|---|---|---|
| `startup.c _start_c` | TPIDR_EL1 = cpu-id of the ADT node in state "running" (XNU's boot core, 0) | `warm_debug_entry_init()`: `boot_cpu_idx` = MPIDR aff0, `boot_cpu_mpidr` = MPIDR, TPIDR_EL1, boot core's `spin_table[].mpidr`; aff1/aff2 ≠ 0 stops the body |
| `smp.c smp_start_secondaries` | boot index from ADT "running"; PMGR-starts every other core | boot index already set from MPIDR; on this entry it refuses to start any core (the other one is held by the debugger) |
| `smp.c smp_warm_secondary_entry` | fixed `spin_table[1]`, TPIDR 1, mailbox required | slot and TPIDR = joining core's MPIDR aff0; refuses the boot core's slot; mailbox may be NULL |
| `smp.c smp_warm_release_cpu1` (+ `observed_mpidr & 0xff == 1`) | adopts the pen secondary 1 | refused (no pen secondary on this entry) |
| `cstar_loader.c` `smp_is_alive(1)` | assumes secondary = 1 | unreachable: `check_entry` fails first |
| `is_boot_cpu()`, `exception.c`, `iodev.c`, `hv*.c`, `mitigations.c`, `payload.c` | use `boot_cpu_idx`/`boot_cpu_mpidr` | correct once these come from MPIDR; no change |
| `kboot.c dt_set_cpus` (next stage's boot CPU) | skips the DT node whose `reg` equals own MPIDR, prunes dead cores, sets release addresses | already MPIDR-based; no change. The FDT header's `boot_cpuid_phys` is not set by m1n1, and Linux takes its boot CPU from MPIDR |
| `memory.c mmu_secondary_setup` | `secondary_stacks[smp_id()]` | set by `warm_debug_entry_prepare_join` |
| AIC / timer | warm path: WFE spin mode, no `aic_init`, no timer IRQ | unchanged. CNTFRQ is reported, see open items |

**Joining cpu0 later (14.3 step 7).** Proxy `call(record.join_prepare, 0)` returns the stack top (0 on error). Then redirect cpu0 with `dlr_el0 = record.join_entry`, `x0 = 0`, `x1 = stack top`, and restart it. Afterwards `smp_is_alive(0)` is true and cpu0 runs MMU-off in the WFE spin table.

## CPACR / FP audit

Script: `scripts/kpp/verify-m1n1-debug-entry-fp.py`. It uses capstone over the raw body and the `llvm-nm` map. Report: `m1n1-warm-debug-entry.fp-audit.txt`.

- CPACR_EL1 `mrs`/`msr` encodings (`0xd5381040`/`0xd5181040` + Rt) in the whole image: **none**. The flown `j71t-a8-1-auto` body has two, at 0x9cc and 0x270d0.
- Build flags: C uses `-mgeneral-regs-only`, except `FP_OBJECTS` (`kboot_gpu.c`, `math/*`). Rust uses `aarch64-unknown-none-softfloat`.
- Functions with FP/SIMD instructions: `get_simd_state`, `put_simd_state`, `get_core_counts`, `dt_set_resvmem`, `calc_power_t8103/t600x`, `dt_set_gpu`, `expf`, `powf`, `__math_invalidf`.
- I traced direct calls and branches from `_start`, `_warm_secondary_start`, the vectors, `exc_unk` and `cpu_reset`, without crossing `proxy_process`. **None** of the FP functions is reachable. None is address-taken (`adr`, `adrp+add` or a data pointer) except `calc_power_*`, by `dt_set_gpu`. Indirect branches on that path are the iodev ops, printf/Rust fmt, `dart_*`, `warm_debug_stage` and `init_cpu`; their possible targets include no FP function.
- FP is reachable only behind host commands: `P_GET/PUT_SIMD_STATE`, and `kboot_prepare_dt` → `dt_set_gpu` (Linux DT preparation). In contrast, the flown autoboot body reaches `dt_set_gpu` without a host command.

## Open items

- **CNTFRQ_EL0 on the delivered core is not measured.** `udelay` and every USB timeout depend on it. The body logs it and stores it at record + 0x58, but it cannot fix it at EL1. Read it in the census: `mrs x0, cntfrq_el0` = `0xD53BE000`; expect 24000000.
- **Implementation-defined tuning registers (HID/chicken) stay at reset values.** The body runs `init_cpu_features_only`, like the warm path. Running cold m1n1's `init_cpu` on this core is untested.
- **Linux on this core.** A chainload from the proxy is still allowed. Linux's CPU setup writes CPACR_EL1, and `P_KBOOT_PREPARE_DT` runs the FP code above. Both belong to the later explicit decision.
- **Loader-pinned offsets.** `_start` stays at 0x800 and `debug_putc` at 0xab8. `MBOOTS_M1N1_DAIF_UNMASK_OFF` 0xf4fc no longer matches, so those milestone options die on their signature check. WARMSMP1 is absent, so `--warm-smp` dies "config missing". Both are fail-closed.
- The staged MMU enable invalidates all cache levels by set/way, which discards any dirty lines the held cpu0/XNU still has in L2. The existing warm path does the same.
