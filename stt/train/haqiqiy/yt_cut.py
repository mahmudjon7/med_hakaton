# Subtitrli videolardan 3 daqiqalik parcha: chegaralar subtitr vaqtiga to'g'rilanadi, matn ref.json ga yoziladi
import re,glob,os,json,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
D={}
for f in ("cc.txt","q11.txt","q7.txt"):
    for l in open(f,encoding="utf-8"):
        p=l.strip().split(" | ",2)
        if len(p)==3: D[p[0]]=(float(p[1]) if p[1]!="NA" else 0,p[2])
s2=lambda t:sum(float(x)*60**i for i,x in enumerate(reversed(t.split(":"))))
def cues(f):
    o=[];c=None
    for l in open(f,encoding="utf-8"):
        l=l.strip()
        if "-->" in l: a=l.split(); c=[s2(a[0]),s2(a[2]),""]; o.append(c)
        elif l and c: c[2]+=" "+re.sub(r"<[^>]+>","",l)
        elif not l: c=None
    return o
def job(f):
    k=os.path.basename(f).split(".uz")[0]; dur,t=D.get(k,(0,"")); q=cues(f)
    if not q or k=="T4rRL6_1J38": return
    b=300 if dur>2000 else 20
    q=[c for c in q if b<=c[0] and c[1]<=b+180]
    if len(q)<5: return print("kam matn",k,len(q))
    a,e=q[0][0],q[-1][1]; w=f"sub/{k}.wav"
    if not os.path.exists(w):
        r=subprocess.run(["../yt/Scripts/yt-dlp.exe","--no-warnings","-q","--js-runtimes","node","-f","ba[ext=m4a]/ba/b","--download-sections",f"*{a:.2f}-{e:.2f}","--postprocessor-args","ffmpeg:-ac 1 -ar 16000","-x","--audio-format","wav","-o",f"sub/{k}.%(ext)s","--",k],capture_output=True,text=True,encoding="utf-8",errors="replace")
        if not os.path.exists(w): return print("yuklanmadi",k,r.stderr.strip()[-90:])
    return k,dict(ref=" ".join(c[2].strip() for c in q),a=a,e=e,t=t)
os.makedirs("sub",exist_ok=True)
with ThreadPoolExecutor(3) as x: R=dict(r for r in x.map(job,sorted(glob.glob("subs/*.vtt"))) if r)
json.dump(R,open("ref.json","w",encoding="utf-8"),ensure_ascii=False,indent=1); print(len(R),"parcha",round(sum(v["e"]-v["a"] for v in R.values())/60,1),"daqiqa")
