# Как проверить результаты

В корне этой папки запустите следующий фрагмент в Python 3. Он воспроизводит четыре строки таблицы из README без сторонних пакетов. Шесть опытов с искусственным разрывом выделены отдельно. В итоговые медианы они не входят.

```python
import json
from pathlib import Path
from statistics import median

folder = Path("experiment-v2/computation")
def read(name):
    return json.loads((folder / name).read_text(encoding="utf-8"))

cases = read("scenarios.json")
null = read("null.json")["records"]
assert len(cases) == 159 and len(null) == 6
methods = ("fast", "slow", "gated")
for family in ("return_step", "permanent_step"):
    for amp in (0.1, 0.5):
        group = [x for x in cases if x["family"] == family
                 and x["amplitude"] == amp and not x["gap_control"]]
        assert len(group) == 9
        print(family, amp, [round(100 * median(
            x["methods"][m]["positive_added_counts_absorbed"] for x in group
        ), 1) for m in methods])
for m in methods:
    rows = [x["methods"][m] for x in null if x["kind"] == "evaluation"]
    print(m, sum(x["episodes"] for x in rows),
          sum(x["observed_bucket_hours"] for x in rows))
```

[Индивидуальные опыты](experiment-v2/computation/scenarios.json) · [Пуассоновская модель](experiment-v2/computation/null.json) · [Исходная запись](experiment-v2/computation/metrics.json) · [Проверки](experiment-v2/computation/checks.json) · [Случай на рисунке](experiment-v2/computation/case.json)

## Для повторения измерений с исходником

Полная проверка требует доступа к тому же файлу. Его SHA-256 равен `c363b3117a9d97e3f448b199323c64397f2e03d444ac05414072a7a7149a7c08`. Исходник, индивидуальные спектры и рабочие копии измерений не распространяются вместе с документацией.

1. Открыть снимок ASWF 7.4 через AswfReader.open_live в Python SDK. Воспроизведённый контроль чтения использовал Python 3.12.3. Учтены 218 624 опубликованные строки и ещё 209 целых проверенных строк. Частичных строк в конце нет.
2. Отнести каждую строку целиком к минуте по времени её окончания относительно конца первой строки. Суммировать длительности в секундах и отсчёты по 32 соседним каналам. Не создавать строки для пустых минут. Контрольные суммы составляют 96 357 047 отсчётов и 437 629,085024 с на 7 312 занятых минутах. Двенадцать разрывов определяются по разности номеров минут.
3. Применить [протокол](experiment-v2/PROTOCOL.md) с [заданными параметрами](experiment-v2/computation/parameters.json) и [уточнениями](experiment-v2/computation/code-contract.md). На первой четверти выбрана группа 8, каналы 256–287 при нумерации с нуля. На оставшихся 5 484 блоках прогноз доступен для 5 424. Параметры оценки не менялись при переходе к дополнительным записям.
4. Сопоставить идентификаторы опытов, суммы внесённых отсчётов, границы и парные показатели. Различия реализаций генератора и порядка случайных выборок могут менять конкретные числа. [Схема массивов](experiment-v2/computation/schema.json) описывает использованные представления. Локальный повтор с тем же вычислительным кодом дал идентичные массивы, включая положение пропущенных прогнозов.

По исходной записи можно сравнить ошибку прогноза. Частоту ложных эпизодов здесь можно пересчитать лишь для выбранной синтетической модели. При сравнении с абсолютными частотами на приборе потребуются отдельные проверенные отрицательные записи.
