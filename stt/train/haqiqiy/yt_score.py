import re,json,glob,os,sys
src=open("../score.py",encoding="utf-8").read().split('P="D:')[0]; exec(src)
def ref(f):
    o=[]
    for l in open(f,encoding="utf-8"):
        l=l.strip()
        if l and "-->" not in l and not l.startswith(("WEBVTT","Kind","Language")): o.append(l)
    return re.sub(r"[ʻʼ‘’`]","'"," ".join(o))
A,B=[json.load(open(f"res_{n}.json",encoding="utf-8")) for n in("kotib","kotib_tibbiy2")]
if __name__=="__main__":
    tot=[0,0,0]
    for k in A:
        f=f"subs/{k}.uz.vtt"
        if not os.path.exists(f): continue
        r=nap(norm(ref(f),1)); row=[]
        for j,D in enumerate((A,B)):
            h=nap(norm(tr(re.sub(r"[ʻʼ‘’`]","'"," ".join(D[k]))),1)); e=ed(r,h)[0]; tot[j]+=e; row.append(100*e/len(r))
        tot[2]+=len(r); print(k,len(r),"so'z | asl %.1f %% | o'qitilgan %.1f %%"%tuple(row))
    if tot[2]: print("JAMI",tot[2],"asl %.1f | o'qitilgan %.1f"%(100*tot[0]/tot[2],100*tot[1]/tot[2]))
