/* host test of sgdl.c: gcc -o /tmp/sgdltest sgdltest.c && /tmp/sgdltest */
#include <stdio.h>
#include <string.h>
#include <math.h>
#include "sgdl.c"
static int fails;
#define CHECK(c, ...) do { if (!(c)) { printf("FAIL line %d: ", __LINE__); printf(__VA_ARGS__); printf("\n"); fails++; } } while (0)
int main(void)
{
    struct dl_det d;
    /* 1: a peel: the pull builds to -1800 g (Delta > 10: armed), the force jumps back up (Delta < 0: dip), then falls again a little (Delta > 0: trigger) */
    double g1[] = {0, 3, -50, -400, -1500, -1800, -1200, -600, -650, -300};
    int fired = -1;
    dl_det_start(&d, 1000000, 100.0);
    for (int i = 0; i < 10; i++)
        if (dl_det_feed(&d, 1000000 + g1[i] * 100.0, 10.0 + 5 * i) && fired < 0)
            fired = i;
    CHECK(fired == 8, "fired at %d (want 8)", fired);
    CHECK(fabs(d.peak + 1800) < 0.5, "peak %.1f", d.peak);
    CHECK(d.sep && !d.nopeel && fabs(d.sep_deg - 50.0) < 1e-9, "sep %d nopeel %d at %.1f", d.sep, d.nopeel, d.sep_deg);
    CHECK(!dl_det_angle(&d, 30), "no-peel after a separation");
    CHECK(!dl_det_feed(&d, 1000000 - 200 * 100.0, 60), "fires only once");
    /* 2: Delta never above the arming value (small steps): not armed, no trigger, the angle rule fires at 20 deg */
    double g2[] = {0, -9, -18, -27, -9, -5, -14};
    fired = -1;
    dl_det_start(&d, 5000, 100.0);
    for (int i = 0; i < 7; i++)
        if (dl_det_feed(&d, 5000 + g2[i] * 100.0, 5.0 + 2 * i) && fired < 0)
            fired = i;
    CHECK(fired < 0 && !d.armed, "small steps must not arm (fired %d armed %d)", fired, d.armed);
    CHECK(dl_det_angle(&d, 20.0), "no-peel at 20 when not armed");
    /* 3: armed but no trigger yet at 20 deg: keep waiting (no no-peel switch); the first reading after the arming is a dip, the next rise triggers */
    dl_det_start(&d, 0, 100.0);
    dl_det_feed(&d, -5000, 5);         /* -50 g: Delta 50: armed */
    CHECK(d.armed && !d.sep, "armed");
    CHECK(!dl_det_angle(&d, 25.0), "armed: no no-peel switch");
    CHECK(!dl_det_feed(&d, -5100, 26), "Delta +1 right after the arming is no dip");
    CHECK(!dl_det_feed(&d, -4000, 27), "dip");
    CHECK(dl_det_feed(&d, -4500, 28), "trigger on the first positive Delta after the dip");
    /* 4: the arming value: Delta 9.9 does not arm, 10.1 does; the first reading is measured from 0 */
    dl_det_start(&d, 0, 100.0);
    dl_det_feed(&d, -990, 5);
    CHECK(!d.armed, "9.9 g must not arm");
    dl_det_start(&d, 0, 100.0);
    dl_det_feed(&d, -1010, 5);
    CHECK(d.armed, "10.1 g arms");
    dl_det_start(&d, 0, 100.0);
    d.arm = 30;
    dl_det_feed(&d, -2000, 5);
    CHECK(!d.armed, "arm 30: Delta 20 does not arm");
    /* 5: the controller, a reference sequence (set 36, min 10, limit 2000, lower 1500, 20 %, 5 %) */
    struct dl_cfg cfg = {1, 2000, 1500, 20, 5};
    struct dl_ctl c;
    double peaks[] = {1100, 1350, 1620, 1900, 2250, 2100, 1780, 1450, 1380, 1520, 1750, 1950, 2080, 1700};
    double want[] = {36, 36, 36, 36, 36, 28.8, 23.0, 18.4, 19.3, 20.3, 21.3, 22.4, 23.5, 18.8};
    dl_ctl_reset(&c);
    for (int i = 0; i < 14; i++) {
        double s = dl_start_ds(&c, 36.0);
        CHECK(fabs(s - want[i]) < 0.06, "layer %d speed %.2f want %.1f", i + 1, s, want[i]);
        dl_ctl_update(&c, &cfg, 36.0, peaks[i]);
    }
    CHECK(fabs(dl_start_ds(&c, 36.0) - 15.0) < 0.06, "next speed %.2f want 15.0", dl_start_ds(&c, 36.0));
    /* 6: the lower clamp: never under 10 deg/s, and a recovery starts from the clamp */
    dl_ctl_reset(&c);
    for (int i = 0; i < 30; i++)
        dl_ctl_update(&c, &cfg, 36.0, 3000);
    CHECK(fabs(dl_start_ds(&c, 36.0) - 10.0) < 1e-9, "clamp %.3f", dl_start_ds(&c, 36.0));
    dl_ctl_update(&c, &cfg, 36.0, 500);       /* below the lower level: raise from the clamp */
    CHECK(fabs(dl_start_ds(&c, 36.0) - 10.5) < 0.01, "after clamp %.3f", dl_start_ds(&c, 36.0));
    /* 7: a base lower than 10 is used as it is */
    dl_ctl_reset(&c);
    CHECK(fabs(dl_start_ds(&c, 8.0) - 8.0) < 1e-9, "base 8");
    dl_ctl_update(&c, &cfg, 8.0, 3000);
    CHECK(fabs(dl_start_ds(&c, 8.0) - 8.0) < 1e-9, "base 8 stays");
    /* ---- release cap (cap_det_*, the Delta rule): synthetic cases; g = force vs the start of the release, Delta = previous g - g ---- */
    {
        struct cap_cfg cc = CAP_CFG_DEFAULT;        /* fixed 20, margin 5, arming Delta 10, minang 20, maxang 140 */
        struct cap_det cd;
        int fire = -1;
        /* a: Delta 20, 40, 40 (armed), -10 (dip), -5, +1 (trigger at index 5, deg 11): stop = max(20, 11 + 5) = 20 */
        double ga[] = {-20, -60, -100, -90, -85, -86}, da[] = {1, 3, 5, 7, 9, 11};
        cap_det_start(&cd);
        for (int i = 0; i < 6; i++)
            if (cap_det_feed(&cd, &cc, ga[i], i * 20.0, da[i]) && fire < 0)
                fire = i;
        CHECK(fire == 5, "cap a fired at %d (want 5)", fire);
        CHECK(fabs(cap_stop_deg(&cd, &cc, 12) - 20.0) < 1e-9, "cap a stop %.1f (want 20: max(minang, 11+5))", cap_stop_deg(&cd, &cc, 12));
        CHECK(!cap_det_feed(&cd, &cc, -80, 140, 13), "cap a: fires only once");
        /* b: late trigger at deg 23: stop = 28 */
        cap_det_start(&cd);
        cap_det_feed(&cd, &cc, -200, 0, 12);        /* Delta 200: armed */
        cap_det_feed(&cd, &cc, -150, 20, 18);       /* -50: dip */
        CHECK(cap_det_feed(&cd, &cc, -160, 40, 23), "cap b trigger");
        CHECK(fabs(cap_stop_deg(&cd, &cc, 24) - 28.0) < 1e-9, "cap b stop %.1f (want 28)", cap_stop_deg(&cd, &cc, 24));
        /* c: the pull builds and never recovers (Delta always positive): armed, no trigger; go on, a max angle stops it */
        cap_det_start(&cd);
        cap_det_feed(&cd, &cc, -80, 0, 8);
        cap_det_feed(&cd, &cc, -150, 20, 15);
        cap_det_feed(&cd, &cc, -200, 40, 25);
        CHECK(cd.armed && !cd.trig, "cap c: armed, no trigger");
        CHECK(cap_stop_deg(&cd, &cc, 25) < 0, "cap c: pending, go on (%.1f)", cap_stop_deg(&cd, &cc, 25));
        { struct cap_cfg c3 = cc; c3.maxang = 30;       /* max angle 30: a pending release stops there, a trigger is limited to it */
          CHECK(cap_stop_deg(&cd, &c3, 25) < 0, "cap c3: below the max angle go on");
          CHECK(fabs(cap_stop_deg(&cd, &c3, 30.2) - 30.0) < 1e-9, "cap c3: pending stops at the max angle (%.1f)", cap_stop_deg(&cd, &c3, 30.2));
          cap_det_start(&cd);
          cap_det_feed(&cd, &c3, -80, 0, 8);
          cap_det_feed(&cd, &c3, -40, 20, 12);
          cap_det_feed(&cd, &c3, -50, 40, 14);
          CHECK(cd.trig && fabs(cap_stop_deg(&cd, &c3, 15) - 20.0) < 1e-9, "cap c3: early trigger, minang");
          cap_det_start(&cd);
          cap_det_feed(&cd, &c3, -80, 0, 8);
          cap_det_feed(&cd, &c3, -40, 20, 12);
          cap_det_feed(&cd, &c3, -50, 40, 28);
          CHECK(cd.trig && fabs(cap_stop_deg(&cd, &c3, 29) - 30.0) < 1e-9, "cap c3: late trigger 28 + 5 limited to the max angle (%.1f)", cap_stop_deg(&cd, &c3, 29)); }
        /* d: small peak (Delta never above 10): not armed, the fixed angle once the tilt has reached it */
        cap_det_start(&cd);
        cap_det_feed(&cd, &cc, -6, 0, 5);
        cap_det_feed(&cd, &cc, -12, 20, 9);
        cap_det_feed(&cd, &cc, -9, 40, 12);
        CHECK(!cd.armed && !cd.trig, "cap d: not armed");
        CHECK(cap_stop_deg(&cd, &cc, 12) < 0, "cap d: before the fixed angle go on");
        CHECK(fabs(cap_stop_deg(&cd, &cc, 20.5) - 20.0) < 1e-9, "cap d: fixed angle");
        /* e: no reading at all (gauge gone): at the fixed angle stop */
        cap_det_start(&cd);
        CHECK(fabs(cap_stop_deg(&cd, &cc, 21) - 20.0) < 1e-9, "cap e: no readings, fixed angle");
        /* f: the first Delta is measured from the force before the release (0): -30 = Delta 30 arms at once */
        cap_det_start(&cd);
        cap_det_feed(&cd, &cc, -30, 0, 2);
        CHECK(cd.armed, "cap f: first reading arms (Delta 30 from the start value 0)");
        /* g: floors: fixed 30, minang 15, margin 5: trigger at 12 deg stops at 17; at 8 deg at 15; a small peak stops at 30; floor above fixed wins */
        {
            struct cap_cfg c2 = CAP_CFG_DEFAULT;
            c2.fixed = 30;
            c2.minang = 15;
            cap_det_start(&cd);
            cap_det_feed(&cd, &c2, -80, 0, 4);
            cap_det_feed(&cd, &c2, -40, 20, 10);
            cap_det_feed(&cd, &c2, -45, 40, 12);
            CHECK(cd.trig && fabs(cap_stop_deg(&cd, &c2, 13) - 17.0) < 1e-9, "cap g: trigger at 12 + 5 = 17 (%.1f)", cap_stop_deg(&cd, &c2, 13));
            cap_det_start(&cd);
            cap_det_feed(&cd, &c2, -80, 0, 4);
            cap_det_feed(&cd, &c2, -40, 20, 6);
            cap_det_feed(&cd, &c2, -45, 40, 8);
            CHECK(cd.trig && fabs(cap_stop_deg(&cd, &c2, 9) - 15.0) < 1e-9, "cap g: trigger at 8 + 5 = 13 -> the floor 15 (%.1f)", cap_stop_deg(&cd, &c2, 9));
            cap_det_start(&cd);
            cap_det_feed(&cd, &c2, -8, 0, 4);
            CHECK(cap_stop_deg(&cd, &c2, 20) < 0 && fabs(cap_stop_deg(&cd, &c2, 31) - 30.0) < 1e-9, "cap g: small peak: fixed 30");
            c2.fixed = 20;
            c2.minang = 25;
            cap_det_start(&cd);
            cap_det_feed(&cd, &c2, -8, 0, 4);
            CHECK(fabs(cap_stop_deg(&cd, &c2, 21) - 25.0) < 1e-9, "cap g: floor above fixed (%.1f)", cap_stop_deg(&cd, &c2, 21));
        }
    }
    printf(fails ? "%d FAILED\n" : "all sgdl tests passed\n", fails);
    return fails != 0;
}
