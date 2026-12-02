"""Trigger type of every event of one LED run, and the run timeline drawn by trigger type.

Asked by Prof. Liu for the "Example LED run" slide: what are the triggers that are not on an LED flash, and show
physics triggers only. extract_led_events.py reads TriggerType 1 only, so events.npz holds physics triggers and
nothing else; this script reads the other types too (one channel per event, to keep it light) and writes

  out/<series>/trigger_types.csv                       event, trigger type, readout type, trigger word, time, detectors read
  presentation/figures/fig_run_timeline_physics.png    the slide figure, physics triggers only (TriggerType 1)
  presentation/figures/fig_run_trigger_types.png       the whole run, every trigger type

Usage: python3 trigger_types.py [SERIES]      (container; about 4 min for the raw read, cached in the csv)
"""
import csv, glob, json, os, sys
from collections import Counter
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
FIG = os.path.join(HERE, "presentation", "figures")
NAME = {1: "physics (threshold) trigger", 2: "begin-of-run random", 3: "random during the run"}   # TriggerType


def read_types(series):
    from rawio.IO import RawDataReader
    from extract_led_events import RAW

    def sc(x):
        a = np.asarray(x)
        return a.ravel()[0].item() if a.size else None
    rows = []
    for f in sorted(glob.glob("%s/%s/*.mid.lz4" % (RAW, series))):
        evs = RawDataReader(filepath=f, verbose=False).read_events(output_format=2, channel_names=["PAS1"], skip_empty=True)
        evs = evs[0] if isinstance(evs, tuple) else evs
        for e in evs:
            tr, ev = e["trigger"], e["event"]
            dets = [k for k in e if str(k).startswith("Z")]
            rows.append(dict(event=sc(ev.get("EventNumber")), trigger_type=sc(ev.get("TriggerType")),
                             readout_type=sc(ev.get("ReadoutType")), trigger_word=sc(tr.get("TriggerWord", -1)),
                             trigger_det=sc(tr.get("TriggerDetNum", -1)), time_s=sc(tr.get("TriggerTime", np.nan)),
                             n_det_read=len(dets)))
        print("read", os.path.basename(f), len(evs), flush=True)
    return rows


def main(series):
    p = os.path.join(OUT, series, "trigger_types.csv")
    if not os.path.exists(p):
        rows = read_types(series)
        with open(p, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    rows = list(csv.DictReader(open(p)))
    tt = np.array([int(r["trigger_type"]) for r in rows]); t = np.array([float(r["time_s"]) for r in rows])
    td = np.array([int(r["trigger_det"]) for r in rows]); nd = np.array([int(r["n_det_read"]) for r in rows])
    n = Counter(tt.tolist())
    for k in sorted(n):
        m = tt == k
        print("TriggerType %d (%s): %d events, %.0f to %.0f s, detectors read out per event: %s" %
              (k, NAME.get(k, "?"), n[k], t[m].min(), t[m].max(), sorted(set(nd[m].tolist()))))

    tm = json.load(open(os.path.join(OUT, series, "timing.json")))
    e = np.load(os.path.join(OUT, series, "events.npz"))
    et, edet = e["ev_time"], e["ev_det"]
    assert len(et) == n[1], "events.npz (%d) is not the set of physics triggers (%d)" % (len(et), n[1])
    led = np.isin(e["ev_phase"], ["phase1", "phase2"]) & (e["ev_source"] != "bg")

    def phases(ax, y, long=True):
        ax.axvspan(tm["led_on_s"], tm["split_s"] - tm["pause_s"] / 2, color="C1", alpha=0.12)
        ax.axvspan(tm["split_s"] + tm["pause_s"] / 2, tm["led_off_s"], color="C2", alpha=0.12)
        ax.text((tm["led_on_s"] + tm["split_s"]) / 2, y, "phase 1 (15 LEDs)" if long else "phase 1", ha="center", fontsize=11)
        ax.text((tm["split_s"] + tm["led_off_s"]) / 2, y, "phase 2 (12 LEDs)" if long else "phase 2", ha="center", fontsize=11)

    # ---- the slide figure: physics triggers only
    fig, ax = plt.subplots(figsize=(12, 4.2))
    ax.plot(et[~led], edet[~led], "|", color="0.6", ms=5, label="other physics triggers (%d)" % int((~led).sum()))
    ax.plot(et[led], edet[led], "|", color="C0", ms=5, label="physics triggers on an LED flash (%d)" % int(led.sum()))
    phases(ax, 25)
    ax.set_xlim(et.min() - 5, et.max() + 5); ax.set_ylim(0, 27)
    ax.set_xlabel("time since start of run [s]"); ax.set_ylabel("detector that triggers")
    ax.set_yticks(range(1, 25, 2)); ax.legend(loc="lower left", fontsize=9)
    ax.set_title("One run (%s): physics triggers only (TriggerType 1), %d events" % (series, n[1]))
    fig.tight_layout(); fig.savefig(os.path.join(FIG, "fig_run_timeline_physics.png"), dpi=130); plt.close(fig)

    # ---- the whole run, every trigger type; random triggers have no trigger detector (all detectors are read out)
    fig, ax = plt.subplots(figsize=(12, 4.6))
    ax.plot(et[~led], edet[~led], "|", color="0.6", ms=5, label="type 1, physics, not on an LED flash (%d)" % int((~led).sum()))
    ax.plot(et[led], edet[led], "|", color="C0", ms=5, label="type 1, physics, on an LED flash (%d)" % int(led.sum()))
    for k, col, y in ((2, "C3", -1.0), (3, "k", -2.2)):
        m = tt == k
        if m.any():
            ax.plot(t[m], np.full(m.sum(), y), "|", color=col, ms=7, label="type %d, %s (%d)" % (k, NAME[k], n[k]))
    ax.axhline(0, color="0.5", lw=0.6)
    phases(ax, 25, long=False)
    ax.set_xlim(0, t.max() + 10); ax.set_ylim(-3.2, 27)
    ax.set_yticks([-2.2, -1.0] + list(range(1, 25, 2))); ax.set_yticklabels(["type 3", "type 2"] + [str(i) for i in range(1, 25, 2)])
    ax.set_xlabel("time since start of run [s]"); ax.set_ylabel("detector that triggers\n(random triggers: no detector)")
    ax.legend(loc="center left", fontsize=9)
    ax.set_title("One run (%s): every event by trigger type. Random triggers read out all %d detectors." %
                 (series, int(nd[tt != 1].max()) if (tt != 1).any() else 0))
    fig.tight_layout(); fig.savefig(os.path.join(FIG, "fig_run_trigger_types.png"), dpi=130); plt.close(fig)
    print("wrote two figures")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "24260915_063921")
