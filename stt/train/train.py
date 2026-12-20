import sys,json,time,random,re,subprocess,torch,numpy as np,av
from transformers import WhisperForConditionalGeneration as W,WhisperProcessor
from peft import LoraConfig,get_peft_model
MODE=sys.argv[1]   # smoke | train
M="D:/qabul_model/kotib"; pr=WhisperProcessor.from_pretrained(M); pr.tokenizer.set_prefix_tokens(language="uz",task="transcribe")
torch.manual_seed(0); rnd=random.Random(0); ng=np.random.default_rng(0)
def load(f):
    c=av.open(f); r=av.AudioResampler("s16","mono",16000); o=[x.to_ndarray()[0] for fr in c.decode(audio=0) for x in r.resample(fr)]; o+=[x.to_ndarray()[0] for x in r.resample(None)]
    return np.concatenate(o).astype(np.float32)/32768
def noise(a,db):   # pushti shovqin
    f=np.fft.rfft(ng.standard_normal(len(a))); f/=np.sqrt(np.maximum(np.arange(len(f)),1)); x=np.fft.irfft(f,len(a)).astype(np.float32)
    return a+x*np.sqrt((a**2).mean()/(x**2).mean())*10**(-db/20)
m=W.from_pretrained(M,dtype=torch.float16).to("cuda"); m.config.use_cache=False
def lora(scope):
    t=r".*decoder.*\.(q_proj|v_proj)" if scope=="dec" else r".*\.(q_proj|v_proj)"
    p=get_peft_model(m,LoraConfig(r=16,lora_alpha=32,lora_dropout=.05,target_modules=t))
    for x in p.parameters():
        if x.requires_grad: x.data=x.data.float()
    return p
def loss_of(p,feats,texts):
    L=pr.tokenizer(texts,padding=True,return_tensors="pt"); y=L.input_ids.masked_fill(L.attention_mask==0,-100).to("cuda")
    if (y[:,0]==m.config.decoder_start_token_id).all(): y=y[:,1:]
    with torch.autocast("cuda",dtype=torch.float16): return p(input_features=feats.to("cuda",torch.float16),labels=y).loss
mel=lambda xs:pr(xs,sampling_rate=16000,return_tensors="pt").input_features
if MODE=="smoke":
    p=lora(sys.argv[2])
    if sys.argv[2]=="all": p.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant":False})
    p.train(); o=torch.optim.AdamW([x for x in p.parameters() if x.requires_grad],1e-4); s=torch.amp.GradScaler()
    f=mel([ng.standard_normal(16000*25).astype(np.float32)*.01]*int(sys.argv[3])); tx=["omeprazol yigirma mg kuniga bir marta "*8]*len(f)
    for i in range(5):
        if i==1: torch.cuda.synchronize(); t=time.time()
        l=loss_of(p,f,tx); s.scale(l).backward(); s.step(o); s.update(); o.zero_grad()
    torch.cuda.synchronize(); print("O'LCHOV",sys.argv[2:],"loss",round(l.item(),2),"VRAM max MB",round(torch.cuda.max_memory_reserved()/2**20),"s/namuna",round((time.time()-t)/4/len(f),2)); sys.exit()
sys.path.insert(0,"C:/www/hakaton")
from core.services.drug_check import _key
import soundfile as sf
import os
from core.services.number_text import digits_text,find_vitals
J=json.load(open(os.getenv("DATA","data.json"),encoding="utf-8")); rows=J["rows"]; A={r["id"]:load(f"wav/{r['id']}.mp3") for r in rows}
DR=[x.strip() for l in open("C:/www/hakaton/core/data/dorilar.txt",encoding="utf-8") if not l.startswith("#") for x in l.split(",") if x.strip()]
def gen(q,xs,bs=8):
    o=[]
    for i in range(0,len(xs),bs):
        z=pr(xs[i:i+bs],sampling_rate=16000,return_tensors="pt",return_attention_mask=True)
        with torch.inference_mode(): g=q.generate(z.input_features.to("cuda",torch.float16),attention_mask=z.attention_mask.to("cuda"),language="uz",task="transcribe",num_beams=1)
        o+=[t.strip() for t in pr.batch_decode(g,skip_special_tokens=True)]
    return o
def norm(t): return re.sub(r"[^\w' ]"," ",re.sub("[‘’ʻʼ`´]","'",re.sub(r"milligramm?","mg",t.lower()))).split()
def ed(a,b):
    p=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        c=[i]
        for j,y in enumerate(b,1): c.append(min(p[j]+1,c[j-1]+1,p[j-1]+(x!=y)))
        p=c
    return p[-1]
def parts(a,mx=28):
    if len(a)<=mx*16000: return [a]
    c=len(a)//2; w=3200; b=min(range(c-64000,c+64000,w),key=lambda i:float(np.abs(a[i:i+w]).mean()))+w//2
    return parts(a[:b])+parts(a[b:])
T="D:/qabul_model/tts/"; global_ng=ng
def evaluate(name,q):
    global ng
    q.eval(); q.config.use_cache=True; ng=np.random.default_rng(99); out={}
    for k in ("toza","shovqin"):
        rs=[r for r in rows if r["set"]=="test_olchov"]
        if not rs: break
        h=gen(q,[A[r["id"]] if k=="toza" else noise(A[r["id"]],10) for r in rs]); ok=al=0
        for r,t in zip(rs,h):
            a,b=find_vitals(digits_text(r["text"])),find_vitals(digits_text(t.lower()))
            for x,y in a.items():
                if y: al+=1; ok+=b[x]==y
        out["olchov_"+k]=[[r["text"],t] for r,t in zip(rs,h)]; print(f"NATIJA {name:7} o'lchovlar    {k:8} {ok}/{al}",flush=True)
    for st in ("test_tanish","test_yangi"):
        rs=[r for r in rows if r["set"]==st]
        for k in ("toza","shovqin"):
            h=gen(q,[A[r["id"]] if k=="toza" else noise(A[r["id"]],10) for r in rs]); hit=e=n=0
            for r,t in zip(rs,h):
                w=[d for d in DR if re.search(r"(?<!\w)"+re.escape(d.lower())+r"(?!\w)",r["text"])]
                d=max(w,key=len); hit+=_key(d) in _key(t.replace(" ","")); x=norm(r["text"]); e+=ed(x,norm(t)); n+=len(x)
            out[f"{st}_{k}"]=[[r["text"],t] for r,t in zip(rs,h)]; print(f"NATIJA {name:7} {st:12} {k:8} dori nomi {hit}/{len(rs)} | so'z xatosi {100*e/n:.1f} %",flush=True)
    res={}
    for k in "sn":
        for i in range(1,7): res[f"{k}{i}"]=dict(text=" ".join(gen(q,parts(sf.read(f"{T}{k}{i}.wav",dtype="float32")[0]),2)))
    json.dump(res,open(f"D:/qabul_model/kotib_t_{name}.json","w",encoding="utf-8"),ensure_ascii=False,indent=1); json.dump(out,open(f"out_{name}.json","w",encoding="utf-8"),ensure_ascii=False,indent=1)
if MODE=="base": evaluate("asl",m); sys.exit()
if MODE=="eval":
    from peft import PeftModel
    evaluate(sys.argv[3],PeftModel.from_pretrained(m,sys.argv[2]).merge_and_unload().half()); sys.exit()
TAG=sys.argv[3] if len(sys.argv)>3 else sys.argv[2]
scope=sys.argv[2]; p=lora(scope)
if scope=="all": p.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant":False})
tr=[r for r in rows if r["set"]=="train"]
for r in tr: r["text"]=re.sub(r"(?<=\w) (ni|ning|dan)(?!\w)",r"\1",r["text"])   # "insulin ni" deb o'rgatib qo'ymaslik
P=[x for x in p.parameters() if x.requires_grad]; EP=4; AC=4
def batches():
    rnd.shuffle(tr); cur=[]; ln=0
    for r in tr:
        a=A[r["id"]]
        if cur and (len(cur)==3 or ln+len(a)>26*16000): yield cur; cur=[]; ln=0
        cur.append(r); ln+=len(a)+6400
    if cur: yield cur
opt=torch.optim.AdamW(P,2e-4,weight_decay=.01); sc=torch.amp.GradScaler(); total=EP*len(list(batches()))//AC; step=0; t0=time.time(); p.train()
sch=torch.optim.lr_scheduler.LambdaLR(opt,lambda s:min(1,(s+1)/20)*max(.05,1-s/max(1,total)))
for ep in range(EP):
    ls=[]
    for i,b in enumerate(batches()):
        a=np.concatenate([np.concatenate([A[r["id"]],np.zeros(int(rnd.uniform(.1,.4)*16000),np.float32)]) for r in b])
        if rnd.random()<.5: a=noise(a,rnd.uniform(6,20))
        l=loss_of(p,mel([a]),[" ".join(r["text"] for r in b)]); ls.append(l.item()); sc.scale(l/AC).backward()
        if (i+1)%AC==0: sc.unscale_(opt); torch.nn.utils.clip_grad_norm_(P,1.0); sc.step(opt); sc.update(); opt.zero_grad(); sch.step(); step+=1
    print(f"{scope} davr {ep+1}/{EP} xato {np.mean(ls):.3f} {time.time()-t0:.0f} s VRAM {torch.cuda.max_memory_reserved()>>20} MB",flush=True)
p.save_pretrained(f"lora_{TAG}"); p.gradient_checkpointing_disable() if scope=="all" else None
evaluate(TAG,p.merge_and_unload().half())
