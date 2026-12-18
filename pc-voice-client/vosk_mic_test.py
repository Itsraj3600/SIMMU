import json, queue, sounddevice as sd, numpy as np
from scipy.signal import resample_poly
from vosk import Model, KaldiRecognizer
MODEL=r"C:\Users\Kirat\AppData\Local\KIRXT\Simmu\models\vosk-model-small-en-us-0.15"
q=queue.Queue()
def cb(indata,frames,ti,status): q.put(bytes(indata))
print("LOADING",flush=True); model=Model(MODEL)
phrases=["hi simmu","hey simmu","hi simu","hey simu","hi see moo","hey see moo","see moo","simo","simmu","simi","hi simi","hey simi","hi simoo","hey simoo","[unk]"]
rec=KaldiRecognizer(model,16000,json.dumps(phrases)); rec.SetWords(True)
print("READY - say 'Hey Simmu' naturally",flush=True)
with sd.RawInputStream(samplerate=48000,blocksize=12000,device=1,dtype="int16",channels=2,callback=cb):
 while True:
  x=np.frombuffer(q.get(),dtype=np.int16).reshape(-1,2).astype(np.float32).mean(axis=1)
  pcm=resample_poly(np.clip(x,-32768,32767).astype(np.int16),1,3).astype(np.int16).tobytes()
  if rec.AcceptWaveform(pcm):
   t=json.loads(rec.Result()).get("text","")
   if t: print("FINAL:",t,flush=True)
  else:
   t=json.loads(rec.PartialResult()).get("partial","")
   if t: print("PART:",t,flush=True)
