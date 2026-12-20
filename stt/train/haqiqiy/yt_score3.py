# Haqiqiy ovoz: istalgancha modelni asl Kotib bilan solishtirish. so'z xatosi + bo'sh joysiz harf xatosi (qo'shimcha ajralishi ta'sir qilmaydi)
import sys,json,re,random
exec(open("yt_score.py",encoding="utf-8").read().split("A,B=")[0])
R=json.load(open("ref.json",encoding="utf-8"))
fx=lambda t:re.sub(r"[ʻʼ‘’`]","'",t); w=lambda t:nap(norm(tr(fx(t)),1)); N=["kotib"]+sys.argv[1:]
D={n:json.load(open(f"sres_{n}.json",encoding="utf-8")) for n in N}; r={k:w(v["ref"]) for k,v in R.items() if k in D["kotib"]}
e={n:{k:ed(r[k],w(" ".join(D[n][k])))[0] for k in r} for n in N}; T=sum(map(len,r.values())); c={n:{k:ed(list("".join(r[k])),list("".join(w(" ".join(D[n][k])))))[0] for k in r} for n in N}; TC=sum(len("".join(x)) for x in r.values())
for n in N:
    random.seed(1); K=list(r); d=sorted((lambda s:100*sum(e[n][k]-e["kotib"][k] for k in s)/sum(len(r[k]) for k in s))(random.choices(K,k=len(K))) for _ in range(4000))
    print(f"{n:14} so'z xatosi {100*sum(e[n].values())/T:5.2f} % | harf xatosi {100*sum(c[n].values())/TC:5.2f} % | asldan farq 95%: {d[100]:+.1f}..{d[3900]:+.1f} | yaxshi {sum(e[n][k]<e['kotib'][k] for k in r)} yomon {sum(e[n][k]>e['kotib'][k] for k in r)}")
