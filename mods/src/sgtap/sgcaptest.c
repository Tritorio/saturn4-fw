/* host replay of the release cap detector (sgdl.c cap_*) on a reltrace CSV: gcc -o /tmp/sgcaptest sgcaptest.c -lm && /tmp/sgcaptest RELTRACE.csv [FIXED [MINANG [MARGIN [MAXANG [ARM_DELTA]]]]]
 * (the Delta rule: arming Delta in g per reading; defaults = CAP_CFG_DEFAULT; reads the old and the reltrace format)
 * prints per layer: layer trig_deg(-1 = none) peak_g stop_deg(-1 = go on) ; stop_deg is the decision at the end of the release data */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "sgdl.c"
int main(int argc, char **argv)
{
    char line[1024];
    FILE *f;
    struct cap_cfg cc = CAP_CFG_DEFAULT;
    struct cap_det d;
    int layer = -1, started = 0, newfmt = 0;
    double base = 0;
    double last_deg = 0;
    if (argc > 2) cc.fixed = atof(argv[2]);
    cc.minang = argc > 3 ? atof(argv[3]) : cc.fixed;
    if (argc > 4) cc.margin = atof(argv[4]);
    if (argc > 5) cc.maxang = atof(argv[5]);
    if (argc > 6) cc.minpeak = atof(argv[6]);
    if (argc < 2 || !(f = fopen(argv[1], "r")))
        return 2;
    if (!fgets(line, sizeof line, f))
        return 2;
    newfmt = strstr(line, ",phase") != NULL;     /* library format of: layer,t_s,t_rel_ms,deg,g,Delta,raw,g_min,g_max,n,phase (rest row first, no dg) */
    if (!fgets(line, sizeof line, f))
        return 2;
    while (1) {
        int ok = fgets(line, sizeof line, f) != NULL, ly = -1, rest = 0;
        double ts, t, deg, g, dg;
        if (ok && sscanf(line, "%d,%lf,%lf,%lf,%lf", &ly, &ts, &t, &deg, &g) != 5)
            continue;
        if (ok && !newfmt && sscanf(line, "%d,%lf,%lf,%lf,%lf,%lf", &ly, &ts, &t, &deg, &g, &dg) != 6)
            continue;
        if (ok && newfmt)
            rest = strstr(line, ",rest") != NULL;
        if (!ok || ly != layer) {
            if (started)
                printf("%d %.2f %.1f %.2f\n", layer, d.trig ? d.trig_deg : -1.0, -d.m, cap_stop_deg(&d, &cc, last_deg));
            if (!ok)
                break;
            layer = ly;
            cap_det_start(&d);
            started = 1;
        }
        if (newfmt) {
            if (rest) {
                base = g;
                continue;
            }
            dg = g - base;
        }
        cap_det_feed(&d, &cc, dg, t, deg);
        last_deg = deg;
    }
    return 0;
}
