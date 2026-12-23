import wave,struct,math
fs=48000; out=[]
for f,a in ((200,4000),(200,12000),(440,4000),(440,12000),(1000,12000)):
    n=int(fs*1.2)
    out+= [int(a*math.sin(2*math.pi*f*i/fs)*min(1,i/1200,(n-i)/1200)) for i in range(n)]+[0]*int(fs*0.3)
w=wave.open('/tmp/toene.wav','w');w.setnchannels(2);w.setsampwidth(2);w.setframerate(fs)
w.writeframes(b''.join(struct.pack('<hh',x,x) for x in out))
