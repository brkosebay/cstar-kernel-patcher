#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Put the C* patches (CONFIG_ARM64_CSTAR) on an Orchard kernel tree, and check the result.

  cstar.py check  TREE [--ref REV]         do the patches still apply? Changes nothing.
  cstar.py apply  TREE [--branch NAME]     put them on a new branch on top of HEAD
  cstar.py verify BUILD [--objdump CMD]    check a finished build: options, and the monitor's register rules
                                           in vmlinux and in every module

TREE is a git checkout. BUILD is the kernel's object directory (it holds .config and vmlinux).

After `apply`, build with the kernel's own option fragment, for example:
  make ARCH=arm64 orchard_apple16k_defconfig orchard_cstar.config       (A9)
  make ARCH=arm64 orchard_apple4k_defconfig orchard_cstar4k.config        (A7, A8)

`check` is meant to run on every update of the kernel: exit code 0 means nothing to do, 1 names the patch and the
files that need a person. A patch that applies is not proof that the kernel is right; `verify` and a boot are.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SERIES = sorted((HERE.parent / 'kernel' / 'current').glob('*.patch'))
SCAN = HERE / 'cstar_sysreg_scan.py'
FRAGMENTS = {'16K': '+++ b/arch/arm64/configs/orchard_cstar.config', '4K': '+++ b/arch/arm64/configs/orchard_cstar4k.config'}


def git(tree, *args, env=None, stdin=None, ok=True):
    r = subprocess.run(['git', '-C', str(tree), *args], env={**os.environ, **(env or {})}, stdin=stdin,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if ok and r.returncode:
        sys.exit(f'git {" ".join(args[:3])}: {r.stdout.strip()}')
    return r


def title(patch):
    m = re.search(r'^Subject: (?:\[PATCH[^]]*\] )?(.*(?:\n .*)*)', patch.read_text(), re.M)
    return ' '.join(m[1].split())


def try_series(tree, ref):
    """Apply in a scratch index. Returns (patch, output) of the first failure, or None."""
    if git(tree, 'grep', '-q', '-E', '^config ARM64_CSTAR$', ref, '--', 'arch/arm64/Kconfig', ok=False).returncode == 0:
        print(f'{ref} already has ARM64_CSTAR: nothing to apply')
        sys.exit(0)
    with tempfile.TemporaryDirectory() as tmp:
        env = {'GIT_INDEX_FILE': str(Path(tmp) / 'index')}
        git(tree, 'read-tree', ref, env=env)
        for p in SERIES:
            with open(p) as f:
                r = git(tree, 'apply', '--cached', '--3way', '-', env=env, stdin=f, ok=False)
            if r.returncode or 'with conflicts' in r.stdout:
                return p, r.stdout
            print(f'ok  {title(p)}')
    return None


def explain(failure):
    p, out = failure
    files = sorted(set(re.findall(r"^U (.+)$|'([^']+)' with conflicts|^error: (?:patch failed: )?([^:]+)[:]", out, re.M)))
    print(f'\nneeds a person: {p.name}\n  {title(p)}')
    for f in sorted({next(x for x in t if x) for t in files}):
        print(f'  conflict in {f}')


def cmd_check(a):
    failure = try_series(a.tree, a.ref)
    if failure:
        explain(failure)
        return 1
    print(f'all {len(SERIES)} patches apply to {git(a.tree, "log", "-1", "--format=%h %s", a.ref).stdout.strip()}')
    return 0


def cmd_apply(a):
    if git(a.tree, 'status', '--porcelain', '--untracked-files=no').stdout.strip():
        sys.exit('the tree has uncommitted changes')
    failure = try_series(a.tree, 'HEAD')            # so that a conflict never leaves a half-patched tree
    if failure:
        explain(failure)
        return 1
    git(a.tree, 'switch', '-c', a.branch)
    r = git(a.tree, 'am', '--3way', *map(str, SERIES), ok=False)
    if r.returncode:
        git(a.tree, 'am', '--abort', ok=False)
        sys.exit(f'git am failed, branch {a.branch} is unpatched:\n{r.stdout}')
    print(f'{len(SERIES)} patches on branch {a.branch}')
    return 0


def check_config(build):
    """Every line of the fragment must have survived Kconfig."""
    have = (build / '.config').read_text().splitlines()
    values = dict(l.split('=', 1) for l in have if l.startswith('CONFIG_') and '=' in l)
    fragment = FRAGMENTS['4K' if 'CONFIG_ARM64_4K_PAGES' in values else '16K']
    text = next(p for p in SERIES if fragment in p.read_text()).read_text()
    text = text[text.index(fragment):]
    bad = []
    for line in text.splitlines():
        off = re.match(r'^\+# (CONFIG_\w+) is not set$', line)
        on = re.match(r'^\+(CONFIG_\w+)=(.*)$', line)
        if off and off[1] in values:
            bad.append(f'{off[1]}={values[off[1]]}, must be off')
        elif on and on[1] != 'CONFIG_ARM64_VA_BITS_39' and values.get(on[1]) != on[2]:
            bad.append(f'{on[1]} is {values.get(on[1], "off")}, must be {on[2]}')
    if not {'CONFIG_ARM64_VA_BITS_39', 'CONFIG_ARM64_VA_BITS_38'} & values.keys():
        bad.append('no 39-bit (16K pages) or 38-bit (4K pages) address space selected')
    return bad


def scan(objdump, target, mode):
    dump = subprocess.Popen([*objdump, '-d', str(target)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    r = subprocess.run([sys.executable, str(SCAN), *mode], stdin=dump.stdout, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True)
    dump.stdout.close()
    if dump.wait():
        sys.exit(f'{objdump[0]} failed on {target}')
    return r


def cmd_verify(a):
    build = Path(a.build)
    objdump = a.objdump.split() if a.objdump else next(
        ([t] for t in ('llvm-objdump', 'llvm-objdump-19') if shutil.which(t)), None)
    if not objdump and shutil.which('xcrun'):
        objdump = ['xcrun', 'llvm-objdump']
    if not objdump:
        sys.exit('no llvm-objdump found, use --objdump')
    failed = False

    bad = check_config(build)
    print('options:', 'ok' if not bad else 'WRONG')
    for b in bad:
        print('  ', b)
    failed |= bool(bad)

    wide = '\nCONFIG_ARM64_CSTAR_USER_VA_47=y' in (build / '.config').read_text()
    r = scan(objdump, build / 'vmlinux', ['vmlinux', os.devnull, *(['user-va47'] if wide else [])])
    print('vmlinux register rules:', 'ok' if not r.returncode else 'BROKEN')
    if r.returncode:
        print(r.stdout)
        failed = True

    modules = sorted(p for p in build.rglob('*.ko') if 'stage' not in p.parts)
    hits = [(m, r.stdout) for m in modules for r in [scan(objdump, m, ['module'])] if r.returncode]
    print(f'{len(modules)} modules:', 'ok' if modules and not hits else 'none found' if not modules else 'BROKEN')
    for m, out in hits:
        print(f'  {m}\n{out}')
    failed |= bool(hits)
    print('PASS' if not failed else 'FAIL')
    return int(failed)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('check')
    p.add_argument('tree')
    p.add_argument('--ref', default='HEAD')
    p.set_defaults(fn=cmd_check)
    p = sub.add_parser('apply')
    p.add_argument('tree')
    p.add_argument('--branch', default='cstar')
    p.set_defaults(fn=cmd_apply)
    p = sub.add_parser('verify')
    p.add_argument('build')
    p.add_argument('--objdump')
    p.set_defaults(fn=cmd_verify)
    a = ap.parse_args()
    if not SERIES:
        sys.exit('no patches in kernel/current')
    return a.fn(a)


if __name__ == '__main__':
    sys.exit(main())
