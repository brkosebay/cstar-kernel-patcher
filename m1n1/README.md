# m1n1 patches for starting Linux from a running iOS

`git format-patch` output of existing commits in Orchard's m1n1 fork, unchanged. Nothing here goes to upstream
Asahi.

Base: `OrchardLinux/m1n1` `18670493a3b7` ("Merge orchard (15 patches)"). Apply with `git am` in `series` order.

- `a9/`: 41 patches, branch `warm-entry-table` (head `7668fed`).
- `a8/`: 41 patches, branch `warm-entry-a8-1` (head `03f94d9`). Its `0001`–`0027` are the same commits as in `a9/`.

"Ran: yes" means the commit was in a warm-entry body that ran on a device. It does not mean every step in it was
checked on its own. Sources: our flight ledger, experiment notes and flight logs (not published here).

## Shared patches (a9 and a8 `0001`–`0027`), status on iPad 5

| No. | Commit | What it does | Ran |
|---|---|---|---|
| 0001 | `084c368` | Port the warm-entry body onto Orchard's tree | yes |
| 0002 | `a4c6375` | Keep the normal build unchanged | yes |
| 0003 | `b9be09e` | Switch off GPIO interrupt modes iOS left armed | yes |
| 0004 | `eb63c49` | Stop the SmartIO coprocessor | yes (the step did nothing until `0010`) |
| 0005 | `75cdab7` | Release the voltage sequencer hold | yes |
| 0006 | `234bc4c` | Restore the clock sources iOS parked | yes |
| 0007 | `fd379ee` | Start the internal NVMe | yes |
| 0008 | `a8432b1` | Boot an entry from the internal disk without a host | yes (entry listing); autoboot not known |
| 0009 | `be6064e` | Restore the PMGR save latch | yes |
| 0010 | `7752f6a` | SmartIO stop: treat an auto-gated power state as on | yes |
| 0011 | `e45145f` | Pass the A9 AOP boot arguments and sensor calibration | yes |
| 0012 | `8041553` | Quiesce SmartIO mailboxes before stopping its CPU | yes |
| 0013 | `0d73f95` | Leave the inherited GPU off for Linux | yes |
| 0014 | `b45989c` | Use the stock m1n1 boot interface | yes |
| 0015 | `c529619` | Restore the cold voltage sequencer mode | yes |
| 0016 | `9c3a286` | Restore the S8003 GPU PLL5 | yes |
| 0017 | `c6a687a` | Hand off the display scanout in the cold state | yes |
| 0018 | `c628b4a` | Normalize the retained J71t AOP SPI state | yes |
| 0019 | `90d7a1e` | Publish the display DART tables before rollback | yes |
| 0020 | `6faa77f` | Certify the AOP handoff to Linux | yes |
| 0021 | `c789a39` | Split the AOP handoff at the firmware copy | yes |
| 0022 | `d26acf1` | Set physical scanout mode before DART bypass | yes |
| 0023 | `adffd51` | Normalize the A9 CPU performance state | yes, in the form amended by `0024` |
| 0024 | `7d9bfd6` | Revert the unsafe cold cpufreq initialization | yes |
| 0025 | `b4fbc9f` | Switch on the SPI0 power state for the AOP handoff | yes |
| 0026 | `77bf7f4` | Keep SPI0 powered from the handoff into Linux | yes |
| 0027 | `238f2c0` | Stop every running periodic AOP SPI0 channel | yes |

## a9 only

| No. | Commit | What it does | Ran on iPad 5 |
|---|---|---|---|
| 0028 | `a4a98fd` | Log the heap peak and body span before the kernel starts | not known |
| 0029 | `66fca63` | Include `heapblock.h` | not known |
| 0030 | `d893b67` | Use the existing `_base` declaration | not known |
| 0031 | `8cc53d1` | Cross-call with a deadline for a held core | yes |
| 0032 | `a9a8d11` | A table of register fixes per board | yes |
| 0033 | `e47ff1e` | CPU idle controls from that table | yes, on both cores |
| 0034 | `7e84aaa` | Release the CPU voltage controller iOS leaves off | yes |
| 0035 | `b661279` | Leave the AOP as on a cold start; the driver needs no patch | yes |
| 0036 | `e43e9d2` | Enter from a C\* Linux too, and hand on the SEP's buffers | yes, both parts |
| 0037 | `0b46a73` | Watchdog of 120 s after an entry from Linux, until Linux takes it over | yes; it has never had to reset the device |
| 0038 | `8be1526` | Use the display as Linux leaves it | yes |
| 0039 | `7777543` | Keep the storage controller at the address the previous system gave it. Linux's Wi-Fi window covered the fixed one, and the first read aborted | yes; the abort is gone |
| 0040 | `2bad694` | Reset 30 s after an exception on an entry from Linux, and say so on the screen | in the body that ran; not needed yet |
| 0041 | `7668fed` | Clear GPIO interrupts that iOS left latched. One start from iOS stalled in Linux's GPIO driver; this is the likely cause | in the body that ran; one good start since |

## a8 only (iPod touch 6)

| No. | Commit | What it does | Ran on iPod touch 6 |
|---|---|---|---|
| 0028 | `78ebd8b` | Per-board platform table and the n102 (A8, 4K) path | yes |
| 0029 | `917e6f4` | Keep the root slot copy off the stack | yes |
| 0030 | `6f90be6` | XNU segment table for iOS 12.5.8 (16H88) | yes |
| 0031 | `689d7ef` | Two debug breadcrumbs in the entry code | yes |
| 0032 | `8e2f3e2` | Breadcrumbs through the C entry | yes |
| 0033 | `35f1499` | Breadcrumbs around the first device-tree walk | yes |
| 0034 | `229b331` | Keep the watchdog armed until a proxy host connects | yes |
| 0035 | `fb80441` | Clean USB detach, watchdog armed before USB start | yes |
| 0036 | `f708797` | Watchdog stays armed with a host connected | yes |
| 0037 | `41aa3c8` | Program the cold-boot idle controls before the hand-off | yes |
| 0038 | `efebacf` | Report the buffer iOS scans out as the boot framebuffer | yes |
| 0039 | `2f432f9` | Find that buffer through the display DART | yes |
| 0040 | `2c24ef0` | Storage takeover: report in `/chosen`, locate the sleep marker | not known |
| 0041 | `03f94d9` | Keep the storage report in `.bss` for the loader's data offsets | not known |

The iPod runs the shared patches through its own board path; their iPad status above says nothing about the iPod.
