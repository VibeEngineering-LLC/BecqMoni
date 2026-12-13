# A6-hostile. Враждебный и битый вход в читателях ASWF 7

Дата: 2026-12-13. Объект: клон `<BecqMoni@004aad3a>`, коммит 004aad3a7af992a1c446372a42258d3d162e3fba. Код из репозитория не запускался и не импортировался. Все цифры получены моими скриптами в `runs\A6-hostile\`.

## Объём

Читатели, которые я разобрал построчно:

- Python SDK: `aswf\sdk\python\aswf\reader.py` (152 строки), `_format.py` (242), `_g64.py` (80);
- Java/Android SDK: `aswf\sdk\java\src\main\java\aswf\AswfReader.java` (108), `Codec.java` (703);
- C# SDK: `aswf\sdk\csharp\Aswf.cs` (1191);
- пример `aswf\python\aswf7.py` (229);
- приложение: `BecquerelMonitor\Waterfall\AswfReader.cs`, `AswfLegacy.cs`, `AswfIndex.cs`.

Вывод по приложению. Читатель BecqMoni ASWF 7 вообще не читает: он требует сигнатуру `ASWF` (`BecquerelMonitor\Waterfall\AswfReader.cs:106`), и любой файл `ASW7` получает ошибку BadSignature. Её перехватывает общий `catch (Exception ex)` в `DocWaterfall.cs:456`. Поэтому враждебный ASWF 7 в приложении проявиться не может. Путь ASWF ≤6 ограничен по глубине JSON (`AtomSpectraRestClient.cs:27-28`, `AswfReader.cs:565`) и по памяти (`AswfIndex.cs:13`, `:52-59`, `AswfLegacy.cs:116-120`). Новых дефектов из моего угла я там не нашёл.

## Минимальные битые файлы

Генератор `build.py` написан по спецификации `build_spec.md` генератором кода, `mk6b.py` и `verify.py` написаны вручную. `verify.py` независимо проверяет CRC заголовка, завершителя, индекса и строк, а также строгий JSON. Мутационная проверка: после переворота одного бита в заголовке и в строке (`mut\files\`) выдаётся `hdrCRC False` и `rowCRC False`. Структурно корректны все 10 файлов, то есть у каждого верны все CRC (вывод `verify.py`). Каждый файл бьёт ровно в одно место.

Команды: `python -I build.py 100000`, `python -I mk6b.py`, `python -I verify.py`, `python -I cost.py`.

| Файл (`...\A6-hostile\files\`) | Байт | sha256[:16] | Чем бьёт |
|---|---:|---|---|
| h1_deep_header.aswf | 1 048 648 | 3f7b54ea17476510 | JSON заголовка, вложенность ≈524 270 `[` |
| h2_deep_tlv8.aswf | 65 695 | 8b0944da348d6b5f | TLV 8 одной строки, вложенность 32 761 |
| h3_literals_header.aswf | 1 048 643 | 12c091c62e3999ad | допустимый по спецификации JSON, 209 706 литералов `true` |
| h4_grid_key_nfe.aswf | 136 | 76ac05c66eabe595 | `"grids":{"x":…}` при mask=1 |
| h5_dupkey_calibration.aswf | 147 | 820783821c8d34e3 | `calibration` повторён дважды |
| h6_lenient_json.aswf | 123 | ed45374c216f0a04 | одинарные кавычки, имена без кавычек, `010` |
| h6b_lenient_noOctal.aswf | 103 | 395eaa1828b20c42 | `{'kind':'export',source:native}` |
| h7_1e400_original.aswf | 130 | e07253921a0306c7 | допустимый по спецификации `original.x = 1e400` |
| h8_tlv3_nan.aswf | 171 | a62fbeb407fac00d | температура TLV 3 = NaN (0x7FC00000) |
| h9_many_rows.aswf | 5 600 107 | 7243931e26b31c8b | 100 000 минимальных строк по 56 байт (48 строка и 8 индекс) |

Строгий JSON (`json` из стандартной библиотеки Python, с запретом повторов и NaN) принимает h2, h3, h4, h7, h8, h9. Отвергает h1 (RecursionError), h5 (повтор), h6 и h6b (грамматика).

## Находки

### F1 [P1] Java/Android: глубина JSON не ограничена, StackOverflowError на Android роняет вызывающий код
`Codec.java:387-394` разбирает JSON вызовом `new JSONTokener(s).nextValue()` без проверки глубины. Слова depth в `Codec.java` нет. Требование SPEC.md:82 (глубина ≤16) не выполняется. AAR не содержит `org.json` и использует платформенную реализацию Android (`aswf\sdk\java\README.md:47`; список `classes.jar` внутри `packages\android\aswf-7.0.0.aar` выведен скриптом `aarscan.py`: в нём только классы `aswf/`).

Сценарий. На Android открывается h1: `Codec.Reader` (`Codec.java:51`), затем `readHeader` → `loadMetadata` → `parseObject` (`:230`), где рекурсивный спуск идёт на глубину ≈524 тысячи. Второй путь — `readRow(0)` на h2: `readAt` → `parseTlvs` → `parseObject(row.tlvs.get(8))` (`Codec.java:331`), глубина 32 761. Результат — StackOverflowError. Это Error, а не Exception, поэтому:
- `catch (Exception ex)` в `Codec.java:56` его не ловит, и файл остаётся открытым;
- `AswfReader.java:20-24` перехватывает только JSONException;
- образец `examples\android\AndroidExample.java:45-59` объявляет только `throws IOException`.

Приложение, сделанное по образцу, падает целиком. Для h2 достаточно показать одну строку, полный проход не нужен. На ПК бандл JSON-java 20250517, похоже, превращает переполнение стека в JSONException: в `org/json/JSONTokener.class` из `packages\java\aswf-7.0.0.jar` есть строка «JSON Array or Object depth too large to process.» (`jarstr.py`). Тогда на ПК будет IOException. Однако и там файлы глубиной от 17 до сотен уровней принимаются, а Python (`_format.py:34`) и C# (`Aswf.cs:964`) их отвергают.

Отсутствие предела в платформенном `org.json` Android — сведения о библиотеке, исполнением не проверены. Исправление: свой счётчик глубины ≤16 до вызова или вместо `JSONTokener`, а также `catch (StackOverflowError)` в `parseObject`.

### F2 [P1] C# SDK: разбор допустимого JSON заголовка квадратичен и копирует ≈204,8 ГиБ
`Aswf.cs:985-993`: `Word` при каждом литерале `true`/`false`/`null` выполняет `s.Substring(p).StartsWith(w)`, то есть копирует весь остаток строки. Файл h3 полностью соответствует спецификации: неизвестный ключ — массив булевых значений, глубина 2, размер в пределах J ≤ 1 048 576. Строгий JSON его принимает.

Мой расчёт (`cost.py`): 209 706 литералов, сумма длин остатков 109 942 250 061 символов, это 219 884 500 122 байт UTF-16 ≈ 204,8 ГиБ копирования. Каждая копия длиннее 85 КБ уходит в LOH. Открытие h3 в `AswfReader.Open` (`Aswf.cs:406`) фактически зависает, а отмены нет.

Тот же разбор вызывается:
- при каждом обращении к свойству `Metadata` (`Aswf.cs:345`);
- для TLV 8 каждой строки в `Decode` → `CheckField` (`:627`, `:754`);
- повторно в `ReadAll` (`:524`).

Для TLV 8 в 65 531 байт литералов это ≈0,8 ГиБ копирования на один разбор, в `ReadAll` — дважды на строку.

В приложении ту же ошибку уже исправили: `AtomSpectraRestClient.cs:83-87` («compared in place, no copy of the rest of the text»). В SDK исправление не перенесено. Исправление: `string.CompareOrdinal(s, p, w, 0, w.Length)`.

### F3 [P1] Java: NumberFormatException из `grids` выходит из `AswfReader.open` мимо IOException
`Codec.java:245` вызывает `Integer.parseInt(key)` для ключа каталога шкал без предварительной проверки. Для h4 (`"x"`) или ключа `"2147483648"` бросается NumberFormatException (RuntimeException). Её не оборачивают ни `Codec.java:56-63` (только закрывает файл и пробрасывает), ни `AswfReader.java:20-24` (только JSONException).

Сигнатура `open(...) throws IOException` (`AswfReader.java:26`) и образец Android (`AndroidExample.java:45-59`) ведут к падению приложения на файле, присланном пользователем. Python отвергает тот же файл через `AswfError` (`_format.py:121`), C# — через FormatException (`Aswf.cs:1149-1151`). Исправление: проверить ключ по `[1-9][0-9]{0,2}` до `parseInt` либо ловить RuntimeException в конструкторе и оборачивать в IOException.

### F4 [P1] Java: нестрогая грамматика JSON и повторные ключи дают другое чтение, чем Python и C#
`Codec.java:389` создаёт `new JSONTokener(s)` с конфигурацией по умолчанию. В бандле JSON-java 20250517 строгий режим отдельный и включается явно: в `JSONTokener.class` есть строки «Strict mode error: Single quoted strings are not allowed» и «Value '%s' is not surrounded by quotes» (`jarstr.py`). Значит, без него принимаются одинарные кавычки и значения без кавычек.

Файл h6b (`{'kind':'export',source:native}`) Java на ПК и Android открывает. Python отвергает (`_format.py:55`, json.loads), C# тоже (`Aswf.cs:1007`, «JSON object key expected»). Это нарушение SPEC.md:82 («Строгая грамматика JSON»).

Повтор ключа (h5): JSON-java отвергает («Duplicate key» в `JSONObject.class`), Python (`_format.py:28`) и C# (`Aswf.cs:1014`) тоже. Платформенный `org.json` Android, по известному поведению libcore, молча оставляет последнее значение. Тогда h5 читается на Android с калибровкой [0,2] без ошибки, а остальные читатели его отвергают. Для h6 на Android ожидается чтение `010` как восьмеричного 8. Оба утверждения об Android — сведения о библиотеке, исполнением не проверены, и требуют прогона на эмуляторе. Исправление: свой строгий разбор (как `Json` в `Aswf.cs`, без F2) либо `JSONParserConfiguration().withStrictMode(true)` на ПК и собственный парсер на Android.

### F5 [P1] C# SDK отвергает допустимые числовые токены вне binary64 в неизвестных полях
`Aswf.cs:1131-1134` превращает каждое число в `double` и отвергает бесконечность. Спецификация требует обратного: «числовые токены любого порядка (включая 9007199254740993 и 1e400) проверять синтаксически и сохранять дословно, не приводя к double» (SPEC.md:82). Файл h7 строго корректен. Python его принимает (`_format.py:47` и `:56`, Decimal), C# бросает FormatException «Invalid JSON number.» при открытии.

Итог: один и тот же корректный файл открывается в Python и не открывается в .NET. Исправление: в `Number()` проверять только синтаксис, а преобразование в double делать лишь для `calibration` и `channels`.

### F6 [P2] Полная проверка во всех SDK держит в памяти таблицу всех пар (session, seq) без бюджета
- Python: `reader.py:140-145`, `seen = {}`, по записи на каждую строку.
- Java: `Codec.java:73-77`, `HashMap<Long, Long>`.
- C#: `Aswf.cs:514-520`, `Dictionary<ulong, ulong>`.

SPEC.md:7 требует «Ограничить совокупную память … таблицы повторов явным бюджетом» и выдавать отдельную ошибку нехватки ресурсов. Ни в одном SDK этого нет.

Цифры (`cost.py`):
- Python — измерено tracemalloc на модели той же структуры: 169,9 Б на запись;
- Java — оценка 74,7 Б (Node 32 + два Long по 16 + слот таблицы), не измерено;
- C# — оценка 28 Б, не измерено.

Годовой файл при одной строке в секунду — это 31 536 000 строк: Python ≈4,99 ГиБ, Java ≈2,19 ГиБ, C# ≈0,82 ГиБ. Враждебный файл на 1 ГиБ из минимальных строк по 56 Б даёт 19 173 961 строку: Python ≈3,03 ГиБ, Java ≈1,33 ГиБ.

На Android с кучей 64 МиБ (конфигурация TESTING.md, `-Xmx64m`) по оценке помещается ≈899 тысяч строк, это файл ≈50 МБ. Дальше OutOfMemoryError, который не перехватывается как IOException. Шаблон h9 масштабируется аргументом `build.py`. В приложении эта задача уже решена (`AswfIndex.cs:13`, ёмкость 32 768 и перенос на диск, `:52-59`). Исправление: перенести этот подход в SDK.

### F7 [P2] C# и Java не проверяют значения стандартных TLV и правила aswf6: один файл открывается по-разному
Python проверяет GPS ±90/±180, конечность дозы и температуры, маркер начала в TLV 5, обязательность 4 и 6 для `aswf6` и запрет 6 для остальных источников (`_format.py:162-174`, требования SPEC.md:95-99, :106). В C# `Format.CheckField` (`Aswf.cs:740-772`) проверяет только размер, `sat_ch`, `0x800A` и телеметрию. В Java `parseTlvs` (`Codec.java:327-329`) температуру только печатает в строку.

Файл h8 (температура NaN): Python отвергает «row 0: sensor», C# и Java принимают и отдают NaN приложению. То же для GPS 1e308, `source=aswf6` без TLV 6 и TLV 6 у `native`. Ещё Java не проверяет формат ключей `fields` (пять цифр, 16384…32767, уникальность имён; Python — `_format.py:105-108`). Исправление: общий набор проверок TLV во всех трёх SDK и тестовый корпус из таких файлов.

### F8 [P2] C# SDK выбрасывает несколько несвязанных типов исключений на битом входе
Ошибки формата приходят как InvalidDataException (подкласс IOException), FormatException из `Json` (`Aswf.cs:941`, `:1008`, `:1106`, `:1134`, `:1143`, `:1162`, `:1170`, `:1180`, `:1185`) и EndOfStreamException (`:719`, `:727`). Контракт ошибок в `sdk\csharp\README.md` не описан: grep по `exception` в нём ничего не находит. Код, который ловит IOException, пропустит FormatException на h4, h5, h6, h7. Для сравнения у Python контракт один: `AswfError` (`sdk\python\README.md:54`). Исправление: оборачивать FormatException в InvalidDataException в конструкторе и `Decode`.

### F9 [P3] Python: граница DBL_MAX отвергается, хотя по правилу округления результат конечен
`finite()` (`_format.py:86`) сравнивает исходный Decimal с 1.7976931348623157e308. Токен `1.7976931348623158e308` округляется к ближайшему в DBL_MAX (`float()` возвращает конечное значение), а сравнение даёт False (проверено командой `python -I -c` выше). SPEC.md:82 требует округлять к ближайшему и отвергать только неконечный результат. C# и Java такой коэффициент принимают.

### F10 [P3] C# SDK пропускает одиночные суррогаты
`Aswf.cs:1073-1081`: `\uD800` добавляется как `(char)n` без проверки пары, хотя SPEC.md:82 их запрещает. Python отвергает: `_check_json` вызывает `.encode("utf-8")` → UnicodeEncodeError → `AswfError` (`_format.py:42`, `:60`).

### F11 [P3] Пример `aswf\python\aswf7.py` как читатель недоверенных файлов
`aswf7.py:169` — голый `json.loads`: повторы ключей берут последнее значение, NaN в неизвестных полях проходит, RecursionError на h1 не превращается в ValueError, а `metadata.get` на JSON-массиве даёт AttributeError (`:46-47`). Файл назван «examples … not a full scientific importer» (`aswf7.py:1`), поэтому это P3. Но рядом с SDK его легко принять за справочный читатель.

## Проверено и дефектов не найдено

- Смещения и длины: индекс и строки проверяются вычитанием до адресации во всех трёх SDK (`reader.py:69-80`, `Codec.java:212-225`, `:122-124`, `Aswf.cs:459-466`, `:554-556`).
- Строки в полном проходе всегда стыкуются подряд от A до I (`reader.py:125-132`, `Codec.java:93-105`, `Aswf.cs:490-502`), так что индекс в цикл или с перекрытием невозможен.
- Переполнения int32 в Java/C# не нашёл: максимум `4*n*kind` = 524 288, строки ≤327 727, `m*descriptor` ≤2048.
- Циклы TLV и G64 всегда продвигают позицию.
- Распаковки с неограниченным расширением нет: выход G64 ограничен N ≤65 536 и P ≤4N.
- Python ловит RecursionError (`_format.py:60`), поэтому h1 даёт `AswfError`.

## Не проверено

- Поведение платформенного `org.json` Android (глубина, повторы, восьмеричные числа) и JSON-java 20250517 (перехват StackOverflowError): исполнение чужих jar/aar запрещено условиями, выводы сделаны по строкам class-файлов и сведениям о библиотеке.
- Реальные затраты памяти Java и C# — это оценки, не замеры.
- Время зависания C# на h3 не измерено, есть только объём копирования.
- Читатели в `aswf\csharp\Program.cs` и `aswf\java\AswfDemo.java` (демо, по 800+ строк) построчно не разбирал. По grep ловят `Exception` целиком (`Program.cs:48`, `AswfDemo.java:55`).

