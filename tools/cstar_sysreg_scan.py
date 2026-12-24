#!/usr/bin/env python3
"""Scan `llvm-objdump -d` output for accesses to the five registers the C* design constrains.

Matches by instruction encoding, not by mnemonic: any 32-bit word in an executable section that decodes as MRS/MSR
of CPACR, TTBR1, TCR, SCTLR or VBAR (EL1 or the EL12 alias) counts, also when objdump prints it as `.word`/`.inst`.
A literal-pool word that happens to match fails the gate (fail closed) and has to be looked at.

usage: llvm-objdump -d FILE | cstar-sysreg-scan.py inventory            # TSV: reg, access, function, address, word
       llvm-objdump -d vmlinux | cstar-sysreg-scan.py vmlinux REPORT [user-va47]    # apply the vmlinux policy, exit 1 on a miss
       llvm-objdump -d x.ko | cstar-sysreg-scan.py module               # exit 1 on any scoped access

Scope: every access (read or write) to CPACR; writes to TTBR1, TCR, SCTLR, VBAR. Reads of those four are neither
trapped nor compared by the monitor (docs/kpp/CSTAR-LINUX-SPEC.md section 5, last rows).
"""
import re
import sys

# (o0, op1, CRn, CRm, op2) with op0 = 2 + o0
REGS = {
    (1, 0, 1, 0, 2): 'CPACR_EL1', (1, 5, 1, 0, 2): 'CPACR_EL12',
    (1, 0, 2, 0, 1): 'TTBR1_EL1', (1, 5, 2, 0, 1): 'TTBR1_EL12',
    (1, 0, 2, 0, 2): 'TCR_EL1', (1, 5, 2, 0, 2): 'TCR_EL12',
    (1, 0, 1, 0, 0): 'SCTLR_EL1', (1, 5, 1, 0, 0): 'SCTLR_EL12',
    (1, 0, 12, 0, 0): 'VBAR_EL1', (1, 5, 12, 0, 0): 'VBAR_EL12',
}
GATE = 'cstar_cpacr_gate'
GATE_WORD = 0xd5181040  # msr cpacr_el1, x0

# CPACR: functions that may contain an access, each with the reason it is harmless. Nothing else may.
CPACR_ALLOW = {
    GATE: 'the one handshake write, exact encoding checked',
    'init_el2': 'EL2-only: init_kernel_el branches here only when entered at EL2; the A9 has no EL2 and enters at EL1',
    '__finalise_el2': 'EL2-only: finalise_el2 returns at once unless the boot CPU was entered at EL2',
}
# Writers of TTBR1/TCR/SCTLR/VBAR that may exist in the image, each with the reason.
WRITE_ALLOW = {
    'record_mmu_state': 'SCTLR: only when the entry endianness differs from the build (never on the A9), MMU off',
    'init_el1': 'SCTLR: MMU-off value at entry, before the MMU is on; not observable by the monitor (spec 0.3)',
    '__cpu_setup': 'TCR: writes the inherited value, and only when the register differs (spec 2.2)',
    '__enable_mmu': 'TTBR1: inherited value, only when it differs; SCTLR: inherited value with the MMU on (spec 2.3)',
    '__primary_switched': 'VBAR: installs the kernel vectors on the boot CPU; VBAR is not compared (spec 3)',
    '__secondary_switched': 'VBAR: installs the kernel vectors on a secondary CPU',
    GATE: 'VBAR: inherited vector base around the handshake, kernel vectors restored after it (spec 3.2)',
    'init_el2': 'EL2-only entry path; the A9 enters at EL1',
    '__finalise_el2': 'EL2-only (VHE finalisation); returns at once after an EL1 entry',
    'enter_vhe': 'EL2-only (VHE entry)',
    'spectre_bhb_enable_mitigation': 'VBAR: only on CPUs with a branch-history mitigation; Twister has none',
    'cpu_enable_pan': 'SCTLR: only when the CPU has PAN (ARMv8.1); the A9 is ARMv8.0',
    'cpu_enable_fpmr': 'SCTLR: only with FEAT_FPMR',
    'cpu_enable_mops': 'SCTLR: only with FEAT_MOPS',
    'cpu_enable_ls64': 'SCTLR: only with FEAT_LS64',
    'cpu_enable_ls64_v': 'SCTLR: only with FEAT_LS64_V',
    'cpu_trap_el0_impdef': 'SCTLR: only with FEAT_TIDCP1',
    'spectre_v4_enable_mitigation': 'SCTLR: only with SSBS (ARMv8.5)',
    'cpu_enable_trap_ctr_access': 'SCTLR: clears UCT, which is already 0 in the inherited value; sysreg_clear_set '
                                  'skips an unchanged value (spec 5)',
    'cpu_emulate_effective_ctr': 'SCTLR: clears UCT, already 0 in the inherited value; skipped when unchanged',
    'cstar_restart_jump': 'SCTLR: inherited value with the MMU off; TCR, VBAR: inherited values. The kernel has ended, '
                          'no handshake follows before m1n1 has the same state as at the entry from iOS',
    'cstar_restart_pen': 'SCTLR: inherited value with the MMU off, on the CPU that waits for m1n1',
    '__do_kernel_fault': 'SCTLR: MTE tag-fault recovery; the A9 has no MTE and cannot raise that fault',
}

# TCR_EL1 writers that exist only with ARM64_CSTAR_USER_VA_47. They change T0SZ and nothing else, with the empty root in
# TTBR0: the wide value for user space, the inherited one while the identity map is in use. The gate puts the inherited
# value back for the handshake.
USER_VA_TCR = {
    'setup_arch': 'cpu_uninstall_idmap: user space geometry on the boot CPU',
    'secondary_start_kernel': 'cpu_uninstall_idmap: the same on a secondary CPU',
    'cpu_install_idmap': 'inherited value for the identity map (restart through m1n1)',
    'cpu_uninstall_idmap': 'user space geometry again',
    'linear_map_split_to_ptes': 'both of the above around a wait in the identity map',
}

LINE = re.compile(r'^\s*([0-9a-f]+):\s+((?:[0-9a-f]{2} ){4}|[0-9a-f]{8})\s')
SYM = re.compile(r'^[0-9a-f]+ <(.+)>:$')


def scan(stream):
    sym = '?'
    for line in stream:
        m = SYM.match(line)
        if m:
            sym = m.group(1)
            continue
        m = LINE.match(line)
        if not m:
            continue
        raw = m.group(2).strip()
        word = int(''.join(reversed(raw.split())), 16) if ' ' in raw else int(raw, 16)
        if word & 0xffd00000 != 0xd5100000:
            continue
        key = ((word >> 19) & 1, (word >> 16) & 7, (word >> 12) & 15, (word >> 8) & 15, (word >> 5) & 7)
        reg = REGS.get(key)
        if not reg:
            continue
        read = bool(word & (1 << 21))
        if read and not reg.startswith('CPACR'):
            continue
        yield reg, 'read' if read else 'write', sym, m.group(1), word


def main():
    mode = sys.argv[1]
    hits = list(scan(sys.stdin))
    if mode == 'inventory':
        for reg, acc, sym, addr, word in hits:
            print(f'{reg}\t{acc}\t{sym}\t{addr}\t{word:08x}')
        return 0
    if mode == 'module':
        for reg, acc, sym, addr, word in hits:
            print(f'{reg}\t{acc}\t{sym}\t{addr}\t{word:08x}')
        return 1 if hits else 0
    assert mode == 'vmlinux'
    report = open(sys.argv[2], 'w')
    wide = 'user-va47' in sys.argv[3:]
    errors = []
    for reg, acc, sym, addr, word in hits:
        cp = reg.startswith('CPACR')
        allow = CPACR_ALLOW if cp else WRITE_ALLOW
        if wide and reg == 'TCR_EL1' and sym in USER_VA_TCR:
            allow = USER_VA_TCR
        ok = sym in allow
        if cp and sym == GATE and word != GATE_WORD:
            ok = False
        report.write(f'{reg}\t{acc}\t{sym}\t{addr}\t{word:08x}\t{"allowed: " + allow[sym] if ok else "NOT ALLOWED"}\n')
        if not ok:
            errors.append(f'{reg} {acc} in {sym} at {addr} ({word:08x})')
    cpacr = [h for h in hits if h[0].startswith('CPACR')]
    in_gate = [h for h in cpacr if h[2] == GATE]
    if len(in_gate) != 1 or in_gate[0][4] != GATE_WORD:
        errors.append(f'{GATE} must hold exactly one CPACR access, msr cpacr_el1, x0; found {len(in_gate)}')
    gate_tcr = sum(h[0] == 'TCR_EL1' and h[2] == GATE for h in hits)
    if gate_tcr != (2 if wide else 0):
        errors.append(f'{GATE} must write TCR_EL1 {"twice (inherited value, then its own)" if wide else "never"}; '
                      f'found {gate_tcr}')
    # Positive control: the matcher and the symbol attribution must find the known EL2-only accesses.
    for fn in ('init_el2', '__finalise_el2'):
        if not any(h[2] == fn for h in cpacr):
            errors.append(f'positive control failed: no CPACR access found in {fn}')
    if not any(h[0] == 'TTBR1_EL1' and h[2] == '__enable_mmu' for h in hits):
        errors.append('positive control failed: no TTBR1_EL1 write found in __enable_mmu')
    by = {}
    for reg, acc, sym, _, _ in hits:
        by.setdefault(reg.split('_')[0], []).append(sym)
    for reg in ('CPACR', 'TTBR1', 'TCR', 'SCTLR', 'VBAR'):
        names = by.get(reg, [])
        print(f'{reg}: {len(names)} in {", ".join(sorted(set(names))) or "-"}')
    for e in errors:
        print('error:', e, file=sys.stderr)
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
