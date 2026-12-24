#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compare startbench runs of ONE device:  compare.py --base dfu*.json --test ios*.json

Prints the median of each side, the change, and the spread of the base runs. A change inside the spread is noise.
"""
import argparse
import json
from statistics import median

LOWER = {'int_loop', 'fp_loop', 'stolen_int', 'stolen_fp', 'switch_int', 'switch_fp', 'page_walk', 'timer_late_p50',
         'timer_late_p99', 'timer_late_max', 'fsync_p50', 'fsync_p99', 'fp_price', 'fp_state_lost'}
HIGHER = {'cpus', 'copy', 'fp_all_cpus_speedup', 'memory_total', 'largest_reservation'}

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--base', nargs='+', required=True)
ap.add_argument('--test', nargs='+', required=True)
a = ap.parse_args()
base, test = ([json.load(open(f)) for f in fs] for fs in (a.base, a.test))
for side, runs in (('base', base), ('test', test)):
    print(f'{side}: {len(runs)} runs, ' + '; '.join(sorted({f"{r['label']} / {r['kernel']} / {r['page_size'] // 1024}K "
          f"/ max {r['khz_max'] // 1000} MHz" for r in runs})))
if len({r['khz_max'] for r in base + test}) > 1:
    print('WARNING: different CPU clock limits, the runs are not comparable')
if min(len(base), len(test)) < 3:
    print('WARNING: fewer than 3 runs on a side, no useful spread')


def column(runs, name):
    return [r['results'][name]['value'] for r in runs if name in r['results']]


print(f'\n{"":24}{"base":>11}{"test":>11}  {"unit":8}{"change":>9}{"spread":>9}')
for name, r in base[0]['results'].items():
    b, t = column(base, name), column(test, name)
    if not t:
        continue
    mb, mt = median(b), median(t)
    if r['unit'] == 'percent':                  # a difference in points says more than a ratio of tiny numbers
        change, spread, form = mt - mb, max(b) - min(b), '{:+.3f}pt'
    elif mb:
        change, spread, form = 100 * (mt / mb - 1), 100 * (max(b) - min(b)) / mb, '{:+.1f}%'
    else:
        change, spread, form = mt - mb, max(b) - min(b), '{:+g}'
    word = ''
    if abs(change) > spread and change and name in LOWER | HIGHER:
        word = 'better' if (change < 0) == (name in LOWER) else 'worse'
    print(f'{name:24}{mb:11.4g}{mt:11.4g}  {r["unit"]:8}{form.format(change):>9}'
          f'{form.format(spread).lstrip("+"):>9}  {word}')


def switch_price(runs):
    return median(x - y for x, y in zip(column(runs, 'switch_fp'), column(runs, 'switch_int')))


print('\nWhat FP costs on top of integer work (this is where the methods differ):')
print(f'  CPU time      base {median(column(base, "fp_price")):.4f} %    test {median(column(test, "fp_price")):.4f} %')
print(f'  task switch   base {switch_price(base):.3f} us   test {switch_price(test):.3f} us')
if any(x for r in base + test for x in [r['results']['fp_state_lost']['value']]):
    print('\nFP STATE WAS LOST in at least one run: fix that before comparing speed')
