# Barcha modellar uchun bitta hisoblagich: matn lotinga o'giriladi, so'z xatosi + dori dozalari/o'lchov sonlari matnda bormi
import re,json,sys,types,os
sys.path.insert(0,"C:/www/hakaton")
for n in("core","core.services"):
    m=types.ModuleType(n);m.__path__=["C:/www/hakaton/"+n.replace(".","/")];sys.modules[n]=m
from core.services.sinov import SCENARIOS
T="D:/qabul_model/tts/"
src=open(T+"wer.py",encoding="utf-8").read().split('for k in "sn":')[0]; g={"re":re,"json":json}; exec(src[src.index("U=dict("):],g); norm,ed=g["norm"],g["ed"]
K=dict(zip("абвгдежзийклмнопрстуфхцчшъыьэқғҳўё",["a","b","v","g","d","e","j","z","i","y","k","l","m","n","o","p","r","s","t","u","f","x","s","ch","sh","'","i","","e","q","g'","h","o'","yo"])); K.update({"ю":"yu","я":"ya","і":"i","є":"e","ї":"i","щ":"sh"})
tr=lambda t:"".join(K.get(c,c) for c in t.lower()); nap=lambda L:[x.replace("'","") for x in L]
P="D:/qabul_model/"; L=lambda f:json.load(open(f,encoding="utf-8"))
M={"gemini":(L(T+"res.json"),"transcript_raw")}
for n,f in(("gemma4:e2b","gemma_res.json"),("omniASR 1B","omni_res.json"),("Qwen3-ASR uz","qwen_res.json"),("T asl","kotib_t_asl.json"),("T dec2","kotib_t_dec2.json"),("T d3_100","kotib_t_d3_100.json"),("T d3_50","kotib_t_d3_50.json"),("T a50","kotib_t_a50.json"),("T all","kotib_t_all.json"),("T dec","kotib_t_dec.json"),("Kotib","kotib_res.json"),("K beam5","kotib_v_beam5.json"),("K prompt","kotib_v_prompt.json"),("K beam+pr","kotib_v_beam5_prompt.json")):
    if os.path.exists(P+f): M[n]=(L(P+f),"text")
nums=lambda w:[x for x in w if x.isdigit()]
for nm,(D,key) in M.items():
    for k in "sn":
        E=E2=N=ok=tot=0
        for s in SCENARIOS:
            a=norm("\n".join(t for _,t in s["lines"]),1); b=norm(tr(D[f"{k}{s['id']}"][key]),1); E+=ed(a,b)[0]; E2+=ed(nap(a),nap(b))[0]; N+=len(a)
            left=nums(b)
            for x in nums(a):
                tot+=1
                if x in left: left.remove(x); ok+=1
        print(f"{nm:14}{k} so'z xatosi {100*E/N:5.1f} % | apostrofsiz {100*E2/N:5.1f} % | to'g'ri sonlar {ok}/{tot}")
