# Ikkala Kotib bir xil YouTube parchalarida; bo'laklash dasturdagidek (parts)
import json,glob,os,time,torch,numpy as np,soundfile as sf
from transformers import WhisperForConditionalGeneration,WhisperProcessor
from concurrent.futures import ThreadPoolExecutor
def parts(a,mx=28):
    if len(a)<=mx*16000: return [a]
    c=len(a)//2; w=3200; b=min(range(c-64000,c+64000,w),key=lambda i:float(np.abs(a[i:i+w]).mean()))+w//2
    return parts(a[:b])+parts(a[b:])
C={os.path.basename(f)[:-4]:parts(sf.read(f,dtype="float32")[0]) for f in sorted(glob.glob("clip/*.wav"))}
J=[(k,i,x) for k,v in C.items() for i,x in enumerate(v)]; print(len(C),"ovoz",len(J),"bo'lak",round(sum(len(x) for _,_,x in J)/16000/60,1),"daqiqa",flush=True)
for nm in("kotib","kotib_tibbiy2"):
    M="D:/qabul_model/"+nm; pr=WhisperProcessor.from_pretrained(M); m=WhisperForConditionalGeneration.from_pretrained(M,dtype=torch.float16).to("cuda").eval()
    R={k:[None]*len(v) for k,v in C.items()}; t=time.time()
    for s in range(0,len(J),4):
        b=J[s:s+4]; i=pr([x for *_,x in b],sampling_rate=16000,return_tensors="pt",return_attention_mask=True)
        with torch.inference_mode(): g=m.generate(i.input_features.to("cuda",torch.float16),attention_mask=i.attention_mask.to("cuda"),language="uz",task="transcribe",num_beams=1)
        for (k,n,_),x in zip(b,pr.batch_decode(g,skip_special_tokens=True)): R[k][n]=x.strip()
    json.dump(R,open(f"res_{nm}.json","w",encoding="utf-8"),ensure_ascii=False,indent=1); print(nm,round(time.time()-t),"s",flush=True)
    del m; torch.cuda.empty_cache()
