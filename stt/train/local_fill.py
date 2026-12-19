# Lokal model bilan maydon to'ldirish sinovi. python local_fill.py <variant> <dev|held|all>
import sys,json,re,time,copy,urllib.request
sys.path[:0]=["C:/www/hakaton","D:/qabul_model"]
from heldout import H
from core.services.number_text import digits_text,find_vitals
K=json.load(open("D:/qabul_model/kotib_res.json",encoding="utf-8"))
DEV={1:([("Omeprazol","20","14")],{"bp":"120/80"},"gastrit"),2:([("Amlodipin","5","")],{"bp":"160/100","pulse":"88"},"gipertenziya"),3:([("Amoksitsillin","500","7"),("Paratsetamol","500","")],{"temp":"38.5"},"angina"),4:([("Metformin","500","")],{"weight":"95"},"diabet"),5:([("Ambroksol","15","5"),("Setirizin","5","7")],{"temp":"37.2"},"bronxit")}
S=[dict(id=k+str(n),t=K[k+str(n)]["text"],meds=m,vit=v,dx=d,not_med=[]) for k in "sn" for n,(m,v,d) in DEV.items()]
st={"type":"string"}
F=["complaint","history","examination","diagnosis","plan","next_visit"]
SCH={"type":"object","properties":{**{k:st for k in F},"medications":{"type":"array","items":{"type":"object","properties":{k:st for k in("name","dose","how","duration")},"required":["name","dose","how","duration"]}},"tests_ordered":{"type":"array","items":st},"allergies":st,"icd10":st},"required":F+["medications","tests_ordered","allergies","icd10"]}
SYS="""Sen klinikada tibbiy kotibsan. Shifokor va bemor suhbati matnidan qisqa yozuv tuzasan. Faqat matnda bor narsani yoz, o'zingdan hech narsa qo'shma. Yo'q narsa uchun "" yoz.
complaint: bemor nimadan shikoyat qildi.
history: qachondan beri, oldingi kasalliklar, bemor o'zi ichib yurgan dorilar.
examination: shifokor ko'rikda topgani.
diagnosis: faqat shifokor aytgan tashxis. "menimcha", "o'xshaydi", "ehtimol" desa oxiriga "(taxmin)" qo'sh.
medications: shifokor hozir tayinlagan HAR BIR dori. name: dori nomi matndagidek. dose: miqdor va birlik ("20 mg"). how: kuniga necha marta, qachon. duration: necha kun ("14 kun", "doimiy"). Bemor oldin ichgan dori bu yerga KIRMAYDI.
tests_ordered: shifokor buyurgan tahlil va tekshiruvlar.
plan: rejim va maslahatlar (dorilarsiz).
next_visit: qachon qayta kelish.
icd10: tashxisning MKB-10 kodi, bilmasang "".
O'zbek tilida, lotin yozuvida yoz."""
EX=("salom, nima bezovta qilyapti? 4 kundan beri burnim bitgan, tomog'im qichiydi. analgin ichib yurdim. ko'rdim, burun shilliq qavati shishgan. bosim 125 ga 80. bu allergik rinit. loratadin 10 mg, kuniga 1 marta kechqurun, 12 kun. mometazon 50 mikrogramm, har burunga 2 marta, 1 oy. changdan saqlaning. qon tahlili topshiring. 2 haftadan keyin keling.",
{"complaint":"Burun bitishi, tomoq qichishi","history":"4 kundan beri. O'zi analgin ichgan","examination":"Burun shilliq qavati shishgan. Bosim 125/80","diagnosis":"Allergik rinit","plan":"- Changdan saqlanish","next_visit":"2 haftadan keyin","medications":[{"name":"Loratadin","dose":"10 mg","how":"kuniga 1 marta, kechqurun","duration":"12 kun"},{"name":"Mometazon","dose":"50 mikrogramm","how":"har burunga 2 marta","duration":"1 oy"}],"tests_ordered":["Qon tahlili"],"allergies":"","icd10":"J30.4"})
def ask(t,v,model):
    ms=[dict(role="system",content=SYS)]
    if v!="oddiy": ms+=[dict(role="user",content=EX[0]),dict(role="assistant",content=json.dumps(EX[1],ensure_ascii=False))]
    ms.append(dict(role="user",content=t))
    b=dict(model=model,stream=False,think=False,format=SCH,keep_alive="10m",options=dict(temperature=0,num_ctx=4096,num_predict=1200),messages=ms)
    r=json.loads(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/chat",json.dumps(b).encode(),{"Content-Type":"application/json"}),timeout=600).read())
    return json.loads(r["message"]["content"])
num=lambda x:re.findall(r"\d+(?:\.\d+)?",re.sub(r"\bbir\b","1",(x or "").lower()).replace(",","."))
from core.services.drug_check import suggest,_key
def score(s,d):
    bad=[]; c=dict(meds=len(s["meds"]),dose=0,name=0,dur=0,durn=sum(bool(m[2]) for m in s["meds"]),extra=0,dx=0,vit=0,vitn=len(s["vit"]))
    left=list(d["medications"])
    for n,ds,du in s["meds"]:
        g=next((x for x in left if _key(x["name"])==_key(n) or n in suggest(x["name"]) or _key(x["name"])[:4]==_key(n)[:4]),None)
        if not g: bad.append(f"{n} YO'Q"); continue
        left.remove(g); c["name"]+=1
        if num(g["dose"])[:1]==[ds]: c["dose"]+=1
        else: bad.append(f"{n} doza {g['dose']!r}/{ds}")
        if du: 
            if num(g["duration"])[:1]==[du]: c["dur"]+=1
            else: bad.append(f"{n} muddat {g['duration']!r}/{du}")
    c["extra"]=len(left); bad+=[f"ORTIQCHA {x['name']} {x['dose']}" for x in left]
    dx=d["diagnosis"].lower().replace("ʻ","'"); ok=(s["dx"] in dx) if s["dx"] else not dx.strip()
    if s.get("guess") and "taxmin" not in dx: ok=False
    if not s.get("guess") and "taxmin" in dx: ok=False
    c["dx"]=int(ok); bad+=[] if ok else [f"tashxis {d['diagnosis']!r}"]
    v=d["vitals"]; c["vit"]=sum(v[a].startswith(b) for a,b in s["vit"].items()); 
    if c["vit"]<c["vitn"]: bad.append(f"o'lchov {v}")
    return c,bad
if __name__=="__main__":
    v,part=sys.argv[1:3]; model=sys.argv[3] if len(sys.argv)>3 else "gemma4:e2b"
    ss=(S if part in("dev","all") else [])+(H if part in("held","all") else []); T={}; out={}; sec=[]
    ask(digits_text("salom"),v,model)
    for s in ss:
        t0=time.perf_counter(); x=digits_text(s["t"]) if v!="xom" else s["t"]
        try: d=ask(x,v,model)
        except ValueError: d={**{k:"" for k in F},"medications":[],"tests_ordered":[],"icd10":""}
        d["vitals"]=find_vitals(digits_text(s["t"])); sec.append(time.perf_counter()-t0); out[s["id"]]=d
        c,bad=score(s,d); grp="held" if s["id"][0]=="h" else "dev"
        for k,n in c.items(): T.setdefault(grp,{}).setdefault(k,0); T[grp][k]+=n
        T[grp]["n"]=T[grp].get("n",0)+1; print(s["id"],round(sec[-1],1),"s",bad or "ok",d["icd10"],"|",d["diagnosis"],flush=True)
    for g,c in T.items(): print(f"### {model} {v} {g}: dori topildi {c['name']}/{c['meds']} | doza {c['dose']}/{c['meds']} | muddat {c['dur']}/{c['durn']} | ortiqcha {c['extra']} | tashxis {c['dx']}/{c['n']} | o'lchov {c['vit']}/{c['vitn']}")
    print("o'rtacha",round(sum(sec)/len(sec),1),"s"); json.dump(out,open(f"D:/qabul_model/fill_{v}_{model.replace(':','_').replace('/','_')}.json","w",encoding="utf-8"),ensure_ascii=False,indent=1)
