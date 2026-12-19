import sys,json,time; sys.path[:0]=["C:/www/hakaton","D:/qabul_model"]
import local_fill as L
from core.services.local_scribe import fill
part=sys.argv[1]; ss=(L.S if part!="held" else [])+(L.H if part!="dev" else []); T={}; sec=[]; out={}
fill("salom")
for s in ss:
    t=time.perf_counter(); d=fill(s["t"]); sec.append(time.perf_counter()-t); out[s["id"]]=d; c,bad=L.score(s,d); g="held" if s["id"][0]=="h" else "dev"
    x=T.setdefault(g,{"n":0}); x["n"]+=1
    for k,n in c.items(): x[k]=x.get(k,0)+n
    print(s["id"],round(sec[-1],1),bad or "ok","|",d["diagnosis"],d["icd10"],"|",d["local_notes"],"| tahlil",d["tests_ordered"],"| tarix:",d["history"],flush=True)
for g,c in T.items(): print(f"### {g}: dori {c['name']}/{c['meds']} | doza {c['dose']}/{c['meds']} | muddat {c['dur']}/{c['durn']} | ortiqcha {c['extra']} | tashxis {c['dx']}/{c['n']} | o'lchov {c['vit']}/{c['vitn']}")
print("o'rtacha",round(sum(sec)/len(sec),1)); json.dump(out,open("D:/qabul_model/fill_app.json","w",encoding="utf-8"),ensure_ascii=False,indent=1)
