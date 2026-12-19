# Sun'iy tibbiy gaplar (bemor ma'lumoti yo'q) -> ovoz. Sinov shablonlari va "held" dorilar o'qitishga KIRMAYDI.
import random,json,asyncio,re,os,edge_tts
R=random.Random(7)
D=[x.strip() for l in open("C:/www/hakaton/core/data/dorilar.txt",encoding="utf-8") if not l.startswith("#") for x in l.split(",") if x.strip()]
SC={"Omeprazol","Amlodipin","Amoksitsillin","Paratsetamol","Metformin","Ambroksol","Setirizin","Lizinopril"}
rest=[d for d in D if d not in SC]; R.shuffle(rest); held=sorted(SC)+rest[:60]; train=rest[60:]
W={1:"bir",2:"ikki",3:"uch",4:"to'rt",5:"besh",6:"olti",7:"yetti",10:"o'n",12:"o'n ikki",14:"o'n to'rt",15:"o'n besh",20:"yigirma",25:"yigirma besh",30:"o'ttiz",40:"qirq",50:"ellik",75:"yetmish besh",80:"sakson",100:"yuz",125:"yuz yigirma besh",150:"yuz ellik",200:"ikki yuz",250:"ikki yuz ellik",400:"to'rt yuz",500:"besh yuz",850:"sakkiz yuz ellik",1000:"bir ming"}
dose=lambda:W[R.choice([5,10,15,20,25,40,50,75,80,100,125,150,200,250,400,500,850,1000])]; n=lambda:W[R.choice([1,2,3])]; days=lambda:W[R.choice([3,5,7,10,14,15,20,30])]
TR=["{d} {m} milligramm, kuniga {n} marta, {k} kun iching.","Sizga {d} yozib beraman, {m} milligrammdan kuniga {n} mahal.","{d} {m} milligramm ertalab och qoringa, {k} kun davomida.","Kechqurun uxlashdan oldin {d}, {m} milligramm qabul qiling.","Oldin {d} ichganmisiz, foydasi bo'lganmi?","{d} va {e} birga buyuraman, {k} kundan keyin ko'rsating.","{d} ni to'xtatamiz, o'rniga {e} {m} milligramm boshlaymiz.","Uyda {d} ichib yuribman, yordam bermayapti.","{d} tabletkasini ovqatdan keyin {n} tadan, {k} kun.","Allergiya bo'lsa {d} ni darhol to'xtating.","Davolash: {d} {m} milligramm, {e} {m2} milligramm, kuniga {n} martadan."]
TE=["Tavsiya qilaman: {d}, bir martada {m} milligramm, jami {k} kun.","Bugundan {d} boshlang, {m} milligrammdan sutkasiga {n} marta.","Dorixonadan {d} oling, {k} kunga yetadi."]
G=["Qachondan beri bezovta qilyapti, og'riq qayerda kuchliroq?","Qon tahlili va siydik tahlilini topshirib keling.","Nafas oling, chuqurroq, endi nafasni ushlab turing.","Bosim yuz o'ttiz ga sakson besh, puls yetmish olti.","Ko'p suv iching, sho'r va yog'li ovqatni kamaytiring.","Ikki haftadan keyin qayta ko'rikka keling.","Boshim aylanadi, ko'nglim ayniydi, kechasi uxlay olmayman.","Harorat o'ttiz sakkiz butun uch, tomoq qizargan.","Yurak urishi bir maromda, o'pkada xirillash yo'q.","Ahvolingiz og'irlashsa, darhol tez yordam chaqiring."]
def say(t,ds,i):
    d=ds[i%len(ds)]; return t.format(d=d,e=R.choice(ds),m=dose(),m2=dose(),n=n(),k=days())
def lab(t): return re.sub(r"milligramm","mg",t).lower()
S=[]; i=0
for rep in range(2):
    R.shuffle(train)
    for d in train: S.append(("train",say(R.choice(TR),[d],0) if "{e}" not in (x:=R.choice(TR)) else x.format(d=d,e=R.choice(train),m=dose(),m2=dose(),n=n(),k=days())))
S+=[("train",g) for g in G*6]
S+=[("test_tanish",say(R.choice(TE),[d],0)) for d in R.sample(train,60)]+[("test_yangi",say(R.choice(TE),[d],0)) for d in held]
rows=[]
for j,(g,t) in enumerate(S): rows.append(dict(id=j,set=g,say=t,text=lab(t),voice=R.choice(["uz-UZ-SardorNeural","uz-UZ-MadinaNeural"]),rate=f"{R.choice([-15,-5,0,10,20,30]):+d}%",pitch=f"{R.choice([-20,-8,0,8,20]):+d}Hz"))
sem=asyncio.Semaphore(6); bad=[]
async def one(r):
    f=f"wav/{r['id']}.mp3"
    if os.path.exists(f) and os.path.getsize(f)>1000: return
    async with sem:
        for a in range(4):
            try: await edge_tts.Communicate(r["say"],r["voice"],rate=r["rate"],pitch=r["pitch"]).save(f); return
            except Exception as e: err=type(e).__name__; await asyncio.sleep(2*(a+1))
        bad.append((r["id"],err))
async def main(): await asyncio.gather(*[one(r) for r in rows])
asyncio.run(main()); b={x[0] for x in bad}; rows=[r for r in rows if r["id"] not in b]
json.dump(dict(rows=rows,held=held),open("data.json","w",encoding="utf-8"),ensure_ascii=False,indent=0)
from collections import Counter; print(Counter(r["set"] for r in rows),"xato",len(bad),bad[:3],"o'qitiladigan dori",len(train),"yangi",len(held))
