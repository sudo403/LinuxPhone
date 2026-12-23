# PCM 8 öffnen und vorbereiten (prepare), warten, dann aufnehmen – Lücke für das Tuning
import ctypes, sys, time, struct, math, wave
a = ctypes.CDLL('libasound.so.2')
pcm = ctypes.c_void_p()
assert a.snd_pcm_open(ctypes.byref(pcm), b'hw:0,8', 1, 0) == 0  # SND_PCM_STREAM_CAPTURE
# S16_LE=2, RW_INTERLEAVED=3, 1 Kanal, 48 kHz, 80 ms Puffer
assert a.snd_pcm_set_params(pcm, 2, 3, 1, 48000, 0, 80000) == 0
print('vorbereitet, Zustand', a.snd_pcm_state(pcm), flush=True)
time.sleep(float(sys.argv[1]) if len(sys.argv) > 1 else 3)
buf = ctypes.create_string_buffer(960 * 2); daten = b''
a.snd_pcm_start(pcm)
t0 = time.time()
while time.time() - t0 < float(sys.argv[2]) if len(sys.argv) > 2 else 5:
    n = a.snd_pcm_readi(pcm, buf, 960)
    if n > 0: daten += buf.raw[:n * 2]
    else: a.snd_pcm_prepare(pcm)
a.snd_pcm_close(pcm)
w = wave.open('/tmp/mic-prep.wav', 'w'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(daten)
s = struct.unpack('<%dh' % (len(daten) // 2), daten)
for k in range(0, len(s) // 24000):
    b = s[k*24000:(k+1)*24000]; print('%.1f s RMS %.1f max %d' % (k*0.5, math.sqrt(sum(x*x for x in b)/len(b)), max(map(abs, b))))
