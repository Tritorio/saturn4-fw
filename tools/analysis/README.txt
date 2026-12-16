Analysis scripts from the 2026-10-19/20 sessions (copied from the session scratchpad; paths inside
still point at that scratchpad: adjust S= / file paths before reuse). Python 3 stdlib (+ PIL none).
- waitrec.py LOG N      poll http://192.168.0.44:3030/tmp/sgweb/live.json every 0.5 s, append JSON lines,
                        stop after N finished waits (wait.last). waituntil.py LAYER TIMEOUT: wait for a layer.
- cap12.py OUT.json     decode every gauge reading (ts_us, raw) from a raw capture (sgcap cap_*.bin).
- ana12.py / ets12.py   bind readings to the app log (lift, heater on/off) + equivalent-time peel pulse
                        reconstruction (Piramidi 12x: pulse 0.27 s wide, logged ~82 % of the peak).
- cmp12.py, bind.py     settle time / peel per layer from the CSV, 3x vs 12x, area/perimeter fits.
- replayc.py            replay of the C settle rule (LSQ gradient on raw readings, 20 Hz) on a capture.
- rules.py, peakw.py    older rule comparison and peak-width / scatter checks.
RE helpers (ARM/Thumb xrefs for chitu, text vaddr 0x10000 = file 0): tools/re/ax.py, tools/re/tx.py.
- peel_report.py JOB.csv LOG2.txt [LOG1.txt] OUT.html [--txt JOB.txt]   (2026-10-22, dynamic lift analysis): peel peak per layer joined with
                        the tilt values the app used (app log 'sync_mode .. lift_angle .. lift_speed1/2', 'level_mode ..'), release duration,
                        exposure, vat temperature; HTML report (bar chart coloured by speed / angle / temperature, layer force traces,
                        table) + CSV. Pull the inputs read-only: the CSV + .txt from /media/mmcblk0p2/sglog/, and the app log filtered on
                        the printer: grep -a 'layer [0-9]*:\|sync_mode\|level_mode\|lifting = \|printer start exposure\|execute:' /media/mmcblk0p2/log2
                        (log1 / log2 alternate, 4 MB each). App tick ms = start_mono_s + t_s. Example output: docs/peel_FXtest.html / .csv.
                        2026-10-22: --ranges A-B,C-D (default = lowest / highest force 20 layer windows) adds peak angle per layer and a force-vs-angle
                        plot (angle = constant-speed model from the app log values + measured release time; resolution = the 0.5 s CSV row,
                        +-0.25 s x speed). For better resolution: raw capture (sgcap/ENABLE) + TILTTRACE during the layers of interest.
- settle_rules_cmp.py JOB.csv [JOB2.csv ..]   (2026-11-06) replays settle rules on the logged waits of job CSVs (0.5 s rows; wait = rows of phase 'layer' before the
                        first row with wait_end): slope rules A (|LSQ slope| < GRAD over WIN s, min 2 s) and an exponential-fit "remaining change < X g" rule B,
                        reports fire time (% of the actual wait) and the excess of the reading over the plateau (last 1.5 s of the logged wait). Needs numpy + scipy
                        (system python3). settle_rules_table.py = per-wait table; settle_rules_lib.py = the functions. Result 2026-11-06: B fires far too early
                        (decay is multi-exponential, +3..6 g median excess); A .3/2 reproduces the printer's waits (checked on layers of 'Variable height test').
- force_views.py JOB.csv OUT.html [--txt JOB.txt] [--tag TEXT] [--rt RELTRACE.csv]   (2026-11-17, offline): one HTML page with A = absolute force (g as logged, zero =
                        calibration at the session start, no tare: shows resin displacement + part weight), B = variation (g minus a per-layer baseline,
                        selectable: 'rest' = last 1.5 s of the hold after exposure, 'wait' = last 1.5 s of the wait after retract), C = plateau per layer
                        (wait vs rest, absolute), per-layer table (drift, peel, push). Lines coloured by the 'phase' column, drag = zoom, layer range inputs.
                        Stdlib only, no libraries. Built for the pyramid runs with 2 s holds (UV off / UV on).
                        2026-11-17 later: --rt (or auto-found reltrace/<stem>.csv, rt_<stem>.csv) adds view D = force vs tilt angle / time of chosen layers
                        (raw min/max band, relative or absolute) and the table columns raw peel / mean peel. Y min/max fields + chart height on every chart.
                        GUI: force_views_gui.py (job CSV, output folder, optional reltrace). Pyramid runs 2026-11-17: backups/pyramid_20261117/.
- peel_trigger.py OUT.html RELTRACE.csv [REF_RELTRACE.csv] [--tag T] [--ref-tag T]   (2026-11-17, offline): where a SUDDEN-DROP peel detector triggers
                        (zero = force before the lift, drop = max of the last WINDOW ms minus the reading, trigger = first drop >= THRESHOLD, end = largest drop);
                        page with trigger / end angle per layer, drop size per layer, force vs angle of chosen layers; threshold (20 g), window (100 ms), angle
                        limit (20 deg) editable; the optional second reltrace (UV off) shows the resin-only triggers in grey. Result on the pyramid runs: build/fv/.
                        2026-11-17 later: view D now marks the TRIGGER of each chosen layer (the Dynamic Tilt Travel rule: peak = lowest force so far from the force before
                        the release, trigger = the pull falls back RECOVERY % of the peak depth within WINDOW ms of the peak, peak >= MIN PEAK g; defaults 20 g / 30 % / 300 ms,
                        editable above the chart): dot + angle label + dotted line = trigger, dashed line = peak; "(no trigger)" in the legend; the layer table has the columns
                        trigger deg / peak deg / peak g. All charts label the first AND the last value of the x axis (the axis ends are always shown; a regular tick too close to
                        an end is dropped).
- make_forceviews_page.py [OUT]  (2026-11-17): builds mods/customer/mod/www/forceviews.html = the Force views page that runs in the BROWSER (printer-hosted): the charts / trigger /
                        table are the template of force_views.py, the data preparation is ported to JavaScript (buildData); forceviews.html?job=<job log name> loads sglog/<job>.csv +
                        sglog/reltrace/<job>.csv (+ .txt) from the printer itself, or pick / drop the files on a PC. The Print job history card has a button per row that opens it in a
                        new window. RUN IT AFTER EVERY CHANGE OF force_views.py. test_forceviews_port.js (node JOB.csv RT.csv PYTHON_PAGE.html) checks the port against the Python
                        output (2026-11-17: identical on both pyramid runs, 150 layers + 150 release traces each).
