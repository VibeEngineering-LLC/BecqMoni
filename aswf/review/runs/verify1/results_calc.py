import sys, math
sys.stdout.reconfigure(encoding='utf-8')
# numbers copied from aswf/RESULTS.md:15-20,24
rows=[("v6",82,8192,1383804,271792,313703,34327),("txt",6620,8192,108706523,2333131,2902197,65906),
("a495",495,1024,545364,37421,75715,4594),("a2217",2217,1024,5791944,1689251,1844619,4572),
("i22200",22200,1024,26389419,1112750,2356413,423),("i641",641,1024,1142422,361586,397955,433)]
ti=sum(r[3] for r in rows); to=sum(r[5] for r in rows)
print("total",ti,to,round(ti/to,3))
txt=rows[1]; print("txt share",round(txt[3]/ti,4))
print("no txt",round((ti-txt[3])/(to-txt[5]),3))
g=math.exp(sum(math.log(r[3]/r[5]) for r in rows)/6); print("geomean",round(g,3))
for r in rows:
    R,N=r[1],r[2]; u16=2*R*N
    Xsum=r[5]-r[6]-40-56*R-r[4]
    print(r[0],"ratio",round(r[3]/r[5],3),"u16/v7",round(u16/r[5],2),"X/row",Xsum/R)
du=sum(2*r[1]*r[2] for r in rows); print("u16 total/v7",round(du/to,2), "no txt", round((du-2*6620*8192)/(to-txt[5]),2))
R=31536000; print("year R",R,"index",8*R,round(8*R/2**20,1),"MiB; 48B hdr",48*R,round(48*R/2**30,2),"GiB")
print("int32 limit per-channel rate over a year", round((2**31-1)/R,2), "68.1*R=",int(68.1*R*1000)//1000)
