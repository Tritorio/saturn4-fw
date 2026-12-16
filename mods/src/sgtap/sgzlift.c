/*
 * sgzlift.c - Z single rise: the plate rises the whole layer step at once, together with the tilt return, at a real speed.
 * #included by sgtap.c after sgexpo.c; run from sgwait.c's 20 Hz wait thread (sgzl_step / sgzl_idle).
 *
 * Stock sequence per layer (V1.5.9, 0.2 mm layers, sync_mode 1): tilt up -> Z +lift_distance (0.05 mm, lifting = 2, with the tilt
 * return) -> rest_time_after_lift -> at the next layer start a SECOND Z move to that layer's drop_position (+0.15 mm), and the wait after retract starts
 * when it ends. Both Z moves run at the Z initial speed (0.05 mm/s): the speed argument of the app's axis move is below it (the layer-start move takes
 * it from the machine block, 0x39fa30+0xac = 0.000833; the lift takes P+0x238) so 0.05 mm took 1.0 s and 0.15 mm 3.0 s.
 *
 * The lift (0x7a804..0x7a838, sync_mode 1; 0x7a5c8 for sync_mode 0/2) commands axis 0 to the absolute position P+0x218 (lift_position) at speed
 * P+0x238 (lift_speed, mm/s) when the layer block (copied from P+0x260 to P+0x218 at the layer start, 0x7c0xx) is loaded. Writing them during the
 * layer's wait / exposure therefore changes that lift:
 *     P+0x218 = drop_position + layer step      (the next layer's drop_position, estimated as this layer's drop_position - the previous layer's)
 *     P+0x238 = Z lift speed (default 1 mm/s)
 * The move to the next layer's drop_position at the next layer start is then zero steps long (the same as a 0.05 mm layer print, where lift_distance = layer
 * thickness), or a short correction to the exact target if the estimate was wrong (the app always moves to the absolute drop_position: a wrong
 * estimate can only cost time). Not applied: bottom / transition layers, a layer without a known step, a block that is not "lift = drop + lift_distance"
 * with no second-axis values, a step not larger than lift_distance (nothing to merge) or above 0.6 mm.
 * Settings: <csvdir>/ZLIFT "ON SPEED" (default 1 1.0; command "zlift on|off", "zlift speed X" 0.05-5 mm/s, "zlift ON SPEED"). Kill switch
 * /customer/mod/sgzl_disable. Data: live.json "zl". The app's execute: log line is printed at the layer start, before the write: the change shows in the
 * axis_move lines (target = next drop_position, speed = the Z lift speed) and in the lift time.
 */
#define ZL_LIFTP   0x218
#define ZL_LIFTP2  0x21c
#define ZL_DROPP   0x220
#define ZL_LDIST   0x228
#define ZL_LSPD    0x238
#define ZL_LSPD2   0x23c
#define ZL_FILE    "ZLIFT"
#define ZL_SPD_MIN 0.05
#define ZL_SPD_MAX 5.0

static const struct { uint32_t a, w; } zl_sig[] = {
    {0x7a804, 0xedd47a8f}, {0x7a808, 0xed940a86}, {0x7a810, 0xedd40a8e}, {0x7a830, 0xe3a01000}, {0x7a838, 0xebff6377},
    {0x7c13c, 0xedd60a2b}, {0x7c15c, 0xed940a88}, {0x7c160, 0xebff5d2d},
};

static int zl_ok;
static volatile int zl_on = 1;
static volatile double zl_speed = 1.0;
static struct {
    int cur_layer, done_layer;       /* the layer being tracked / the layer the write was made (or decided) for */
    int prev_layer;
    float cur_drop, prev_drop;
    int n_ok, n_skip, last_layer;    /* layers changed / not changed (job), the last changed layer */
    float last_step, last_lift;      /* its step and the lift_position written (mm) */
    int why;                         /* reason of the last skip: 1 bottom 2 no step 3 block 4 step<=lift 5 step>max 6 off */
    int idle_n;
} zl = {.cur_layer = -1, .done_layer = -1, .prev_layer = -1, .last_layer = -1};

static void zl_save(void)
{
    char path[160], line[64];
    int n = snprintf(line, sizeof line, "%d %g\n", zl_on, zl_speed);
    snprintf(path, sizeof path, "%s/%s", sg_csvdir, ZL_FILE);
    write_small(path, line, n);
}

static void zl_reset_job(void)
{
    zl.cur_layer = zl.done_layer = zl.prev_layer = zl.last_layer = -1;
    zl.n_ok = zl.n_skip = zl.why = 0;
    zl.last_step = zl.last_lift = 0;
}

/* the wait thread, every 50 ms while a job runs */
static void sgzl_step(uintptr_t P, uint64_t now_ms)
{
    int layer, st, flag;
    (void)now_ms;
    if (!zl_ok)
        return;
    zl.idle_n = 0;
    layer = HI(P + W_LAYER);
    if (zl.cur_layer > 1 && layer < zl.cur_layer - 1)        /* a new job without P going to 0 */
        zl_reset_job();
    st = HB(P + W_STATE);
    flag = HB(P + E_FLAG);
    if (!(st == 2 || flag == 1))                              /* the layer's block is loaded for sure from the wait after the retract on */
        return;
    if (layer != zl.cur_layer) {                              /* first sight of this layer */
        zl.prev_layer = zl.cur_layer;
        zl.prev_drop = zl.cur_drop;
        zl.cur_layer = layer;
        zl.cur_drop = HF(P + ZL_DROPP);
    }
    if (zl.done_layer == layer)
        return;
    zl.done_layer = layer;
    {
        float drop = zl.cur_drop, lift = HF(P + ZL_LIFTP), ld = HF(P + ZL_LDIST), step = 0;
        uint32_t bot = HW(P + E_BOT), tr = *(volatile uint16_t *)(uintptr_t)(P + E_TRANS);
        int why = 0;
        if (!zl_on)
            why = 6;
        else if ((uint32_t)layer < bot + tr)
            why = 1;
        else if (zl.prev_layer != layer - 1 || !(zl.prev_drop > 0 || zl.prev_drop <= 0))
            why = 2;
        else {
            step = drop - zl.prev_drop;
            if (!(step > 0.004))
                why = 2;
            else if (HF(P + ZL_LIFTP2) != 0.0f || HF(P + ZL_LSPD2) != 0.0f || !(ld > 0) || lift < drop || lift - (drop + ld) > 0.005f ||
                     lift - (drop + ld) < -0.005f)
                why = 3;
            else if (!(step > ld + 0.002f))
                why = 4;
            else if (step > 0.6f)
                why = 5;
        }
        if (why) {
            zl.n_skip++;
            zl.why = why;
            return;
        }
        HF(P + ZL_LIFTP) = drop + step;                       /* aligned float stores; the app reads them when the exposure is over */
        HF(P + ZL_LSPD) = (float)zl_speed;
        zl.n_ok++;
        zl.last_layer = layer;
        zl.last_step = step;
        zl.last_lift = drop + step;
    }
}

/* every 50 ms from the wait thread while P is 0 */
static void sgzl_idle(uint64_t now_ms)
{
    (void)now_ms;
    if (!zl_ok)
        return;
    if (++zl.idle_n == 60)                                    /* 3 s without a print job */
        zl_reset_job();
}

static void sgzl_init(void)
{
    char path[160], buf[64];
    double v[2];
    if (!w_ok || access("/customer/mod/sgzl_disable", F_OK) == 0)
        return;
    for (unsigned i = 0; i < sizeof zl_sig / sizeof zl_sig[0]; i++)
        if (HW(zl_sig[i].a) != zl_sig[i].w)
            return;
    snprintf(path, sizeof path, "%s/%s", sg_csvdir, ZL_FILE);
    if (read_small(path, buf, sizeof buf) > 0 && parse_nums(buf, v, 2) == 2 && v[1] >= ZL_SPD_MIN && v[1] <= ZL_SPD_MAX) {
        zl_on = v[0] != 0;
        zl_speed = v[1];
    }
    zl_ok = 1;
}

/* "zlift on" | "zlift off" | "zlift speed X" | "zlift ON SPEED" (speed 0.05-5 mm/s); takes effect from the next layer, saved */
static void sgzl_cmd(const char *c, char *res, size_t len)
{
    double v[2];
    int on = zl_on;
    double sp = zl_speed;
    if (!zl_ok) {
        snprintf(res, len, "error: Z single rise not available (unknown app version, disabled, or the library is not loaded yet)");
        return;
    }
    while (*c == ' ')
        c++;
    if (strncmp(c, "on", 2) == 0 && (c[2] == 0 || c[2] == '\n' || c[2] == '\r')) {
        on = 1;
    } else if (strncmp(c, "off", 3) == 0) {
        on = 0;
    } else if (strncmp(c, "speed ", 6) == 0) {
        if (parse_nums(c + 6, v, 1) != 1) {
            snprintf(res, len, "error: bad zlift command");
            return;
        }
        sp = v[0];
    } else if (parse_nums(c, v, 2) == 2) {
        on = v[0] != 0;
        sp = v[1];
    } else {
        snprintf(res, len, "error: bad zlift command");
        return;
    }
    if (!(sp >= ZL_SPD_MIN && sp <= ZL_SPD_MAX)) {
        snprintf(res, len, "error: Z lift speed out of range (0.05-5 mm/s)");
        return;
    }
    zl_on = on;
    zl_speed = sp;
    zl_save();
}

static int sgzl_json(char *buf, size_t len)
{
    if (!zl_ok)
        return snprintf(buf, len, ",\"zl\":null");
    return snprintf(buf, len, ",\"zl\":{\"on\":%d,\"spd\":%g,\"n\":%d,\"skip\":%d,\"why\":%d,\"layer\":%d,\"step\":%.3f,\"lift\":%.3f}", zl_on, zl_speed,
                    zl.n_ok, zl.n_skip, zl.why, zl.last_layer, zl.last_step, zl.last_lift);
}
