import sys, subprocess, json, struct
src, out = sys.argv[1:3]
fmt = "h264" if src.endswith("h264") else None
p = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_packets", "-of", "json", src], capture_output=True).stdout)["packets"]
d = open(src, "rb").read(); o = open(out, "wb"); pos = 0
ends = [int(x["pos"]) for x in p[1:]] + [len(d)]
for e in ends:
    o.write(struct.pack(">II", int.from_bytes(b"Vhdr", "little"), e - pos) + d[pos:e]); pos = e
print(len(ends), "Bilder")
