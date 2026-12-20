# O'qitilgan qismni kuchsizlantirib qo'shish (LoRA * a): haqiqiy YouTube ovozi + sun'iy sinovlar
import sys
AL=[float(x) for x in sys.argv[1:]]; sys.argv=["x","none"]
exec(open("train.py",encoding="utf-8").read().split('if MODE=="base"')[0])
import glob,gc; from peft import PeftModel
Y="D:/qabul_model/yt_ovoz/"; C={os.path.basename(f)[:-4]:parts(sf.read(f,dtype="float32")[0]) for f in sorted(glob.glob(Y+"sub/*.wav"))}
J0=[(k,i) for k in C for i in range(len(C[k]))]
for a in AL:
    m=None; gc.collect(); torch.cuda.empty_cache()
    m=W.from_pretrained(M,dtype=torch.float16).to("cuda"); q=PeftModel.from_pretrained(m,os.getenv("LORA","lora_dec2"))
    for n,x in q.named_parameters():
        if "lora_B" in n: x.data*=a
    q=q.merge_and_unload().half().eval(); nm=os.getenv("PRE","a")+str(int(a*100))
    h=gen(q,[C[k][i] for k,i in J0],4); R={k:[None]*len(v) for k,v in C.items()}
    for (k,i),t in zip(J0,h): R[k][i]=t
    json.dump(R,open(Y+f"sres_{nm}.json","w",encoding="utf-8"),ensure_ascii=False); print("real",nm,flush=True)
    evaluate(nm,q); del q
