#!/bin/bash
# pegel-messen.sh [Beschriftung]: musikähnliches Rauschen (−36, −26, −18 dBFS) auf dem Handy abspielen, mit seinem eigenen
# Mikrofon aufnehmen und A-Pegel sowie Bänder (100–300, –1k, –3k, –8k, –16k Hz) ausgeben. Nur für Vergleiche an derselben
# Stelle, auf 0,1 dB wiederholbar. Die Aufnahme wird danach gelöscht.
set -e
H="user@172.16.42.1"; S="-i $HOME/.ssh/pixel6"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
python3 - "$T/rausch.wav" <<'P'
import wave,numpy as np,sys
fs=48000;rng=np.random.default_rng(1);n=fs*3
X=np.fft.rfft(rng.standard_normal(n));f=np.fft.rfftfreq(n,1/fs);X/=np.sqrt(np.maximum(f,30));X[(f<40)|(f>18000)]=0
x=np.fft.irfft(X,n); t=np.arange(n)/fs
x*=0.35+0.65*np.abs(np.sin(2*np.pi*2*t))**2        # musikähnliche Hüllkurve, 4 Schläge/s
o=[]
for db in (-36,-26,-18):
    y=x/np.sqrt((x**2).mean())*10**(db/20);y=np.clip(y,-1,1)*32767
    o+=[np.zeros(fs//2),y]
o=np.concatenate(o+[np.zeros(fs//4)]).astype(np.int16)
w=wave.open(sys.argv[1],'w');w.setnchannels(2);w.setsampwidth(2);w.setframerate(fs);w.writeframes(np.repeat(o,2).tobytes())
P
scp -q $S "$T/rausch.wav" "$H:/tmp/rausch.wav"
ssh $S $H 'export XDG_RUNTIME_DIR=/run/user/$(id -u); cd /tmp; parecord --channels=1 --rate=48000 --format=s16le --file-format=wav auf.wav & R=$!; sleep 0.8; paplay rausch.wav; sleep 0.3; kill $R; wait 2>/dev/null' || true
scp -q $S "$H:/tmp/auf.wav" "$T/auf.wav"; ssh $S $H 'rm -f /tmp/auf.wav /tmp/rausch.wav'
python3 - "${1:-Messung}" "$T" <<'P'
import wave,sys,numpy as np
def lade(p):
    w=wave.open(p);c=w.getnchannels();d=w.readframes(w.getnframes());x=np.frombuffer(d[:len(d)//(2*c)*2*c],np.int16).astype(float).reshape(-1,c)[:,0];return x
x=lade(sys.argv[2]+'/auf.wav');r=lade(sys.argv[2]+'/rausch.wav');fs=48000
L=1<<int(np.ceil(np.log2(len(x)+len(r))));seg=r[int(3.5*fs)+fs//2:int(3.5*fs)+fs//2+3*fs]
c=np.fft.irfft(np.fft.rfft(x,L)*np.conj(np.fft.rfft(seg,L)),L);off=int(np.argmax(np.abs(c[:len(x)])))-int(7.5*fs)
B=[(100,300),(300,1000),(1000,3000),(3000,8000),(8000,16000)]
f=np.fft.rfftfreq(3*fs,1/fs);A=(12194**2*f**4)/((f**2+20.6**2)*np.sqrt((f**2+107.7**2)*(f**2+737.9**2))*(f**2+12194**2)+1e-9)*1.2589
for i,db in enumerate((-36,-26,-18)):
    o=off+int((i*3.5+.5)*fs)
    y=x[max(o,0):max(o,0)+3*fs]
    if len(y)<3*fs: y=np.pad(y,(0,3*fs-len(y)))
    P=np.abs(np.fft.rfft(y/32768))**2*2/len(y)**2
    print(f'{sys.argv[1]:14s} {db} dBFS: A-Pegel {10*np.log10((P*A**2).sum()):6.1f} | '+' '.join(f'{10*np.log10(P[(f>=a)&(f<b)].sum()):6.1f}' for a,b in B)+f' | Spitze {20*np.log10(np.abs(y).max()/32768):5.1f}')
P
