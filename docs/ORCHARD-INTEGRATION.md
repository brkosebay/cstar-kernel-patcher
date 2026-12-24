# C\* in Orchard: how to get to one kernel

Proposal, 24 December 2026. The goal: a device needs one Orchard install, and
it starts from DFU and from iOS alike. Nobody patches or builds a kernel.

## Where the three parts go

| Part | Home | Form |
|---|---|---|
| Running inside XNU's root table | Orchard's kernel, `CONFIG_ARM64_CSTAR` | 11 patches, no driver touched |
| What iOS leaves behind in the hardware | Orchard's m1n1, the warm entry | a table per board ([M1N1-WARM-ENTRY.md](M1N1-WARM-ENTRY.md)) |
| Leaving iOS | the boot app and its helper | outside the kernel |

Drivers get no iOS-specific code. A bug that a start from iOS only makes
visible is fixed in the driver as a normal bug.

## Step 1: a second kernel from the same source

Orchard chooses a kernel per chip by its platform name (`apple-16k`,
`apple-4k`). Add `apple-16k-cstar` and `apple-4k-cstar`: the same tree and
defconfig plus the option fragment. An install carries both kernels, and m1n1
starts the one that fits how it was entered: the boot entry for a start from
iOS is already marked `orchard-entry ios`.

- Nothing changes for a start from DFU or for A10 and later: the option is off
  in their kernel.
- Cost: a second image (about 9 MB) and a second set of modules on the device,
  and a second build in CI.
- `tools/cstar.py verify` runs in that build. It fails if a new kernel version
  writes a register the monitor compares.

This is the part that can be proposed now.

## Step 2: one image, decided at boot

Today about 70 places ask for the option at build time. They fall into three
groups:

| Group | Examples | Can it be decided at boot? |
|---|---|---|
| Address layout | 39-bit instead of 48-bit addresses (38 with 4K pages), where the linear map, modules and vmalloc lie | No, it is fixed in the image. But the C\* layout can be used for every start: 39 bits is 512 GB |
| Which root table and which register values | `swapper_pg_dir`, TCR, TTBR1, SCTLR at entry | Yes: m1n1 already passes the values in the device tree |
| Features C\* cannot have | kexec, CPU hotplug, KPTI, idle states that lose a core | Yes: refuse them when the kernel was entered from iOS, keep them otherwise |

The result is one kernel per page size, for DFU and iOS, with the full feature
set when started from DFU. It changes the address layout of every Orchard
device, so it needs testing on all of them. It should follow step 1, not hold
it up.

## A shortcut that was considered

The C\* kernel should also run without a monitor, if m1n1 gives it a stand-in
root table on a DFU start: the FP handshake writes the ordinary "FP on" value.
Then the C\* image alone could serve A7 to A9. But every start would lose
kexec, CPU hotplug and KPTI, and `apple-16k` also serves A10 to A13. Not
recommended as the default. It is useful for testing: the same image from DFU
and from iOS shows what iOS alone changes. Not tried.

## Order

1. The PCIe port lookup fix: a general bug, its own pull request.
2. The patches of `kernel/current/` with the option off by default.
3. The platform names, the build check and the install of the second kernel.
4. m1n1's warm entry, once the driver patches are gone.
5. Step 2.
