/*
 * sgztest.c - "Z step test": the gauge at rest (baseline), then small plate moves with the same speed and acceleration as the Z single rise
 * of the print cycle (speed = the ZLIFT speed, 1 mm/s; the acceleration is the machine's Z acceleration, I5 A0 D = 7 mm/s^2: the app's own axis move uses it),
 * while EVERY gauge reading is logged. #included by sgtap.c after sgwtest.c; runs in the 20 Hz wait thread (sgztest_poll, called next to sgwtest_poll).
 * Command "ztest start [BASE_S [HOLD_S]]" (BASE_S still before the first move, default 60; HOLD_S still after each move, default 12) / "ztest stop".
 * Sequence (offsets from the start position z0): +0.1, 0, +0.1, 0, +0.2, 0, +0.2, 0 mm (each move is followed by HOLD_S still); when the plate is within 0.5 mm of
 * its upper limit the offsets are mirrored (-0.1, 0, ...: down first, then the rise back to z0). Idle printer only (no job, Z homed, guard armed, no other plate or tilt test running). A print start, the guard tripping or a
 * move that does not arrive stops it: Z_STOP and a move back to z0. Log: <csvdir>/ztest/ztest_<YYYYmmdd_HHMMSS>.csv:
 * kind (r = reading, e = event), t_s (since the start), raw, mn, mx, cnt (board peak hold, 0 = none), phase (base, up, down, hold), step (0 = baseline), z_mm, note.
 * Kill switch /customer/mod/sgztest_disable. Result of the last command: live.json cmd.res; the file name is in the res of "ztest start".
 */
#define ZT_DIR "ztest"
#define ZT_N   8
enum { ZT_OFF = 0, ZT_BASE, ZT_MOVE, ZT_HOLD };
static const double zt_dz[ZT_N] = {0.1, 0, 0.1, 0, 0.2, 0, 0.2, 0};
static pthread_mutex_t zt_lock = PTHREAD_MUTEX_INITIALIZER;
static struct { int start, stop; double base, hold; } zt_req;
static int zt_ph, zt_fd = -1, zt_step;
static uint64_t zt_t0, zt_tph, zt_mv_end, zt_mv_dead;
static double zt_dir = 1, zt_z0, zt_base, zt_hold, zt_spd, zt_tgt;
static unsigned zt_hpos, zt_trig0;
static const char *zt_phase = "base";

static void zt_put(const char *s)
{
    size_t n = strlen(s);
    if (zt_fd >= 0 && write(zt_fd, s, n) < 0) {
        real_close(zt_fd);
        zt_fd = -1;
    }
}

static void zt_event(const char *note)
{
    char l[200];
    int ok;
    double z = wt_zpos(&ok);
    snprintf(l, sizeof l, "e,%.3f,,,,,%s,%d,%.4f,%s\n", (double)(now_us() - zt_t0) / 1e6, zt_phase, zt_step, z, note);
    zt_put(l);
}

static void zt_readings(void)
{
    int32_t raw[8], mn[8], mx[8];
    uint64_t ts[8];
    uint16_t cnt[8];
    char l[200];
    int ok, n;
    double z = wt_zpos(&ok);
    while ((n = sg_hist_since_ts(&zt_hpos, raw, ts, 8, mn, mx, cnt)) > 0)
        for (int i = 0; i < n; i++) {
            snprintf(l, sizeof l, "r,%.4f,%d,%d,%d,%u,%s,%d,%.4f,\n", (double)((int64_t)ts[i] - (int64_t)zt_t0) / 1e6, (int)raw[i], (int)mn[i], (int)mx[i],
                     (unsigned)cnt[i], zt_phase, zt_step, z);
            zt_put(l);
        }
}

static void zt_finish(const char *why)
{
    zt_event(why);
    if (zt_fd >= 0) {
        fsync(zt_fd);
        real_close(zt_fd);
        zt_fd = -1;
    }
    zt_ph = ZT_OFF;
}

static void zt_goto(double tgt)
{
    void (*mv)(int, int, float, float) = (void (*)(int, int, float, float))(uintptr_t)Z_MOVE;
    int ok;
    double z = wt_zpos(&ok), dist = z > tgt ? z - tgt : tgt - z;
    char note[80];
    zt_tgt = tgt;
    zt_phase = tgt > z ? "up" : "down";
    zt_ph = ZT_MOVE;
    zt_tph = now_us();
    zt_mv_end = zt_tph + (uint64_t)((dist / zt_spd + 1.0) * 1e6);
    zt_mv_dead = zt_mv_end + 6000000u;
    snprintf(note, sizeof note, "move to %.3f at %.2f mm/s", tgt, zt_spd);
    zt_event(note);
    mv(0, 0, (float)tgt, (float)zt_spd);
}

static void zt_abort(const char *why)
{
    struct timespec ts = {0, 300000000};
    char note[120];
    ((void (*)(int))(uintptr_t)Z_STOP)(0);
    nanosleep(&ts, NULL);
    snprintf(note, sizeof note, "abort: %s, back to z0", why);
    zt_event(note);
    if (!(HW(H_PSTATE) == 10 || s_active))
        ((void (*)(int, int, float, float))(uintptr_t)Z_MOVE)(0, 0, (float)zt_z0, (float)zt_spd);
    zt_finish("end");
}

static const char *zt_why(double *z0)
{
    double d;
    uint32_t p;
    const char *w;
    if (!h_ok || !w_ok || !in_chitu || access("/customer/mod/sgztest_disable", F_OK) == 0)
        return "not available";
    if (zt_ph != ZT_OFF)
        return "a Z step test is already running";
    if (wt_ph != WT_OFF || mix_ph || z_st)
        return "another plate test is running";
    if (xm_busy && now_us() < xm_until)
        return "the tilt is moving";
    if ((w = z_why_not(1, z0)))
        return w;
    if (!(p = z_axis(&d)) || *z0 - 0.5 < 0)
        return "Z position unknown";
    return NULL;
}

static void zt_start(double base, double hold)
{
    struct timespec rt;
    struct tm tm;
    char ts[40], path[200];
    double z0;
    if (zt_why(&z0))
        return;
    clock_gettime(CLOCK_REALTIME, &rt);
    gmtime_r(&rt.tv_sec, &tm);
    if (tm.tm_year + 1900 >= 2020)
        strftime(ts, sizeof ts, "%Y%m%d_%H%M%S", &tm);
    else
        snprintf(ts, sizeof ts, "boot%llu", (unsigned long long)(now_us() / 1000000u));
    snprintf(path, sizeof path, "%s/%s", sg_csvdir, ZT_DIR);
    mkdir(sg_csvdir, 0755);
    mkdir(path, 0755);
    snprintf(path, sizeof path, "%s/%s/ztest_%s.csv", sg_csvdir, ZT_DIR, ts);
    zt_fd = real_open(path, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (zt_fd < 0)
        return;
    zt_put("kind,t_s,raw,mn,mx,cnt,phase,step,z_mm,note\n");
    zt_z0 = z0;
    {   /* no room to rise (the plate is parked at its upper limit): the pattern is mirrored, down first, then the RISE back (the rises are what is analysed) */
        double dd;
        uint32_t p = z_axis(&dd);
        zt_dir = p && z0 + 0.5 > HI(p + 0x3c) * dd ? -1 : 1;
    }
    zt_base = base;
    zt_hold = hold;
    zt_spd = zl_speed;
    zt_step = 0;
    zt_phase = "base";
    zt_trig0 = lg_z_trig;
    zt_t0 = now_us();
    zt_hpos = sg_hist_pos();
    zt_tph = zt_t0;
    zt_ph = ZT_BASE;
    zt_event("start (baseline, plate still)");
}

static void sgztest_poll(void)
{
    int start, stop, ok;
    double b, h, z;
    uint64_t now;
    if (!w_ok || !h_ok)
        return;
    pthread_mutex_lock(&zt_lock);
    start = zt_req.start; stop = zt_req.stop; b = zt_req.base; h = zt_req.hold;
    zt_req.start = zt_req.stop = 0;
    pthread_mutex_unlock(&zt_lock);
    if (stop && zt_ph != ZT_OFF)
        zt_abort("stopped");
    if (start && zt_ph == ZT_OFF)
        zt_start(b, h);
    if (zt_ph == ZT_OFF)
        return;
    zt_readings();
    if (HW(H_PSTATE) == 10 || s_active) {
        zt_abort("a print job started");
        return;
    }
    if (lg_z_trig != zt_trig0) {
        zt_abort("the foreign matter guard tripped");
        return;
    }
    now = now_us();
    if (zt_ph == ZT_MOVE) {
        if (now >= zt_mv_end) {
            z = wt_zpos(&ok);
            if (ok && z > zt_tgt - 0.02 && z < zt_tgt + 0.02) {
                zt_phase = "hold";
                zt_ph = ZT_HOLD;
                zt_tph = now;
                zt_event("arrived");
            } else if (now > zt_mv_dead) {
                zt_abort("the move did not reach its target");
            }
        }
        return;
    }
    if (now - zt_tph < (uint64_t)((zt_ph == ZT_BASE ? zt_base : zt_hold) * 1e6))
        return;
    if (zt_step >= ZT_N)
        zt_finish("done");
    else
        zt_goto(zt_z0 + zt_dir * zt_dz[zt_step++]);
}

/* "start [BASE_S [HOLD_S]]" | "stop" (command thread) */
static void sgztest_cmd(const char *c, char *res, size_t len)
{
    double v[2] = {60, 12}, z0;
    const char *why;
    int n;
    pthread_mutex_lock(&zt_lock);
    if (strncmp(c, "stop", 4) == 0) {
        zt_req.stop = 1;
    } else if (strncmp(c, "start", 5) == 0) {
        n = c[5] ? parse_nums(c + 6, v, 2) : 0;
        if (n > 2 || v[0] < 5 || v[0] > 600 || v[1] < 3 || v[1] > 120) {
            snprintf(res, len, "error: ztest start [BASE_S(5-600) [HOLD_S(3-120)]]");
        } else if (zt_req.start) {
            snprintf(res, len, "error: already requested");
        } else if ((why = zt_why(&z0))) {
            snprintf(res, len, "error: %s", why);
        } else {
            zt_req.start = 1;
            zt_req.base = v[0];
            zt_req.hold = v[1];
            snprintf(res, len, "ok: Z step test from z0 %.3f mm, baseline %.0f s, hold %.0f s", z0, v[0], v[1]);
        }
    } else {
        snprintf(res, len, "error: bad ztest command");
    }
    pthread_mutex_unlock(&zt_lock);
}
