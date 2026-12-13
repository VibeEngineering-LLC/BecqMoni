import sys
sys.stdout.reconfigure(encoding='utf-8')
rows=[("v6",82,8192,1383804,271792,313703,4.41,34327,36),
("TXT",6620,8192,108706523,2333131,2902197,37.46,65906,20),
("A495",495,1024,545364,37421,75715,7.20,4594,None),
("A2217",2217,1024,5791944,1689251,1844619,3.14,4572,None),
("i22200",22200,1024,26389419,1112750,2356413,11.20,423,0),
("i641",641,1024,1142422,361586,397955,2.87,433,0)]
ti=sum(r[3] for r in rows); to=sum(r[5] for r in rows)
print("sum in",ti,"sum out",to,"ratio",round(ti/to,2),"rows",sum(r[1] for r in rows),"chvals",sum(r[1]*r[2] for r in rows))
for n,R,N,inp,p,out,rat,A,X in rows:
    xs = out-A-40-56*R-p
    print(n,"ratio",round(inp/out,2),"claimed",rat,"implied sum X",xs,"X/row",xs/R, "claimed X",X)
