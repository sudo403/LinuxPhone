import wave, sys, numpy as np
w=wave.open(sys.argv[1]);x=np.frombuffer(w.readframes(w.getnframes()),dtype=np.int16).astype(float);fs=w.getframerate()
folge=((200,4000),(200,12000),(440,4000),(440,12000),(1000,12000)); N=int(fs*.6); W=np.hanning(N)
def P(o): return np.abs(np.fft.rfft(x[o:o+N]*W))**2
def pk(X,f): k=int(round(f*N/fs)); return X[max(0,k-3):k+4].sum()
best=(-1,0)
for t in np.arange(0.7,len(x)/fs-7.6,0.05):
    s=sum(pk(P(int((t+i*1.5+.3)*fs)),f)/P(int((t+i*1.5+.3)*fs)).sum() for i,(f,a) in enumerate(folge))
    if s>best[0]: best=(s,t)
t=best[1]; G=P(int((t-.68)*fs))
for i,(f,a) in enumerate(folge):
    X=P(int((t+i*1.5+.3)*fs)); g=max(pk(X,f)-pk(G,f),1); h=sum(max(pk(X,f*k)-pk(G,f*k),0) for k in range(2,9)); r=sum(pk(G,f*k) for k in range(2,9))
    print(f'  {f:5d} Hz Ampl. {a:5d}: Klirr {100*np.sqrt(h/g):5.1f} %   (Grundgeräusch darin {100*np.sqrt(r/g):5.1f} %)')
