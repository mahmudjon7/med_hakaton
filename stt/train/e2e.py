import os,sys,json,time,socket
sys.path[:0]=["C:/www/hakaton","D:/qabul_model"]; os.environ["DJANGO_SETTINGS_MODULE"]="config.settings"
real=socket.socket.connect; out=[]
def guard(self,addr):
    if isinstance(addr,tuple) and addr[0] not in ("127.0.0.1","::1","localhost"): out.append(addr); raise OSError("TASHQI ULANISH TAQIQLANGAN")
    return real(self,addr)
socket.socket.connect=guard
import django; django.setup()
import local_fill as L
from core.services.llm import GeminiLLM
from core.services.scribe_style import checks
llm=GeminiLLM(); T="D:/qabul_model/tts/"; tot={}; secs=[]
ids={s["id"]:s for s in L.S}
for k in [a+str(i) for a in "sn" for i in range(1,7)]:
    t=time.perf_counter(); r=llm.scribe(audio_bytes=open(T+k+".wav","rb").read(),mime_type="audio/wav"); secs.append(time.perf_counter()-t)
    if k in ids:
        c,bad=L.score(ids[k],r)
        for a,b in c.items(): tot[a]=tot.get(a,0)+b
        print(k,round(secs[-1],1),bad or "ok","|",checks(r))
    else: print(k,round(secs[-1],1),"pasport",r["patient_passport"],"| pinfl",r["patient_pinfl"],"|",r["transcript"][:230])
print(tot); print("sekund o'rtacha",round(sum(secs)/len(secs),1),"eng ko'p",round(max(secs),1),"| tashqi ulanish urinishlari:",out)
