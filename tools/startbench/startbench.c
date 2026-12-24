// SPDX-License-Identifier: GPL-2.0-only
/*
 * startbench: what does the way Linux was started cost?
 *
 * Runs in user space on any arm64 Linux, needs nothing from the kernel, and so gives comparable numbers for a
 * start from DFU and for any method of starting from iOS. See README.md for how to compare.
 *
 *   cc -O2 -static -pthread -o startbench startbench.c
 *   ./startbench LABEL [DIR]  > run.json     DIR: also time 4 KiB write + fsync there (writes one temporary file)
 *
 * The timed loops are inline assembly, so that "integer" really has no FP or SIMD instruction in it.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define REPS 9
#define SLICES 25
#define MAXCPU 8

static double ns_per_tick;

static inline uint64_t ticks(void)
{
	uint64_t t;

	__asm__ volatile("isb\n\tmrs %0, cntvct_el0" : "=r"(t));
	return t;
}

static int cmp(const void *a, const void *b)
{
	double x = *(const double *)a, y = *(const double *)b;

	return (x > y) - (x < y);
}

static double quant(double *v, int n, double q)
{
	qsort(v, n, sizeof(*v), cmp);
	return v[(int)(q * (n - 1) + 0.5)];
}

static void out(const char *name, const char *unit, double value)
{
	printf(",\n  \"%s\": {\"value\": %.6g, \"unit\": \"%s\"}", name, value, unit);
	fflush(stdout);
}

static int pin(int cpu)
{
	cpu_set_t s;

	CPU_ZERO(&s);
	CPU_SET(cpu, &s);
	return sched_setaffinity(0, sizeof(s), &s);
}

/* Fixed work. Both loops are a dependency chain, so they follow the CPU clock and nothing else. */
static void work_int(uint64_t n)
{
	uint64_t x = 1;

	__asm__ volatile("1: mul %1, %1, %1\n\tadd %1, %1, #1\n\tsubs %0, %0, #1\n\tb.ne 1b"
			 : "+r"(n), "+r"(x) :: "cc");
}

static void work_fp(uint64_t n)
{
	__asm__ volatile("fmov d0, #1.0\n\tfmov d1, #0.5\n"
			 "1: fmul d0, d0, d1\n\tfadd d0, d0, d1\n\tsubs %0, %0, #1\n\tb.ne 1b"
			 : "+r"(n) :: "cc", "d0", "d1");
}

static double time_work(void (*f)(uint64_t), uint64_t n)
{
	uint64_t t = ticks();

	f(n);
	return (ticks() - t) * ns_per_tick / n;
}

/*
 * Time taken away from a program that only computes: read the counter in a tight loop and add up the gaps.
 * With @fp every round has one FP instruction, so whatever a method does to give FP back after an interrupt
 * lies inside a gap. The difference between the two is the price of that, for any method.
 */
struct stolen {
	double percent, per_s;
};

static struct stolen steal(int fp, double seconds)
{
	uint64_t start = ticks(), last = start, end = start + seconds * 1e9 / ns_per_tick, now, sum = 0;
	uint64_t limit = 400 / ns_per_tick;		/* 0.4 us: far above one round */
	struct stolen s = { 0 };
	int n = 0;

	do {
		if (fp)
			__asm__ volatile("fadd d0, d0, d0" ::: "d0");
		else
			__asm__ volatile("nop");
		__asm__ volatile("mrs %0, cntvct_el0" : "=r"(now));
		if (now - last > limit) {
			sum += now - last;
			n++;
			__asm__ volatile("mrs %0, cntvct_el0" : "=r"(now));
		}
		last = now;
	} while (now < end);
	s.percent = 100.0 * sum / (now - start);
	s.per_s = n / seconds;
	return s;
}

/* Two processes on one CPU take turns through pipes; with @fp both use FP in every turn. */
static double switches(int fp, int rounds)
{
	int a[2], b[2];
	char c = 0;
	pid_t child;
	uint64_t t;

	if (pipe(a) || pipe(b))
		return -1;
	child = fork();
	if (!child) {
		for (int i = 0; i < rounds; i++) {
			if (read(a[0], &c, 1) != 1)
				_exit(1);
			if (fp)
				__asm__ volatile("fadd d0, d0, d0" ::: "d0");
			if (write(b[1], &c, 1) != 1)
				_exit(1);
		}
		_exit(0);
	}
	t = ticks();
	for (int i = 0; i < rounds; i++) {
		if (write(a[1], &c, 1) != 1 || read(b[0], &c, 1) != 1)
			break;
		if (fp)
			__asm__ volatile("fadd d0, d0, d0" ::: "d0");
	}
	t = ticks() - t;
	waitpid(child, NULL, 0);
	close(a[0]); close(a[1]); close(b[0]); close(b[1]);
	return t * ns_per_tick / 1000 / (2.0 * rounds);
}

/*
 * Holds a pattern in all 32 SIMD registers over many interrupts and compares. Any difference is lost FP state.
 * Returns the number of bad rounds.
 */
static uint64_t fp_state(double seconds, uint64_t seed, uint64_t *rounds)
{
	uint64_t end = ticks() + seconds * 1e9 / ns_per_tick, bad = 0, n = 0;

	while (ticks() < end) {
		uint64_t x = seed + ++n, diff = 0, spin = 200000;

		__asm__ volatile(
			".irp r,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31\n"
			"add x9, %2, #\\r\n\tdup v\\r\\().2d, x9\n.endr\n"
			"1: subs %1, %1, #1\n\tb.ne 1b\n"
#ifdef BREAK_FP		/* proves that the check can fail */
			"fmov d5, xzr\n"
#endif
			".irp r,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31\n"
			"add x9, %2, #\\r\n\tumov x10, v\\r\\().d[0]\n\teor x10, x10, x9\n\torr %0, %0, x10\n"
			"umov x10, v\\r\\().d[1]\n\teor x10, x10, x9\n\torr %0, %0, x10\n.endr\n"
			: "+r"(diff), "+r"(spin) : "r"(x)
			: "cc", "x9", "x10", "v0", "v1", "v2", "v3", "v4", "v5", "v6", "v7", "v8", "v9", "v10", "v11",
			  "v12", "v13", "v14", "v15", "v16", "v17", "v18", "v19", "v20", "v21", "v22", "v23", "v24",
			  "v25", "v26", "v27", "v28", "v29", "v30", "v31");
		bad += diff != 0;
	}
	*rounds = n;
	return bad;
}

static atomic_int go, stop;

struct job {
	pthread_t t;
	int cpu, kind;		/* 0: fixed FP work, 1: FP state check, 2: FP load until stop */
	double result;
	uint64_t rounds;
};

static void *worker(void *p)
{
	struct job *j = p;

	pin(j->cpu);
	while (!atomic_load(&go))
		;
	if (j->kind == 0)
		j->result = time_work(work_fp, 200000000);
	else if (j->kind == 1)
		j->result = fp_state(20, 0x1234567800000000ull * (j->cpu + 1), &j->rounds);
	else
		while (!atomic_load(&stop))
			work_fp(100000);
	return NULL;
}

static void start(struct job *j, const int *cpus, int n, int kind)
{
	atomic_store(&go, 0);
	atomic_store(&stop, 0);
	for (int i = 0; i < n; i++) {
		j[i] = (struct job){ .cpu = cpus[i], .kind = kind };
		if (pthread_create(&j[i].t, NULL, worker, &j[i])) {
			fprintf(stderr, "cannot start a thread\n");
			exit(1);
		}
	}
	atomic_store(&go, 1);
}

static void join(struct job *j, int n)
{
	for (int i = 0; i < n; i++)
		pthread_join(j[i].t, NULL);
}

/* How late a 1 ms timer wakes a normal task while every CPU computes with FP. */
static void timer_latency(double *p50, double *p99, double *max)
{
	enum { N = 10000 };
	static double late[N];
	struct timespec t, now;

	clock_gettime(CLOCK_MONOTONIC, &t);
	for (int i = 0; i < N; i++) {
		t.tv_nsec += 1000000;
		if (t.tv_nsec >= 1000000000) {
			t.tv_nsec -= 1000000000;
			t.tv_sec++;
		}
		clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, NULL);
		clock_gettime(CLOCK_MONOTONIC, &now);
		late[i] = (now.tv_sec - t.tv_sec) * 1e6 + (now.tv_nsec - t.tv_nsec) / 1e3;
	}
	*p50 = quant(late, N, 0.5);
	*p99 = quant(late, N, 0.99);
	*max = late[N - 1];
}

/* A random walk over 64 MiB, one cache line per 4 KiB page: caches, and above all the page-table walk. */
static double walk(void)
{
	size_t pages = (64 << 20) / 4096, i, k, tmp;
	char *m = mmap(NULL, pages * 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
	size_t *order = malloc(pages * sizeof(*order));
	uint64_t seed = 42, t;
	void **p;

	if (m == MAP_FAILED || !order)
		return -1;
	madvise(m, pages * 4096, MADV_NOHUGEPAGE);
	for (i = 0; i < pages; i++)
		order[i] = i;
	for (i = pages - 1; i; i--) {
		seed = seed * 6364136223846793005ull + 1442695040888963407ull;
		k = (seed >> 33) % (i + 1);
		tmp = order[i]; order[i] = order[k]; order[k] = tmp;
	}
	#define AT(x) (m + order[x] * 4096 + (order[x] % 64) * 64)
	for (i = 0; i < pages; i++)
		*(void **)AT(i) = AT((i + 1) % pages);
	p = (void **)AT(0);
	for (i = 0; i < pages; i++)
		p = *p;
	t = ticks();
	for (i = 0; i < 40 * pages; i++)
		p = *p;
	t = ticks() - t;
	__asm__ volatile("" :: "r"(p));
	munmap(m, pages * 4096);
	free(order);
	return t * ns_per_tick / (40.0 * pages);
}

static double copy_rate(void)
{
	size_t n = 32 << 20;
	char *a = malloc(n), *b = malloc(n);
	uint64_t t;

	if (!a || !b)
		return -1;
	memset(a, 1, n);
	memset(b, 2, n);
	t = ticks();
	for (int i = 0; i < 16; i++) {
		memcpy(b, a, n);
		__asm__ volatile("" :: "r"(b) : "memory");
	}
	t = ticks() - t;
	free(a);
	free(b);
	return 16.0 * n / (t * ns_per_tick);
}

/* Largest range one program can reserve: shows a small address space. Nothing is touched. */
static double reserve_gib(void)
{
	for (size_t gib = 1 << 17; gib; gib /= 2) {
		void *p = mmap(NULL, gib << 30, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);

		if (p != MAP_FAILED) {
			munmap(p, gib << 30);
			return gib;
		}
	}
	return 0;
}

static int fsync_times(const char *dir, double *p50, double *p99)
{
	enum { N = 300 };
	static char block[4096];
	static double v[N];
	char path[4096];
	int fd;

	snprintf(path, sizeof(path), "%s/.startbench.XXXXXX", dir);
	fd = mkstemp(path);
	if (fd < 0)
		return -1;
	unlink(path);
	for (int i = 0; i < N; i++) {
		uint64_t t = ticks();

		memset(block, i, sizeof(block));
		if (pwrite(fd, block, sizeof(block), i * sizeof(block)) != sizeof(block) || fsync(fd)) {
			close(fd);
			return -1;
		}
		v[i] = (ticks() - t) * ns_per_tick / 1000;
	}
	close(fd);
	*p50 = quant(v, N, 0.5);
	*p99 = quant(v, N, 0.99);
	return 0;
}

static long read_long(const char *path)
{
	FILE *f = fopen(path, "r");
	long v = -1;

	if (f) {
		if (fscanf(f, "%ld", &v) != 1)
			v = -1;
		fclose(f);
	}
	return v;
}

static long hottest(void)
{
	char path[80];
	long max = -1, v;

	for (int i = 0; i < 40; i++) {
		snprintf(path, sizeof(path), "/sys/class/thermal/thermal_zone%d/temp", i);
		v = read_long(path);
		if (v > max)
			max = v;
	}
	return max;
}

static double median_of(double (*f)(void), int n)
{
	double v[REPS];

	for (int i = 0; i < n; i++)
		v[i] = f();
	return quant(v, n, 0.5);
}

int main(int argc, char **argv)
{
	uint64_t frq, bad = 0, rounds = 0;
	int cpus[MAXCPU], n = 0, cpu;
	double v[REPS], one, p50, p99, max;
	double pi[SLICES], pf[SLICES], price[SLICES], gi[SLICES], gf[SLICES];
	struct stolen si, sf;
	struct job j[MAXCPU];
	struct utsname u;
	cpu_set_t allowed;

	if (argc < 2 || argc > 3 || strpbrk(argv[1], "\"\\")) {
		fprintf(stderr, "usage: startbench LABEL [DIR] > run.json\n");
		return 2;
	}
	__asm__ volatile("mrs %0, cntfrq_el0" : "=r"(frq));
	ns_per_tick = 1e9 / frq;
	sched_getaffinity(0, sizeof(allowed), &allowed);
	for (int i = 0; i < CPU_SETSIZE && n < MAXCPU; i++)
		if (CPU_ISSET(i, &allowed))
			cpus[n++] = i;
	cpu = cpus[n - 1];
	uname(&u);
	printf("{\n  \"version\": 1, \"label\": \"%s\", \"kernel\": \"%s\", \"page_size\": %ld, \"cpus\": %d,\n"
	       "  \"khz_max\": %ld, \"temp_before\": %ld, \"results\": {\"cpus\": {\"value\": %d, \"unit\": \"count\"}",
	       argv[1], u.release, sysconf(_SC_PAGESIZE), n,
	       read_long("/sys/devices/system/cpu/cpufreq/policy0/scaling_max_freq"), hottest(), n);
	out("memory_total", "MiB", (double)sysconf(_SC_PHYS_PAGES) * sysconf(_SC_PAGESIZE) / (1 << 20));
	out("largest_reservation", "GiB", reserve_gib());

	pin(cpu);
	work_int(500000000);			/* let the clock go up */
	for (int i = 0; i < REPS; i++)
		v[i] = time_work(work_int, 200000000);
	out("int_loop", "ns", quant(v, REPS, 0.5));
	for (int i = 0; i < REPS; i++)
		v[i] = time_work(work_fp, 200000000);
	one = quant(v, REPS, 0.5);
	out("fp_loop", "ns", one);

	/*
	 * Short turns, so that a change of load or clock hits both. The price of FP is small: take it from the
	 * pairs, not from the two totals.
	 */
	for (int i = 0; i < SLICES; i++) {
		si = steal(0, 1);
		sf = steal(1, 1);
		pi[i] = si.percent;
		pf[i] = sf.percent;
		price[i] = sf.percent - si.percent;
		gi[i] = si.per_s;
		gf[i] = sf.per_s;
	}
	out("stolen_int", "percent", quant(pi, SLICES, 0.5));
	out("stolen_fp", "percent", quant(pf, SLICES, 0.5));
	out("fp_price", "percent", quant(price, SLICES, 0.5));
	out("stolen_int_gaps", "per_s", quant(gi, SLICES, 0.5));
	out("stolen_fp_gaps", "per_s", quant(gf, SLICES, 0.5));

	switches(0, 20000);
	for (int i = 0; i < REPS; i++)
		v[i] = switches(0, 20000);
	out("switch_int", "us", quant(v, REPS, 0.5));
	for (int i = 0; i < REPS; i++)
		v[i] = switches(1, 20000);
	out("switch_fp", "us", quant(v, REPS, 0.5));

	out("page_walk", "ns", median_of(walk, 5));
	out("copy", "GB/s", median_of(copy_rate, 5));

	sched_setaffinity(0, sizeof(allowed), &allowed);
	start(j, cpus, n, 0);
	join(j, n);
	max = 0;
	for (int i = 0; i < n; i++)
		if (j[i].result > max)
			max = j[i].result;
	out("fp_all_cpus_speedup", "x", n * one / max);

	start(j, cpus, n, 2);
	timer_latency(&p50, &p99, &max);
	atomic_store(&stop, 1);
	join(j, n);
	out("timer_late_p50", "us", p50);
	out("timer_late_p99", "us", p99);
	out("timer_late_max", "us", max);

	start(j, cpus, n, 1);
	join(j, n);
	for (int i = 0; i < n; i++) {
		bad += j[i].result;
		rounds += j[i].rounds;
	}
	out("fp_state_lost", "rounds", bad);
	out("fp_state_checked", "rounds", rounds);

	if (argc == 3) {
		if (fsync_times(argv[2], &p50, &p99)) {
			fprintf(stderr, "fsync test failed: %s\n", strerror(errno));
		} else {
			out("fsync_p50", "us", p50);
			out("fsync_p99", "us", p99);
		}
	}
	printf("\n  }, \"temp_after\": %ld\n}\n", hottest());
	return bad != 0;
}
