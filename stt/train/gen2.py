# 2-bosqich: data.json ga o'lchov va oddiy gaplar qo'shiladi. Sinov shablonlari (TEV) o'qitishga KIRMAYDI.
import random,json,asyncio,os,re,edge_tts
R=random.Random(21); J=json.load(open("data.json",encoding="utf-8")); rows=J["rows"]
O=["","bir","ikki","uch","to'rt","besh","olti","yetti","sakkiz","to'qqiz"]; T=["","o'n","yigirma","o'ttiz","qirq","ellik","oltmish","yetmish","sakson","to'qson"]
def w(n): return " ".join(x for x in ((("bir yuz" if R.random()<.6 else "yuz") if n//100==1 else O[n//100]+" yuz") if n>99 else "",T[n%100//10],O[n%10]) if x)
def v(): return dict(s=w(R.randrange(90,200,5)),i=w(R.randrange(55,115,5)),p=w(R.randint(52,125)),t=w(R.choice([36,37,38,39])),b=O[R.randint(1,9)],o=w(R.randint(86,99)),kg=w(R.randint(45,120)),sm=w(R.randint(148,192)),r=w(R.randint(14,28)))
TRV=["Bosim {s} ga {i}.","Bosimingiz {s} ga {i}, biroz yuqori.","Hozir bosim {s} ga {i}, puls {p}.","Qon bosimi {s} ga {i} chiqdi.","Bosimni o'lchadim, {s} ga {i}.","Puls {p}, bir maromda.","Puls bir daqiqada {p} ta.","Harorat {t} butun {b}.","Harorat {t} butun {b}, tomoq qizargan.","Isitma {t} butun {b} gacha ko'tarilgan.","Saturatsiya {o} foiz.","Saturatsiya {o}, nafas soni {r}.","Vazn {kg} kilogramm, bo'yi {sm} santimetr.","Vazningiz {kg} kilogramm ekan.","Bosim {s} ga {i}, harorat {t} butun {b}, saturatsiya {o}.","Yurak tonlari aniq, bosim {s} ga {i}.","Och qoringa qand {b} butun {b}."]
TEV=["Ko'rikda bosim {s} ga {i} bo'ldi, puls {p} ta.","Mana, bosim {s} ga {i}, harorat esa {t} butun {b}.","Puls {p}, saturatsiya {o}, vazn {kg} kilogramm."]
GG=["Tomog'im og'riyapti, yutinishim qiyin.","Ikki kundan beri ichim ketyapti, qorin burab og'riydi.","Yo'talim quruq, kechasi kuchayadi.","Belim og'rib, oyog'imga beradi.","Qulog'im shang'illayapti, yaxshi eshitmayapman.","Ishtaham yo'q, tez charchab qolyapman.","Ko'krak qafasi rentgenini qilib keling.","Elektrokardiogramma normada, xavotirga o'rin yo'q.","Bolaning emlashlari to'liqmi?","Operatsiya bo'lganmisiz, surunkali kasallik bormi?","Og'ir narsa ko'tarmang, ko'proq dam oling.","Teringizda toshma qachon paydo bo'ldi?","Qorinni yumshoq qo'ying, bu yerda og'riydimi?","Jigar kattalashmagan, taloq paypaslanmaydi.","Shish yo'q, limfa tugunlari kattalashmagan.","Ertalab och qoringa kelib qon topshirasiz.","Ultratovush tekshiruvida o'zgarish topilmadi.","Chekasizmi, spirtli ichimlik ichasizmi?","Oilangizda qandli diabet bilan kasallanganlar bormi?","Kasallik varaqasi kerakmi?","Rahmat doktor, sog' bo'ling.","Keling, o'tiring, shikoyatingizni ayting.","Uyqum buzilgan, asabiylashyapman.","Siydik rangi o'zgarganmi, achishish bormi?"]
new=[("train",R.choice(TRV) if k>=len(TRV)*6 else TRV[k%len(TRV)]) for k in range(260)]+[("train",g) for g in GG*4]+[("test_olchov",TEV[k%3]) for k in range(75)]
i=max(r["id"] for r in rows)+1; N=[]
for g,t in new:
    s=t.format(**v()) if "{" in t else t
    N.append(dict(id=i,set=g,say=s,text=re.sub(r"kilogramm","kg",s).lower(),voice=R.choice(["uz-UZ-SardorNeural","uz-UZ-MadinaNeural"]),rate=f"{R.choice([-15,-5,0,10,20,30]):+d}%",pitch=f"{R.choice([-20,-8,0,8,20]):+d}Hz")); i+=1
sem=asyncio.Semaphore(6); bad=set()
async def one(r):
    f=f"wav/{r['id']}.mp3"
    if os.path.exists(f) and os.path.getsize(f)>1000: return
    async with sem:
        for a in range(4):
            try: await edge_tts.Communicate(r["say"],r["voice"],rate=r["rate"],pitch=r["pitch"]).save(f); return
            except Exception: await asyncio.sleep(2*(a+1))
        bad.add(r["id"])
async def main(): await asyncio.gather(*[one(r) for r in N])
asyncio.run(main()); rows+=[r for r in N if r["id"] not in bad]
json.dump(dict(rows=rows,held=J["held"]),open("data2.json","w",encoding="utf-8"),ensure_ascii=False,indent=0)
from collections import Counter; print(Counter(r["set"] for r in rows),"xato",len(bad)); print([r["text"] for r in N[:3]+N[-3:]])
