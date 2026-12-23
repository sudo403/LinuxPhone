#!/usr/bin/python3
"""Test client for the decoder: own V4L2 ioctls by v4l2-ctl-like steps (GStreamer seeks).
seek: play, flush-seek to several positions, count buffers and the first time stamp"""
import sys, gi, time
gi.require_version("Gst", "1.0")
from gi.repository import Gst
Gst.init(None)
f, demux, parse, dec = sys.argv[1:5]
n, first, ts = 0, None, []
p = Gst.parse_launch(f"filesrc location={f} ! {demux} ! {parse} ! {dec} ! appsink name=s sync=false max-buffers=4")
s = p.get_by_name("s")
def pull(k):
    out = []
    for _ in range(k):
        b = s.emit("try-pull-sample", 5 * Gst.SECOND)
        if b is None:
            break
        out.append(b.get_buffer().pts / 1e9)
    return out
p.set_state(Gst.State.PAUSED)
print("start", p.get_state(10 * Gst.SECOND)[0].value_nick, [round(x, 3) for x in pull(5)])
p.set_state(Gst.State.PLAYING)
ok = True
for i, t in enumerate([1.0, 0.0, 2.0, 1.5, 0.5, 1.0] * 5):
    p.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.KEY_UNIT, int(t * Gst.SECOND))
    got = pull(1 + i % 7)
    good = got and abs(got[0] - t) < 1.1 and got == sorted(got) and len(got) == 1 + i % 7
    ok &= bool(good)
    if not good:
        print("seek", t, [round(x, 3) for x in got])
p.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.KEY_UNIT, 0)
rest = pull(1000)
print("Seeks", "GUT" if ok else "FALSCH", "danach bis zum Ende:", len(rest), "Bilder, eos", s.get_property("eos"), "sortiert", rest == sorted(rest))
p.set_state(Gst.State.NULL)
