import sounddevice as sd, numpy as np, time
DEVICE=1
def cb(indata,frames,ti,status):
 x=np.frombuffer(indata,dtype=np.int16).astype(np.float32)
 print("LEVEL",round(float(np.sqrt(np.mean(x*x))),1),"PEAK",int(np.max(np.abs(x))),"STATUS",str(status),flush=True)
print("Windows MME microphone test: speak normally for 8 seconds",flush=True)
with sd.RawInputStream(samplerate=16000,blocksize=4000,device=DEVICE,dtype="int16",channels=1,callback=cb):
 time.sleep(8)
print("DONE",flush=True)
