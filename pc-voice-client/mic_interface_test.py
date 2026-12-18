import sounddevice as sd, numpy as np, time
for name,dev,ch,rate in [("WASAPI 48k",9,2,48000),("MME 48k",1,2,48000),("MME 44.1k",1,2,44100)]:
 print("\\n",name,flush=True)
 def cb(indata,frames,ti,status):
  x=np.frombuffer(indata,dtype=np.int16).reshape(-1,ch).astype(np.float32)
  print("RMS",np.round(np.sqrt(np.mean(x*x,axis=0)),1).tolist(),"PEAK",np.max(np.abs(x),axis=0).astype(int).tolist(),flush=True)
 try:
  with sd.RawInputStream(samplerate=rate,blocksize=4096,device=dev,dtype="int16",channels=ch,callback=cb):
   time.sleep(4)
 except Exception as e: print("ERROR",repr(e),flush=True)
print("DONE",flush=True)
