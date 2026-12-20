# Воспроизведение опыта со смесями

В основной таблице одна строка соответствует одному сочетанию условий и одному архиву. Поле truth содержит заданный состав, area — среднее число импульсов в главной линии за эпизод. Поля n, exact, extra и miss обозначают число опытов, точных ответов, ответов хотя бы с одной лишней меткой и ответов с пропуском. Один ответ может содержать оба вида ошибок. Для объединения архивов следует сложить числители и знаменатели по отдельности.

Варианты single, sum и time соответствуют раздельной проверке пиков, совместному разложению суммы и поиску временных профилей. В таблице stress.csv добавлен refit с повторной оценкой шкалы. Поле extra_Cs137 учитывает все ответы с ложной меткой Cs-137, включая ответы с другими ошибками.

| Условие | Что изменялось |
|---|---|
| blank | Только измеренный фон |
| solo | Один компонент |
| offset | Разнесённые максимумы |
| same | Совпадающие максимумы |
| steady | Равномерное распределение по 12 строкам |
| weak | Площадь второго компонента равна четверти area |
| radon | Только модельные добавки Pb-214 и Bi-214 |
| mismatch | Разнесённые максимумы с изменением отклика, шкалы и добавками Pb-214 и Bi-214 |
| shuffle | Перестановка строк offset вместе с фоном без повторной генерации |

Основной опыт содержит 56 800 модельных эпизодов без повторного учёта перестановок и пустого контроля. Число неперекрывающихся контрольных участков фона равно 25.

## Входные данные

Для точного повторения нужны исходные ASWF владельца. Измерения не входят в репозиторий. После чтения ASWF с проверкой контрольных сумм подготовить два архива NumPy в папке расчёта. В october.npz поле counts должно содержать первые 996 строк по 8192 канала, поле energy — следующий массив из 8192 элементов. В september.npz поля counts и seconds содержат суммы по 120 строкам до последней полной группы. Исходные counts представляют целые числа импульсов.

~~~python
import numpy as np
energy = np.polynomial.polynomial.polyval(np.arange(8192), [
    3.65433919686524, .410925651361521, 4.48813599969944e-5,
    -1.27668057645201e-8, 1.20234609621895e-12])
~~~

## Расчёт

Далее приведён текст исследовательского расчёта для NumPy 2.5.0 и SciPy 1.18.0. Сохранить блоки как run.py и stress.py в отдельной папке с входными данными. Команда python stress.py выполняет также основной расчёт. При повторном запуске файлы результатов в этой папке перезаписываются. В result.csv колонки 0–127 содержат числа ответов для каждого набора меток. Бит 0 соответствует первому элементу names. Публикуемая таблица summary.csv суммирует поля n, exact, extra и miss по первым пяти столбцам result.csv с заменой числовой маски на названия. Для рисунка с одним эпизодом взята первая реализация первой октябрьской группы для пары I-132 и Cs-137.

### run.py

~~~python
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np,csv
from scipy.special import ndtr
from pathlib import Path
rng=np.random.default_rng(61221)
a=np.load('october.npz')
b=np.load('september.npz')
x=a['energy']*1.017
j=np.arange(320,2369,8)
edges=(x[j]+x[j-1])/2
def group(y):
 return y[:,j[0]:j[-1]].reshape(len(y),-1,8).sum(2)
o=group(a['counts'])
s=group(b['counts'])*600/b['seconds'][:,None]
names=['Te-132','Xe-135','I-131','I-133','I-132','Cs-134','Cs-137']
lines=[[(228.16,1)],[(249.79,1),(608.19,.032)],[(364.49,1),(284.3,.075),(637,.088),(722.9,.022)],[(529.87,1),(875.3,.052)],[(667.72,1),(772.6,.766),(954.55,.178),(522.65,.162),(630.19,.135)],[(604.72,1),(795.86,.876),(569.33,.158),(563.25,.086),(801.95,.089)],[(661.66,1)],[(351.93,1),(295.22,.513),(242,.198)],[(609.31,1),(768.36,.107),(934.06,.066),(665.45,.032)]]
def peak(e,f=1,scale=1):
 w=np.interp(e,[235,346,598,1444],[26,38,58,79])
 return np.diff(ndtr((edges-e*scale)*2.355/(w*f)))
def shapes(f=1,scale=1,tilt=0):
 return np.array([sum(v*(e/L[0][0])**tilt*peak(e,f,scale) for e,v in L) for L in lines])
M=shapes()
noise=np.sqrt(o[:480].mean(0).clip(1))
def inverse(m):
 return np.linalg.pinv((m/noise).T)/noise
W=inverse(M)[:7]
U=np.array([inverse(np.vstack([peak(L[0][0]),M[7:]]))[0] for L in lines[:7]])
t=np.arange(12)
bank=np.array([np.ones(12)]+[np.exp(-.5*((t-h)/w)**2) for w in [1,2.5] for h in range(12)])
def window(z,i):
 return z[i+12:i+24]-z[i:i+12].mean(0)
train=np.stack([window(o,i) for i in range(457)])
bases=np.stack([window(o,i) for i in range(528,973,24)]+[window(s,i) for i in range(0,121,24)])
n=len(bases)
assert n==25
methods=['single','sum','time']
def project(X,k):
 return np.einsum('ht,ntj->nhj',bank if k==2 else bank[:1],X@(U if k==0 else W).T,optimize=True)
cal=[]
for k in range(3):
 v=project(train,k)
 mu=v.mean(0);sd=v.std(0)
 cut=np.quantile(((v-mu)/sd).max((1,2)),.95)
 cal.append((mu,sd,cut))
def predict(z,k):
 mu,sd,cut=cal[k]
 return (((project(z,k)-mu)/sd).max(1)>cut)@(1<<np.arange(7))
def mask(ids):return sum(1<<i for i in ids)
cases=[(0,1),(2,3),(4,6),(4,5),(5,6),(0,4),(2,4,6)]
rows=[]
def record(mode,ids,area,z,repeat):
 for k,name in enumerate(methods):
  pred=predict(z,k).reshape(n,repeat)
  for i,p in enumerate(pred):
   rows.append([mode,mask(ids),area,name,'oct' if i<19 else 'sep',i,repeat,int(sum(p==mask(ids))),int(sum((p&~mask(ids))!=0)),int(sum((p&mask(ids))!=mask(ids))),*np.bincount(p,minlength=128)])
record('blank',[],0,bases,1)
R=16
N=n*R
base=bases.repeat(R,axis=0)
def pulse(center,width):
 g=np.exp(-.5*((t-center)/width)**2)
 return g/g.sum()
for mode in ['offset','same','steady','mismatch','solo','radon','weak']:
 for ids in ([(i,) for i in range(7)] if mode=='solo' else [()] if mode=='radon' else cases):
  for area in ([1200,2400] if mode in ['solo','radon','weak'] else [600,1200,2400,4800]):
   amps=np.zeros((N,12,9))
   for i in range(N):
    centers=rng.permutation([2.1,8.6,5.4])+rng.uniform(-.6,.6,3)
    w=rng.uniform(.8,1.65)
    for h,q in enumerate(ids):
     g=np.ones(12)/12 if mode=='steady' else pulse(centers[0 if mode=='same' else h],w)
     amps[i,:,q]=g*area*(.25 if mode=='weak' and h==1 else 1)
    if mode in ['radon','mismatch']:
     amps[i,:,7]=pulse(5,2)*2400
     amps[i,:,8]=pulse(7,2)*1800 if mode=='mismatch' else pulse(7,2)*area
   if mode=='radon':amps[:,:,7]=pulse(5,2)*area
   model=shapes(1.12,1.009,-.65) if mode=='mismatch' else M
   z=base+rng.poisson(amps@model)
   record(mode,ids,area,z,R)
   if mode=='offset':
    record('shuffle',ids,area,z[:,[0,6,1,7,2,8,3,9,4,10,5,11]],R)
    if ids==(4,6) and area==2400:
     np.savez('example.npz',y=z[0]@W.T,true=amps[0],limits=[v[-1] for v in cal],pred=[predict(z[:1],k)[0] for k in range(3)])
with open('result.csv','w',newline='') as f:
 w=csv.writer(f);w.writerow(['mode','truth','area','method','archive','block','n','exact','extra','miss',*range(128)]);w.writerows(rows)
print('cuts',[float(r[-1]) for r in cal],len(rows))

~~~

### stress.py

~~~python
from run import *
rng=np.random.default_rng(441)
ids=(4,5)
jobs=[('base',1,1,0,False),('shift',1,1.009,0,False),('width',1.12,1,0,False),('tilt',1,1,-.65,False),('radon',1,1,0,True),('all',1.12,1.009,-.65,True)]
amps=np.zeros((N,12,9))
for i in range(N):
 centers=rng.permutation([2.1,8.6,5.4])+rng.uniform(-.6,.6,3)
 w=rng.uniform(.8,1.65)
 for h,q in enumerate(ids):amps[i,:,q]=2400*pulse(centers[h],w)
def refit(z):
 best=np.full(len(z),-np.inf)
 y=np.zeros((len(z),12,7))
 bestscale=np.zeros(len(z))
 for delta in np.arange(-5,6)*.0025:
  mat=shapes(scale=1+delta)
  coef=z@inverse(mat).T
  score=np.sum((coef@(mat/noise))**2,axis=(1,2))
  take=score>best
  y[take]=coef[take,:,:7];best[take]=score[take];bestscale[take]=delta
 return bank@y,bestscale
tr,_=refit(train)
avg=tr.mean(0);dev=tr.std(0)
thr=np.quantile(((tr-avg)/dev).max((1,2)),.95)
def corrected(z):
 proj,delta=refit(z)
 return (((proj-avg)/dev).max(1)>thr)@(1<<np.arange(7)),delta
print('control',sum(corrected(bases)[0]>0))
with open('stress.csv','w',newline='') as f:
 out=csv.writer(f);out.writerow(['change','method','exact','extra_Cs137','total'])
 for mode,width,shift,tilt,radon in jobs:
  a1=amps.copy()
  if radon:
   a1[:,:,7]=pulse(5,2)*2400
   a1[:,:,8]=pulse(7,2)*1800
  z=base+rng.poisson(a1@shapes(width,shift,tilt))
  for k in [1,2]:
   p=predict(z,k)
   out.writerow([mode,methods[k],sum(p==48),sum(p&64>0),N])
   print(mode,methods[k],sum(p==48),sum(p&64>0),N)
  p,delta=corrected(z)
  out.writerow([mode,'refit',sum(p==48),sum(p&64>0),N])
  print(mode,'refit',sum(p==48),sum(p&64>0),np.median(delta))
print(edges[[0,-1]])
~~~
