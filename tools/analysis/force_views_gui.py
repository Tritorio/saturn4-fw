#!/usr/bin/env python3
"""Small window for force_views.py: pick the job CSV, pick the output folder, Build (and open the page).
Runs with Windows Python (py / python.exe) or WSL python3 with tkinter. Nothing is sent anywhere; it calls force_views.py
next to this file. Last choices are remembered in ~/.force_views_gui.json."""
import json, os, subprocess, sys, webbrowser
import tkinter as tk
from tkinter import filedialog, scrolledtext

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(os.path.expanduser("~"), ".force_views_gui.json")
try:
    cfg = json.load(open(CFG))
except Exception:
    cfg = {}

root = tk.Tk()
root.title("Force views")
csv_v = tk.StringVar(value=cfg.get("csv", ""))
out_v = tk.StringVar(value=cfg.get("out", ""))
rt_v = tk.StringVar(value="")
open_v = tk.BooleanVar(value=cfg.get("open", True))

def pick_csv():
    f = filedialog.askopenfilename(title="Job CSV (sglog)", initialdir=os.path.dirname(csv_v.get()) or None,
                                   filetypes=[("Job CSV", "*.csv"), ("All", "*.*")])
    if f:
        csv_v.set(f)
        if not out_v.get():
            out_v.set(os.path.dirname(f))

def pick_rt():
    f = filedialog.askopenfilename(title="Reltrace CSV (optional)", initialdir=os.path.dirname(csv_v.get()) or None,
                                   filetypes=[("Reltrace CSV", "*.csv"), ("All", "*.*")])
    if f:
        rt_v.set(f)

def pick_out():
    d = filedialog.askdirectory(title="Output folder", initialdir=out_v.get() or None)
    if d:
        out_v.set(d)

def log(s):
    box.insert("end", s + "\n"); box.see("end"); root.update_idletasks()

def build():
    c, o = csv_v.get().strip(), out_v.get().strip()
    if not os.path.isfile(c):
        return log("Pick a job CSV first.")
    if not os.path.isdir(o):
        return log("Pick an existing output folder.")
    html = os.path.join(o, os.path.splitext(os.path.basename(c))[0] + "_views.html")
    cmd = [sys.executable, os.path.join(HERE, "force_views.py"), c, html]
    if rt_v.get().strip():
        cmd += ["--rt", rt_v.get().strip()]
    r = subprocess.run(cmd, capture_output=True, text=True)
    log((r.stdout + r.stderr).strip() or "(no output)")
    if r.returncode:
        return log("FAILED (exit %d)" % r.returncode)
    try:
        json.dump({"csv": c, "out": o, "open": open_v.get()}, open(CFG, "w"))
    except OSError:
        pass
    if open_v.get():
        webbrowser.open("file:///" + html.replace("\\", "/").lstrip("/"))

for i, (lab, var, cmd) in enumerate((("Job CSV", csv_v, pick_csv), ("Output folder", out_v, pick_out), ("Reltrace CSV (optional)", rt_v, pick_rt))):
    tk.Label(root, text=lab).grid(row=i, column=0, sticky="w", padx=6, pady=4)
    tk.Entry(root, textvariable=var, width=70).grid(row=i, column=1, padx=4)
    tk.Button(root, text="Browse...", command=cmd).grid(row=i, column=2, padx=6)
tk.Checkbutton(root, text="Open in browser when done", variable=open_v).grid(row=3, column=1, sticky="w")
tk.Button(root, text="Build", width=12, command=build).grid(row=3, column=2, padx=6, pady=6)
box = scrolledtext.ScrolledText(root, height=6, width=90)
box.grid(row=4, column=0, columnspan=3, padx=6, pady=6)
root.mainloop()
