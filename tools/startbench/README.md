# startbench: what does a start from iOS cost?

One user-space program that compares a start from iOS with a start from DFU on the same device, to find the full
overhead of a method. As a bonus it shows what each method does well, so that the best parts can be combined.

It reads no kernel counter, so it gives the same kind of number for every method and for a DFU start.

```sh
cc -O2 -static -pthread -o startbench startbench.c      # on any arm64 Linux
./startbench dfu /var/tmp > dfu1.json                   # about 2 to 3 minutes
python3 compare.py --base dfu*.json --test ios*.json
```

## What each number tells apart

| Result | Sensitive to | A method changes it by |
|---|---|---|
| `int_loop`, `page_walk`, `copy` | clocks, voltage, memory, page-table layout | leaving hardware in another state than DFU, or another page-table layout. **No FP involved** |
| `stolen_int`, `stolen_fp` | CPU time taken from a computing program | the FP path. `fp_price` is the difference, taken from alternating one-second turns |
| `switch_int`, `switch_fp` | cost of a task switch | the same, when tasks alternate |
| `timer_late_*` | how late a timer wakes a task while all cores run FP | time with interrupts masked, or interrupts held back from a core |
| `fp_all_cpus_speedup` | second core | cores missing, slower, or blocking each other |
| `fp_state_lost` | FP registers damaged | **must be 0.** Speed is not worth comparing before it is |
| `memory_total`, `largest_reservation` | memory kept for the monitor, size of the address space | |
| `fsync_*` | storage | storage state after iOS |

Building with `-DBREAK_FP` damages one register on purpose; `fp_state_lost` must then be above 0.

GPU speed is not covered. Use a fixed scene of the same Mesa build for that.

## Rules for a fair comparison

- **Compare ratios, not devices.** An A7 and an A9 differ far more than two methods do. Give each method as its
  change against DFU on its own device. Two methods can be compared directly only on the same device.
- **Know what else differs.** If the DFU and iOS starts use different kernels, run the DFU baseline with the kernel
  closest to the tested one, and say what differs (page size, address bits, configuration, commit). Where the same
  kernel can start both ways, also run that: it separates the start from the kernel.
- Three starts per side, one run per start, alternating DFU and iOS. One start can be lucky.
- Same root file system, services, screen state, power supply and CPU clock limit (`performance` governor). Wait
  until the device is below 40 °C and two minutes after boot.
- `compare.py` calls a change better or worse only when it is larger than the spread between the DFU runs. With
  three runs that is a rough filter, not a statistical test.
- Publish the JSON files with the result.
