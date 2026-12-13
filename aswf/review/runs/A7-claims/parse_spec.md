# Спека: parse.py — независимый парсер файлов .aswf (ASWF 7)

Python 3, только стандартная библиотека (sys, struct, json, zlib). Первая строка после импортов: `sys.stdout.reconfigure(encoding='utf-8')`.
Никаких внешних модулей. Скрипт читает файлы, пути передаются в argv.

## Функции

`crc(b) -> int`: `zlib.crc32(b) & 0xffffffff`.

`decode(code, p: bytes, n: int) -> list[int]` — распаковка спектра строки:
- code 0: assert len(p)==0, вернуть n нулей.
- code 1/2/4: assert len(p)==code*n; struct.unpack '<{n}B' / '<{n}H' / '<{n}I'.
- code 64 (G64): цикл по группам, m=min(64, n-i). Читается байт-дескриптор d:
  - d==0: m нулей.
  - d in (1,2,4,8,16,32): L=(m*d+7)//8 байт, целое little-endian blk; значение j = (blk >> (j*d)) & ((1<<d)-1), j=0..m-1.
  - 129<=d<=128+m: группа из m нулей; k=d-128 записей; каждая запись байт e: j=e&63, v=(e>>6)+1; assert j>last and j<m (last стартует -1); если v==4, то v = следующий u32 LE и assert v>=4; g[j]=v.
  - иначе raise ValueError.
  - в конце assert, что все байты p исчерпаны ровно.
- иначе raise ValueError.

`parse(path) -> dict`:
- b = весь файл; F=len(b); assert b[:4]==b'ASW7'.
- struct.unpack_from('<HHIHBBIIII', b, 4) -> major, minor, J, N0, B, z, mask, z2, crcL, H.
- js=b[32:32+J]; assert crc(b[:28]+js)==H; meta=json.loads(js.decode('utf-8')).
- N0e = 65536 если N0==0 и (mask & 1), иначе N0. L=4*N0e*B; A=32+J+L.
- assert crc(b[32+J:A])==crcL или (B==0 и crcL==0).
- end=b[F-40:]; assert end[:4]==b'END7' и crc(end[:36])==u32 LE по смещению 36 в end.
- R,I = '<QQ' по смещению 8 в end; icrc,Hc='<II' по смещению 24; assert Hc==H; assert crc(b[I:F-40])==icrc и F-40-I==8*R.
- offs = '<{R}Q' по смещению I.
- grids = meta.get('grids', {}).
- Для каждой строки k со смещением o: assert b[o:o+4]==b'ROW7'; struct.unpack_from('<IQqQIIBBH', b, o+4) -> S,i,t,d,sess,seq,code,grid,X. nxt = offs[k+1] если есть, иначе I; assert o+S==nxt и i==k; assert crc(b[o:o+S-4]) == u32 LE по o+S-4.
  P=S-48-X; pay=b[o+44:o+44+P]; tlv=b[o+44+P:o+44+P+X].
  Разбор TLV в dict tl: пока q<X: tag,ln='<HH' по q; tl[tag]=tlv[q+4:q+4+ln]; q+=4+ln.
  n: grid==0 -> N0e; grid==255 -> u32 LE из начала tl[0x8009]; иначе grids[str(grid)]['channels'].
  c=decode(code,pay,n). Добавить в rows dict(off=o,S=S,P=P,X=X,code=code,grid=grid,n=n,sum=sum(c),counts=c,t=t,d=d,sess=sess,seq=seq,tags=sorted(tl)).
- Вернуть dict(F,major,minor,J,N0=N0e,B,mask,A,R,I,meta,rows).

## main (`if __name__=='__main__':`)
Для каждого пути из argv[1:]: r=parse(p); печать строки
`== <имя файла> F .. minor .. mask .. N0 .. B .. A .. R .. I ..`,
затем на каждую строку: `row k off .. S .. code .. grid .. N .. P .. X .. sum .. max .. tags [hex] sess/seq .. .. d ..`,
затем ` TOTAL <сумма sum по строкам> overhead_bytes <F - сумма P>`.
