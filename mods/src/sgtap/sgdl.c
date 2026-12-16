/*
 * sgdl.c - Dynamic lift logic: the release starts at an adaptive speed and goes fast once
 * the layer has separated. Pure functions, no app memory: #included by sgtap.c before sgtilt.c (which does the tilt moves
 * and the gauge access) and unit-tested on the PC (sgdltest.c).
 *
 * Separation detector (one release), the same trigger as Dynamic Tilt Travel: DELTA = g(previous reading) - g(this reading), g = (raw - base) / k
 * (positive = the force falls; the first reading's previous = 0). A release shows: Delta positive (the pull builds), negative (the separation), positive again.
 *   ARMED = a Delta above DL_ARM_DEFAULT g per reading (dl_det.arm, set from the Dynamic Tilt Travel "Arming Delta") was seen.
 *   separation seen = ARMED, then the first Delta < 0 (dip), then the first Delta > 0 = TRIGGER: the speed switch happens then.
 *   no peel = after DL_NOPEEL_DEG of tilt the rule was never armed: the speed switch happens at once.
 *   The whole release is watched (also after the switch): PEAK = the most negative force (depth) of the layer is what the controller uses.
 *
 * Controller (per layer, from the peak of that layer's release; reset at every job start): start speed = base x f, clamped
 * to DL_MIN_DS .. base (base = the release stage-1 speed set in the Tilt card).
 *   mode raising: peak > LIMIT -> mode reducing, f x (1 - SLOWER); else f x (1 + FASTER) (f never above 1);
 *   mode reducing: peak < LOWER -> mode raising, f x (1 + FASTER); else f x (1 - SLOWER).
 */
#define DL_ARM_DEFAULT 10.0    /* g per reading: the Delta that arms the trigger (the Dynamic Tilt Travel Arming Delta overrides it) */
#define DL_NOPEEL_DEG  20.0
#define DL_MIN_DS      10.0    /* deg/s: lowest start speed */

struct dl_cfg {
    int on, limit, lower, slower, faster;     /* switch, g, g, %, % */
    int start;                                /* first layer (1-based) where it works; <= 1 = from the first layer */
};

struct dl_det {
    double base, k;           /* raw counts at the start of the release, counts per gram */
    double arm;               /* g per reading: the Delta that arms the trigger */
    double peak;              /* g, most negative reading so far (<= 0): the controller input */
    double prev;              /* the previous reading (g); at the start 0 */
    int armed, dip, sep, nopeel, n;
    double sep_deg;           /* tilt angle at the switch */
};

struct dl_ctl {
    double f;                 /* start speed factor, 0 < f <= 1 */
    int mode;                 /* 0 raising, 1 reducing */
};

/* the Delta trigger, one reading (shared by Dynamic lift and Dynamic Tilt Travel): g = force vs the start of the release; 1 = the trigger fires on this reading
 * (armed by a Delta above arm, then the first Delta < 0, then the first Delta > 0); *prev is updated every time */
static int delta_step(int *armed, int *dip, double *prev, double arm, double g)
{
    double delta = *prev - g;
    int fire = 0;
    *prev = g;
    if (!*armed) {
        if (delta > arm)
            *armed = 1;
    } else if (!*dip) {
        if (delta < 0)
            *dip = 1;
    } else if (delta > 0) {
        fire = 1;
    }
    return fire;
}

static void dl_det_start(struct dl_det *d, double base_raw, double k)
{
    memset(d, 0, sizeof *d);
    d->base = base_raw;
    d->k = k > 0 ? k : 100.33;
    d->arm = DL_ARM_DEFAULT;
}

/* one gauge reading while the tilt is at angle deg: 1 = switch to the fast speed now (once) */
static int dl_det_feed(struct dl_det *d, double raw, double deg)
{
    double g = (raw - d->base) / d->k;
    int fire = 0;
    if (d->n == 0 || g < d->peak)
        d->peak = g;
    d->n++;
    if (delta_step(&d->armed, &d->dip, &d->prev, d->arm, g) && !d->sep && !d->nopeel) {
        d->sep = 1;
        d->sep_deg = deg;
        fire = 1;
    }
    return fire;
}

/* the angle check without a reading: 1 = no peel, switch now (once) */
static int dl_det_angle(struct dl_det *d, double deg)
{
    if (!d->sep && !d->nopeel && deg >= DL_NOPEEL_DEG && !d->armed) {
        d->nopeel = 1;
        d->sep_deg = deg;
        return 1;
    }
    return 0;
}

static void dl_ctl_reset(struct dl_ctl *c)
{
    c->f = 1.0;
    c->mode = 0;
}

/* the start speed (deg/s) for a layer whose release stage-1 speed is base_ds */
static double dl_start_ds(const struct dl_ctl *c, double base_ds)
{
    double v = base_ds * c->f;
    if (v < DL_MIN_DS)
        v = DL_MIN_DS;
    if (v > base_ds)
        v = base_ds;
    return v;
}

/* after a release: peak_g = the peak of that release (g, positive number = size of the negative peak) */
static void dl_ctl_update(struct dl_ctl *c, const struct dl_cfg *cfg, double base_ds, double peak_g)
{
    double cur = dl_start_ds(c, base_ds);
    double dn = 1.0 - cfg->slower / 100.0, up = 1.0 + cfg->faster / 100.0;
    int reduce;
    c->f = base_ds > 0 ? cur / base_ds : 1.0;    /* keeps the clamps in f */
    if (c->mode == 0) {
        reduce = peak_g > cfg->limit;
        if (reduce)
            c->mode = 1;
    } else {
        reduce = peak_g >= cfg->lower;
        if (!reduce)
            c->mode = 0;
    }
    c->f *= reduce ? dn : up;
    if (c->f > 1.0)
        c->f = 1.0;
    if (c->f < 0.001)
        c->f = 0.001;
}

/* ---- Release cap (trigger replaced ): stop the release early once the layer has separated ----
 * Trigger (from the release traces): DELTA = g(previous reading) - g(this reading), g = (raw - base) / k (positive = the force falls). A release shows the
 * sequence Delta positive (the pull builds), negative (the separation: the force jumps back up), positive again (the recovery is over).
 *   ARMED   = a Delta above ARM g per reading was seen (cfg.minpeak, "Arming Delta"); smaller = no clear peel, nothing to wait for.
 *   DIP     = the first Delta < 0 after arming.
 *   TRIGGER = the first Delta > 0 after the dip: this reading's angle is the trigger angle.
 * STOP angle = max(minang, trigger angle + margin), limited to maxang          (a layer that triggers)
 *            = max(fixed, minang), once the tilt has reached fixed and the rule is not armed   (no clear peel: practically no separation force)
 *            = maxang while armed and not triggered (the pull never recovered), if maxang < 140; else none (the whole release as the app asked).
 * The depth of the peak (m / tm / am) is still tracked, for the dashboard only. cfg.recov and cfg.window are no longer used (kept in the file for compatibility).
 * Offline check: tools/analysis/reltrace_dl_delta.py, tests: sgdltest.c, replay of a trace: sgcaptest.c. */
struct cap_cfg {
    int on;
    double fixed, margin;     /* deg: the stop angle of a layer without a peak; the margin is added to the trigger angle */
    double minpeak;           /* g per reading: the Delta that arms the trigger ("Arming Delta"; was: smallest peak depth) */
    double recov;             /* not used any more (was: fraction of the peak depth the force must recover) */
    double window;            /* not used any more (was: ms the recovery must come within) */
    double minang;            /* deg: no early stop below this angle; default = fixed */
    double maxang;            /* deg: the stop is never later than this (a pending peak that never recovers stops here); >= 140 = no limit */
    int start;                /* first layer (1-based) where Dynamic Tilt Travel acts; before it the release runs whole */
};
#define CAP_CFG_DEFAULT {0, 20.0, 5.0, 10.0, 0.30, 300.0, 20.0, 140.0, 1}

struct cap_det {
    int n, trig;
    int armed, dip;           /* the Delta rule: a Delta above the arming value was seen / the negative Delta after it */
    double prev;              /* the previous reading (g); at the start the force before the release (0) */
    double m, tm, am;         /* peak (g, <= 0), its time (ms), its angle (deg): dashboard only */
    double trig_deg, trig_peak;
};

static void cap_det_start(struct cap_det *d)
{
    memset(d, 0, sizeof *d);
}

/* one reading: g = (raw - base) / k, t in ms (any origin), deg = the tilt angle; 1 = the trigger fires on this reading (once) */
static int cap_det_feed(struct cap_det *d, const struct cap_cfg *c, double g, double t_ms, double deg)
{
    int fire = delta_step(&d->armed, &d->dip, &d->prev, c->minpeak, g);
    if (d->n == 0 || g < d->m) {
        d->m = g;
        d->tm = t_ms;
        d->am = deg;
    }
    d->n++;
    if (d->trig || !fire)
        return 0;
    d->trig = 1;
    d->trig_deg = deg;
    d->trig_peak = -d->m;
    return 1;
}

/* the stop angle for a release that is at angle deg now: >= 0 = stop there (the caller adds a little lead when deg is already beyond it), -1 = go on */
static double cap_stop_deg(const struct cap_det *d, const struct cap_cfg *c, double deg)
{
    double s;
    if (d->trig) {
        s = d->trig_deg + c->margin;
        if (s < c->minang)
            s = c->minang;
        return c->maxang < 140.0 && s > c->maxang ? c->maxang : s;
    }
    if (deg >= c->fixed && !d->armed)
        return c->fixed > c->minang ? c->fixed : c->minang;
    if (c->maxang < 140.0 && deg >= c->maxang)      /* armed, the pull has not recovered (yet): the limit */
        return c->maxang;
    return -1;
}
