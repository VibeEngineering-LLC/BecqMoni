import sys, tracemalloc
sys.stdout.reconfigure(encoding='utf-8')
# model of reader.py:140-143: seen.setdefault((session, sequence), index)
N = 1_000_000
tracemalloc.start()
seen = {}
for i in range(N):
    seen.setdefault((1, i), i)
cur, peak = tracemalloc.get_traced_memory()
per = cur / N
print("python bytes/entry", round(per, 1))
R = 31_536_000
print("year GiB python", round(per * R / 2**30, 2), "C# 28B", round(28 * R / 2**30, 2), "Java 74.7B", round(74.7 * R / 2**30, 2))
