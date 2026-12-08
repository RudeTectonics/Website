import numpy as np, scipy.io.wavfile as w, scipy.signal as ss
def load(f):
    sr,x=w.read(f); return x.astype(np.float64)
for name in ['op','v1','co']:
    x=load(name+'.wav'); m=x.mean(1); sr=48000
    print('==',name, 'peak dB', 20*np.log10(np.abs(x).max()+1e-12))
    # RMS per 0.25s
    hop=int(0.25*sr)
    r=[20*np.log10(np.sqrt(np.mean(m[i:i+hop]**2))+1e-12) for i in range(0,len(m)-hop+1,hop)]
    print(' '.join(f'{v:.0f}' for v in r))
    # HF (2-8k) rms per 0.1s
    b,a=ss.butter(4,[2000,8000],'band',fs=sr); h=ss.filtfilt(b,a,m)
    hop=int(0.1*sr)
    r=[20*np.log10(np.sqrt(np.mean(h[i:i+hop]**2))+1e-12) for i in range(0,len(h)-hop+1,hop)]
    print('HF/0.1s:', ' '.join(f'{v:.0f}' for v in r))
# drone pitch opening 0-5.5
x=load('op.wav').mean(1)[:int(5.4*48000)]
f,P=ss.welch(x,48000,nperseg=65536)
idx=np.argsort(P[(f>30)&(f<2000)])[::-1]
fs=f[(f>30)&(f<2000)]; Ps=P[(f>30)&(f<2000)]
# peaks
pk,_=ss.find_peaks(10*np.log10(Ps),prominence=6)
top=pk[np.argsort(Ps[pk])[::-1][:20]]
for i in sorted(top): print(f'{fs[i]:.2f} Hz {10*np.log10(Ps[i]):.1f} dB')
