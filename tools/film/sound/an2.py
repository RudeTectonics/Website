import numpy as np, scipy.io.wavfile as w, scipy.signal as ss
names=['C','C#','D','D#','E','F','F#','G','G#','A','A#','B']
def peaks(x,lo,hi,label):
    seg=x[int(lo*48000):int(hi*48000)]
    f,P=ss.welch(seg,48000,nperseg=min(len(seg),32768))
    m=(f>40)&(f<2500); fs=f[m]; Ps=10*np.log10(P[m]+1e-20)
    pk,_=ss.find_peaks(Ps,prominence=8)
    top=pk[np.argsort(Ps[pk])[::-1][:12]]
    out=[]
    for i in sorted(top):
        n=12*np.log2(fs[i]/440)+69; out.append(f'{fs[i]:.0f}{names[int(round(n))%12]}({Ps[i]:.0f})')
    # chroma
    ch=np.zeros(12)
    for fi,p in zip(fs,P[m]):
        ch[int(round(12*np.log2(fi/440)+69))%12]+=p
    ch/=ch.max()
    print(label,' '.join(out)); print('   chroma',' '.join(f'{names[i]}:{ch[i]:.2f}' for i in np.argsort(ch)[::-1][:6]))
op=w.read('op.wav')[1].mean(1); co=w.read('co.wav')[1].mean(1); v1=w.read('v1.wav')[1].mean(1)
peaks(op,0,2.7,'op0-2.7'); peaks(op,2.7,5.4,'op2.7-5.4'); peaks(op,11.5,15,'op11.5-15')
for a,b in [(0,2.3),(5,7.7),(7.8,10.6),(12.9,15)]: peaks(co,a,b,f'co{a}-{b}')
peaks(v1,0,2.5,'v1 0-2.5'); peaks(v1,7,10,'v1 7-10')
