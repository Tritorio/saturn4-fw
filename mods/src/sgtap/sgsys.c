/*
 * sgsys.c - CPU, RAM and storage use for the page's Status card (step 8.18), #included by
 * sgtap.c after sgtilt.c. Writer thread only (sgweb_tick, every 0.5 s):
 *   CPU %  = busy share of all cores over the last 2 s (/proc/stat "cpu" line, idle + iowait
 *            = not busy), cores = "cpuN" lines, load = /proc/loadavg (1 min);
 *   RAM    = MemTotal and MemAvailable of /proc/meminfo (kB), every 2 s;
 *   storage = statfs of the print files, logs, machine data and the app volume, every 10 s.
 * live.json "sys":{cpu,cores,load,mt,ma,fs:[[name,used_kB,total_kB],..],ui:{..}}, "sys":null
 * before the first CPU sample. Read only, nothing in the app is touched.
 *
 * UI loop sleep (step 8.22): tools/patch_cpu.py (8.21) routes chitu's main loop (UI update +
 * lv_timer_handler, 0x188ac..0x188b4) through a stub at 0x2c14b4: movw r0, #us; bl usleep;
 * b 0x188ac. Our usleep below sees that call by its return address (U_RET) and sleeps the
 * dashboard's value instead: one value while printing (printer state 10), one when idle.
 * Nothing in the app is written; with libsgtap off the stub's own value applies. Only if the
 * stub's words are the patch's (else pass-through). Settings <csvdir>/UISLEEP "IDLE PRINT" (ms,
 * 5-500, default 50 200), command "uisleep IDLE PRINT"; live.json sys.ui {ok,idle,print,cur}.
 *
 * Gauge poll sleeps (docs/strain_gauge_40hz.txt): chitu's gauge reader sleeps 10 ms after
 * an incomplete read (call at 0x7e930, return 0x7e938) and after a complete reply (0x7ea1c, return
 * 0x7ea24). With the board at 40 Hz (24.6 ms conversions, answers only right after one) the cycle
 * misses every second conversion (20.3/s). The wrapper sleeps GP_US instead at those two calls only,
 * each only if its words (movw r0,#10000; bl usleep@plt) are the stock ones. Setting
 * <csvdir>/GPOLL = microseconds (0 = stock 10 ms, default 1000); kill switch file
 * /customer/mod/sggpoll_disable (read at start-up); live.json sys.gp {ok:bitmask 1|2,us,cur}.
 * The 0x80d58 poll-loop sleep stays at 10 ms.
 *
 * Peak hold (docs/strain_gauge_640hz.txt, needs the 640 Hz board file 1.1.8): right after a complete reply (return 0x7ea24) the
 * wrapper, still in the app's gauge thread, sends the board requests 01 04 (latch + min), 01 05 (max) and every 8th time 01 06 (count) with the
 * libc read / write (not seen by the tap), and attaches min / max / count to the newest reading (hist, release trace g_min / g_max / n).
 * OFF by default: a board that does not know the codes drops the request and delays the app's next reply. Setting <csvdir>/GPEAK "1" = on
 * (re-read every 10 s); kill switch /customer/mod/sggpeak_disable (start-up); 3 failed exchanges in a row switch it off until the next
 * power cycle. live.json sys.pk {on, ok, fail, off, n (last count), us (last exchange)}.
 *
 * Release trace (sgtilt.c rt_*): <csvdir>/RELTRACE "0" = off, kill switch /customer/mod/sgreltrace_disable; live.json sys.rt {on, rows written, rows dropped}.
 */
#include <sys/statfs.h>

#define GP_RET1    0x7e938u    /* after bl usleep at 0x7e934 (incomplete read) */
#define GP_RET2    0x7ea24u    /* after bl usleep at 0x7ea20 (complete reply) */
#define GP_MOVW    0xe3020710u /* movw r0, #10000 */
#define GP_DEF_US  1000

#define U_LOOP     0x188acu    /* main loop: bl 0xbd980; bl 0x145e8c (LVGL); b -> stub */
#define U_BACK     0x188b4u
#define U_STUB     0x2c14b4u   /* patch_cpu.py: movw r0, #us; bl usleep@plt; b U_LOOP */
#define U_PLT      0x18598u    /* usleep@plt */
#define U_RET      (U_STUB + 8)
#define U_MIN      5
#define U_MAX      500
#define U_DEF_IDLE 50          /* touch screen in use */
#define U_DEF_PRINT 200        /* nobody touches the screen during a print */

#include <poll.h>
#define PK_TMO_MS  30
#define PK_OFF_AFTER 40                                   /* consecutive failed exchanges before the peak hold switches itself off (diagnosis phase: was 3) */
static int gpk_set, gpk_dis, gpk_off;                      /* GPEAK setting, kill switch, switched off after failures */
static unsigned long gpk_ok, gpk_fail, gpk_ticks;
static unsigned gpk_lastn, gpk_us, gpk_consec;
/* diagnosis of a failed request: why[0] write failed, why[1] timeout, why[2] bad frame; t3 = control request with the STOCK code 3 after a failure (ok, fail) */
static unsigned long gpk_why[3], gpk_t3ok, gpk_t3fail;
static unsigned char gpk_rx[16];
static int gpk_rxn, gpk_lasterr, gpk_lastcode;
static unsigned gpk_lastwait;
static int (*real_usleep)(useconds_t);
static volatile int u_ok;              /* stub found: the wrapper may act */
static volatile unsigned u_cur_us;     /* what the UI loop sleeps now (0 = the stub's value) */
static volatile unsigned gp_ok;        /* bit 0 = site 1 checked, bit 1 = site 2 checked */
static volatile unsigned gp_cur;       /* sleep used at the gauge sites now (0 = stock) */
static int gp_us = GP_DEF_US;
static int u_idle = U_DEF_IDLE, u_print = U_DEF_PRINT, u_printing;

static const struct { const char *name, *path; } s_fs[] = {
    {"files", "/media/mmcblk0p3"}, {"logs", "/media/mmcblk0p2"},
    {"machine", "/media/mmcblk0p1"}, {"app", "/customer"},
};
#define S_NFS (int)(sizeof s_fs / sizeof s_fs[0])

static struct {
    int have, cores;
    double cpu, load;
    unsigned long long busy0, total0;
    unsigned long mt, ma;
    struct { int ok; unsigned long used, total; } fs[S_NFS];
} s_sys;

/* next unsigned number in p (advances p), 0 at the end */
static unsigned long long s_num(const char **p)
{
    unsigned long long v = 0;
    while (**p && (**p < '0' || **p > '9') && **p != '\n')
        (*p)++;
    while (**p >= '0' && **p <= '9')
        v = v * 10 + (unsigned)(*(*p)++ - '0');
    return v;
}

/* kB value of "Key:" in /proc/meminfo text, 0 = not found */
static unsigned long s_mem(const char *buf, const char *key)
{
    const char *p = strstr(buf, key);
    if (!p)
        return 0;
    p += strlen(key);
    return (unsigned long)s_num(&p);
}

/* the CPU use for the job log (sglog.c csv_row): 1 = value in *cpu */
static int sgsys_cpu(double *cpu)
{
    *cpu = s_sys.cpu;
    return s_sys.have;
}

static void s_cpu(void)
{
    char buf[512];
    const char *p = buf, *l;
    unsigned long long f[8], total = 0, busy;
    int cores = 0;
    if (read_small("/proc/stat", buf, sizeof buf) <= 0 || strncmp(buf, "cpu ", 4) != 0)
        return;
    for (int i = 0; i < 8; i++) {           /* user nice system idle iowait irq softirq steal */
        f[i] = s_num(&p);
        total += f[i];
    }
    busy = total - f[3] - f[4];
    for (l = strchr(buf, '\n'); l && strncmp(l + 1, "cpu", 3) == 0; l = strchr(l + 1, '\n'))
        cores++;
    if (s_sys.total0 && total > s_sys.total0) {
        s_sys.cpu = 100.0 * (double)(busy - s_sys.busy0) / (double)(total - s_sys.total0);
        s_sys.have = 1;
    }
    s_sys.busy0 = busy;
    s_sys.total0 = total;
    if (cores)
        s_sys.cores = cores;
    if (read_small("/proc/loadavg", buf, sizeof buf) > 0)
        s_sys.load = parse_k(buf);
    if (read_small("/proc/meminfo", buf, sizeof buf) > 0) {
        s_sys.mt = s_mem(buf, "MemTotal:");
        s_sys.ma = s_mem(buf, "MemAvailable:");
    }
}

static void s_disks(void)
{
    for (int i = 0; i < S_NFS; i++) {
        struct statfs st;
        s_sys.fs[i].ok = statfs(s_fs[i].path, &st) == 0 && st.f_blocks > 0;
        if (s_sys.fs[i].ok) {
            unsigned long kb = (unsigned long)st.f_bsize / 1024u;
            s_sys.fs[i].total = (unsigned long)st.f_blocks * kb;
            s_sys.fs[i].used = (unsigned long)(st.f_blocks - st.f_bfree) * kb;
        }
    }
}

/* ARM b / bl from a to t */
static uint32_t u_branch(uint32_t a, uint32_t t, int link)
{
    return (link ? 0xeb000000u : 0xea000000u) | (((t - (a + 8)) >> 2) & 0xffffffu);
}

static int u_valid(double i, double p)
{
    return i == (int)i && p == (int)p && i >= U_MIN && i <= U_MAX && p >= U_MIN && p <= U_MAX;
}

/* "IDLE PRINT" ms: 1 = parsed and valid */
static int u_parse(const char *c, int *i, int *p)
{
    double v[2];
    if (parse_nums(c, v, 2) != 2 || !u_valid(v[0], v[1]))
        return 0;
    *i = (int)v[0];
    *p = (int)v[1];
    return 1;
}

static void u_load(void)
{
    char path[160], buf[32];
    int i, p;
    snprintf(path, sizeof path, "%s/UISLEEP", sg_csvdir);
    if (read_small(path, buf, sizeof buf) > 0 && u_parse(buf, &i, &p)) {
        u_idle = i;
        u_print = p;
    }
}

/* set + save: 1 = ok, else res = the error */
static int u_apply(int i, int p, char *res, size_t len)
{
    char path[160], line[32];
    int n;
    if (!u_ok) {
        snprintf(res, len, "error: UI loop sleep not available (chitu without the CPU patch)");
        return 0;
    }
    u_idle = i;
    u_print = p;
    n = snprintf(line, sizeof line, "%d %d\n", i, p);
    snprintf(path, sizeof path, "%s/UISLEEP", sg_csvdir);
    if (!write_small(path, line, n)) {
        snprintf(res, len, "error: set, but saving %s failed", path);
        return 0;
    }
    return 1;
}

/* <csvdir>/GPOLL: microseconds, 0 = stock; anything else not a number 0..10000 is ignored */
static void gp_load(void)
{
    char path[160], buf[32];
    double v;
    snprintf(path, sizeof path, "%s/GPOLL", sg_csvdir);
    if (read_small(path, buf, sizeof buf) > 0 && parse_nums(buf, &v, 1) == 1 && v == (int)v &&
        v >= 0 && v <= 10000)
        gp_us = (int)v;
}

static void gpk_load(void)
{
    char path[160], buf[16];
    double v;
    snprintf(path, sizeof path, "%s/GPEAK", sg_csvdir);
    if (read_small(path, buf, sizeof buf) > 0 && parse_nums(buf, &v, 1) == 1)
        gpk_set = v != 0;
    else
        gpk_set = 0;
}

/* one request / reply with the board: 1 = ok (value in *v); failures are counted in gpk_why with the bytes received */
static int gpk_req(int fd, int code, int32_t *v, uint64_t t_end_us)
{
    unsigned char rq[4], rp[9];
    uint16_t c;
    int got = 0;
    uint64_t t_req = now_us();
    gpk_lastcode = code;
    rq[0] = 1;
    rq[1] = (unsigned char)code;
    c = crc_kermit(rq, 2);
    rq[2] = (unsigned char)(c & 0xff);
    rq[3] = (unsigned char)(c >> 8);
    if (real_write(fd, rq, 4) != 4) {
        gpk_why[0]++;
        gpk_lasterr = errno;
        return 0;
    }
    while (got < 9) {
        struct pollfd p = {fd, POLLIN, 0};
        uint64_t now = now_us();
        ssize_t r;
        if (now >= t_end_us || poll(&p, 1, (int)((t_end_us - now + 999) / 1000)) <= 0) {
            gpk_why[1]++;
            gpk_rxn = got;
            memcpy(gpk_rx, rp, (size_t)got);
            gpk_lastwait = (unsigned)(now_us() - t_req);
            return 0;
        }
        r = real_read(fd, rp + got, (size_t)(9 - got));
        if (r <= 0) {
            gpk_why[1]++;
            gpk_lasterr = errno;
            gpk_rxn = got;
            memcpy(gpk_rx, rp, (size_t)got);
            return 0;
        }
        got += (int)r;
    }
    c = crc_kermit(rp, 7);
    if (rp[0] != 1 || rp[1] != 3 || rp[2] != 4 || rp[7] != (c >> 8) || rp[8] != (c & 0xff)) {
        gpk_why[2]++;
        gpk_rxn = 9;
        memcpy(gpk_rx, rp, 9);
        return 0;
    }
    gpk_lastwait = (unsigned)(now_us() - t_req);
    *v = (int32_t)((uint32_t)rp[3] | (uint32_t)rp[4] << 8 | (uint32_t)rp[5] << 16 | (uint32_t)rp[6] << 24);
    return 1;
}

/* in the app's gauge thread, after a complete reply */
static void gpk_exchange(void)
{
    int32_t mn, mx, n = 0;
    int fd = gauge_fd, ok;
    uint64_t t0, tend;
    if (!gpk_set || gpk_dis || gpk_off || fd < 0 || !is_owner() || !real_read || !real_write)
        return;
    t0 = now_us();
    tend = t0 + 3u * PK_TMO_MS * 1000u;
    ok = gpk_req(fd, 4, &mn, t0 + PK_TMO_MS * 1000u) && gpk_req(fd, 5, &mx, t0 + 2u * PK_TMO_MS * 1000u);
    if (ok && gpk_ticks % 8 == 0)
        ok = gpk_req(fd, 6, &n, tend);
    gpk_ticks++;
    if (!ok) {
        gpk_fail++;
        if (gpk_fail <= 20) {                  /* control: does the board answer the STOCK request at all through this path? */
            int32_t v3;
            if (gpk_req(fd, 3, &v3, now_us() + PK_TMO_MS * 1000u))
                gpk_t3ok++;
            else
                gpk_t3fail++;
        }
        if (++gpk_consec >= PK_OFF_AFTER) {
            gpk_off = 1;
            gpk_active = 0;
        }
        return;
    }
    gpk_consec = 0;
    gpk_ok++;
    if (n)
        gpk_lastn = (unsigned)n;
    gpk_active = 1;
    sg_hist_attach_peak(mn, mx, n ? (unsigned)n : gpk_lastn);
    gpk_us = (unsigned)(now_us() - t0);
}

static void sgsys_ui_cmd(const char *c, char *res, size_t len)
{
    int i, p;
    if (!u_parse(c, &i, &p)) {
        snprintf(res, len, "error: bad uisleep command");
        return;
    }
    u_apply(i, p, res, len);
}

/* ---- thread log (after a total freeze with the CPU stuck at ~76 % for 3 minutes): every 5 s one line in <csvdir>/threads.log (fsync'd,
 * so a hard reset keeps it): uptime, system CPU %, load, running/total tasks, free RAM, job layer, the 4 busiest PROCESSES and the 5 busiest THREADS of the
 * app (CPU % of one core over the 5 s, state R run / S sleep / D disk wait) with the thread names (our threads: sg-writer, sg-wait, sg-tilt, sg-mx, sg-dsp).
 * Rotates at 300 KB (threads.log.old). Off with <csvdir>/THRLOG "0" or /customer/mod/sgthrlog_disable. Read only (/proc). */
#define THR_MAX 192
#define THR_FILE "threads.log"
static struct { int id; unsigned long long t; } thr_prev[2][THR_MAX];
static int thr_np[2];
static int thr_off;

/* /proc/.../stat: comm, state, utime + stime (clock ticks); 1 = ok */
static int thr_stat(const char *path, char *comm, char *state, unsigned long long *cpu)
{
    char buf[512];
    const char *a, *b, *p;
    unsigned long long v = 0, t[2] = {0, 0};
    int n;
    if (read_small(path, buf, sizeof buf) <= 0)
        return 0;
    a = strchr(buf, '(');
    b = strrchr(buf, ')');
    if (!a || !b || b < a)
        return 0;
    n = (int)(b - a - 1);
    if (n > 15)
        n = 15;
    memcpy(comm, a + 1, (size_t)n);
    comm[n] = 0;
    p = b + 1;
    while (*p == ' ')
        p++;
    *state = *p;
    p++;
    for (int i = 0; i < 12; i++) {          /* ppid pgrp session tty tpgid flags minflt cminflt majflt cmajflt utime stime */
        v = s_num(&p);
        if (i == 10)
            t[0] = v;
        if (i == 11)
            t[1] = v;
    }
    *cpu = t[0] + t[1];
    return 1;
}

struct thr_ent { int id; unsigned long long d; char comm[16], state; };

/* one table (0 = processes, 1 = the app's threads): sorted top entries of the CPU used since the last call */
static int thr_scan(int kind, const char *dir, struct thr_ent *top, int ntop)
{
    DIR *dp = opendir(dir);
    struct dirent *de;
    struct thr_ent e;
    int cnt = 0, nn = 0;
    unsigned long long cur_id[THR_MAX], cur_t[THR_MAX];
    if (!dp)
        return 0;
    while ((de = readdir(dp)) != NULL) {
        const char *nm = de->d_name, *q = nm;
        char path[64];
        unsigned long long cpu, prev = 0;
        int id = 0, found = 0;
        if (*q < '0' || *q > '9')
            continue;
        while (*q >= '0' && *q <= '9')
            id = id * 10 + (*q++ - '0');
        snprintf(path, sizeof path, "%s/%d/stat", dir, id);
        if (!thr_stat(path, e.comm, &e.state, &cpu))
            continue;
        for (int i = 0; i < thr_np[kind]; i++)
            if (thr_prev[kind][i].id == id) {
                prev = thr_prev[kind][i].t;
                found = 1;
                break;
            }
        e.id = id;
        e.d = found && cpu >= prev ? cpu - prev : 0;
        if (nn < THR_MAX) {
            cur_id[nn] = (unsigned long long)id;
            cur_t[nn] = cpu;
            nn++;
        }
        /* keep the ntop largest (insertion) */
        int k = cnt < ntop ? cnt++ : ntop;
        if (k == ntop && e.d <= top[ntop - 1].d)
            continue;
        if (k == ntop)
            k = ntop - 1;
        while (k > 0 && top[k - 1].d < e.d) {
            top[k] = top[k - 1];
            k--;
        }
        top[k] = e;
    }
    closedir(dp);
    for (int i = 0; i < nn; i++) {
        thr_prev[kind][i].id = (int)cur_id[i];
        thr_prev[kind][i].t = cur_t[i];
    }
    thr_np[kind] = nn;
    return cnt < ntop ? cnt : ntop;
}

static void thr_log(void)
{
    static int fd = -1;
    static long fsz;
    char path[200], line[900], lav[96] = "", up[48] = "";
    struct thr_ent P[4], T[5];
    int np, nt, n;
    double cpu = 0;
    if (thr_off || !in_chitu)
        return;
    np = thr_scan(0, "/proc", P, 4);
    nt = thr_scan(1, "/proc/self/task", T, 5);
    if (read_small("/proc/loadavg", lav, sizeof lav) > 0) {
        char *sp = lav;
        for (int i = 0; i < 3 && sp; i++)                  /* keep "l1 l5 l15 run/total" */
            sp = strchr(sp + 1, ' ');
        if (sp) {
            sp = strchr(sp + 1, ' ');
            if (sp)
                *sp = 0;
        }
    }
    if (read_small("/proc/uptime", up, sizeof up) > 0) {
        char *sp = strchr(up, ' ');
        if (sp)
            *sp = 0;
    }
    (void)sgsys_cpu(&cpu);
    n = snprintf(line, sizeof line, "%s up=%s cpu=%.0f load=%s ram_avail_MB=%lu layer=%d P:", "T", up, cpu, lav, s_sys.ma / 1024, s_active ? s_layer : -1);
    for (int i = 0; i < np && n < (int)sizeof line - 80; i++)
        n += snprintf(line + n, sizeof line - (size_t)n, " %d/%s/%c/%llu%%", P[i].id, P[i].comm, P[i].state, (P[i].d + 2) / 5);      /* ticks (1/100 s) in 5 s -> % of one core */
    n += snprintf(line + n, sizeof line - (size_t)n, " | THR:");
    for (int i = 0; i < nt && n < (int)sizeof line - 80; i++)
        n += snprintf(line + n, sizeof line - (size_t)n, " %d/%s/%c/%llu%%", T[i].id, T[i].comm, T[i].state, (T[i].d + 2) / 5);
    n += snprintf(line + n, sizeof line - (size_t)n, "\n");
    if (fd < 0 || fsz > 300000) {
        if (fd >= 0) {
            real_close(fd);
            snprintf(path, sizeof path, "%s/%s", sg_csvdir, THR_FILE);
            char old[220];
            snprintf(old, sizeof old, "%s.old", path);
            rename(path, old);
        }
        snprintf(path, sizeof path, "%s/%s", sg_csvdir, THR_FILE);
        fd = real_open(path, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
        fsz = 0;
        if (fd < 0)
            return;
    }
    if (real_write(fd, line, (size_t)n) == n) {
        fsz += n;
        fsync(fd);
    }
}

static void thr_load(void)
{
    char path[160], buf[16];
    double v;
    snprintf(path, sizeof path, "%s/THRLOG", sg_csvdir);
    thr_off = (read_small(path, buf, sizeof buf) > 0 && parse_nums(buf, &v, 1) == 1 && v == 0) || access("/customer/mod/sgthrlog_disable", F_OK) == 0;
}

static void sgsys_tick(void)
{
    static unsigned ticks;
    if (ticks == 0 && in_chitu && access("/customer/mod/sguisleep_disable", F_OK) != 0)
        u_ok = HW(U_BACK) == u_branch(U_BACK, U_STUB, 0) &&
               (HW(U_STUB) & 0xfff0f000u) == 0xe3000000u &&      /* movw r0, #imm */
               HW(U_STUB + 4) == u_branch(U_STUB + 4, U_PLT, 1) &&
               HW(U_STUB + 8) == u_branch(U_STUB + 8, U_LOOP, 0);
    if (ticks == 0 && in_chitu && access("/customer/mod/sggpoll_disable", F_OK) != 0) {
        gp_ok = (HW(GP_RET1 - 8) == GP_MOVW && HW(GP_RET1 - 4) == u_branch(GP_RET1 - 4, U_PLT, 1) ? 1u : 0u) |
                (HW(GP_RET2 - 8) == GP_MOVW && HW(GP_RET2 - 4) == u_branch(GP_RET2 - 4, U_PLT, 1) ? 2u : 0u);
    }
    if (ticks == 0 && in_chitu && access("/customer/mod/sgreltrace_disable", F_OK) == 0)
        rt_dis = 1;
    if (ticks == 0 && in_chitu && access("/customer/mod/sggpeak_disable", F_OK) == 0)
        gpk_dis = 1;
    if (ticks % 20 == 0) {
        thr_load();
        u_load();
        gp_load();
        rt_load();
        gpk_load();
    }
    gp_cur = gp_ok ? (unsigned)gp_us : 0;
    u_printing = h_ok ? HW(H_PSTATE) == 10 : s_active;
    u_cur_us = u_ok ? 1000u * (unsigned)(u_printing ? u_print : u_idle) : 0;
    sgspi_tick();
    sgdisp_tick();
    sgmx_tick();
    if (ticks % 4 == 0)
        s_cpu();
    if (ticks % 10 == 5)
        thr_log();
    if (ticks % 20 == 0)
        s_disks();
    ticks++;
}

static int sgsys_json(char *buf, size_t len)
{
    int n, first = 1;
    if (!s_sys.have)
        return snprintf(buf, len, ",\"sys\":null");
    n = snprintf(buf, len, ",\"sys\":{\"cpu\":%.1f,\"cores\":%d,\"load\":%.2f,\"mt\":%lu,\"ma\":%lu,\"fs\":[",
                 s_sys.cpu, s_sys.cores, s_sys.load, s_sys.mt, s_sys.ma);
    for (int i = 0; i < S_NFS && n < (int)len; i++) {
        if (!s_sys.fs[i].ok)
            continue;
        n += snprintf(buf + n, len - (size_t)n, "%s[\"%s\",%lu,%lu]", first ? "" : ",", s_fs[i].name,
                      s_sys.fs[i].used, s_sys.fs[i].total);
        first = 0;
    }
    if (n < (int)len)
        n += snprintf(buf + n, len - (size_t)n, "],\"ui\":{\"ok\":%d,\"idle\":%d,\"print\":%d,\"cur\":%u},\"gp\":{\"ok\":%u,\"us\":%d,\"cur\":%u},\"rt\":{\"on\":%d,\"rows\":%lu,\"drop\":%lu},\"pk\":{\"on\":%d,\"ok\":%lu,\"fail\":%lu,\"off\":%d,\"n\":%u,\"us\":%u,\"why\":[%lu,%lu,%lu],\"t3\":[%lu,%lu],\"rxn\":%d,\"err\":%d,\"code\":%d,\"wait\":%u,\"rx\":\"%02x%02x%02x%02x%02x%02x%02x%02x%02x\"}}",
                      u_ok, u_idle, u_print, u_cur_us / 1000u, gp_ok, gp_us, gp_cur, rt_on(), rt_rows, rt_drop,
                      gpk_set && !gpk_dis, gpk_ok, gpk_fail, gpk_off || gpk_dis, gpk_lastn, gpk_us,
                      gpk_why[0], gpk_why[1], gpk_why[2], gpk_t3ok, gpk_t3fail, gpk_rxn, gpk_lasterr, gpk_lastcode, gpk_lastwait,
                      gpk_rx[0], gpk_rx[1], gpk_rx[2], gpk_rx[3], gpk_rx[4], gpk_rx[5], gpk_rx[6], gpk_rx[7], gpk_rx[8]);
    return n;
}

/* chitu's usleep: the UI loop's call (return address in the stub) sleeps the set value */
int usleep(useconds_t us)
{
    if (!real_usleep)
        real_usleep = (int (*)(useconds_t))dlsym(RTLD_NEXT, "usleep");
    if (u_ok && u_cur_us && __builtin_return_address(0) == (void *)(uintptr_t)U_RET)
        us = u_cur_us;
    else if (gp_cur) {
        void *ra = __builtin_return_address(0);
        if ((ra == (void *)(uintptr_t)GP_RET1 && (gp_ok & 1u)) || (ra == (void *)(uintptr_t)GP_RET2 && (gp_ok & 2u)))
            us = gp_cur;
    }
    if (gpk_set && __builtin_return_address(0) == (void *)(uintptr_t)GP_RET2 && (gp_ok & 2u))
        gpk_exchange();                  /* peak hold: after the app's complete gauge reply */
    if (real_usleep)
        return real_usleep(us);
    struct timespec t = {(time_t)(us / 1000000u), (long)(us % 1000000u) * 1000};
    return nanosleep(&t, NULL);
}
