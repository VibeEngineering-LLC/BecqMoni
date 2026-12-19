# Уточнения до исполнения, параметры v1 не изменены

20.12.2026. Уточнения по plan preflight критика, до расчёта.

- Null calibration rate pooled: сумма эпизодов трёх calibration seeds / сумма часов Nfinite/60, а не max seed. Строки warmup/gap закрывают эпизоды. В eval только измеренная частота, номинальный общий критерий настройки не означает одинаковую фактическую частоту ошибок.
- Ramp support180:end включает plateau после360; tail — последние60 support. Shape/mixed/shift сохраняют total каждой строки. Нулевая сумма формы даёт NaN.
- Prefix checks включают explicit gap-control на обеих сторонах gap/warmup.
- Incremental response = modified threshold exceed AND NOT original exceed на той же строке; отдельно already-original. Это условная paired диагностика, не detection power. Delay по календарю от true intervention start. B offline имеет boundary response, не early delay.
- Будут output manifest.json (список path/sha256/bytes, input hashes, code/params hashes) и freeze.json, привязанный к SHA manifest после успешного завершения. Schema и case metadata входят в manifest. Re-run только с явным новым --output-dir; authoritative artifacts нельзя перезаписать без --allow-owned-output.
- Код использует только pathlib/json/hashlib/sys/time/argparse и уже установленный numpy. SDK/БМ/viewer не импортируются. Файлы пишутся только в выбранный собственный output-dir; удалений/сети нет. Инициализация существующего numpy runtime выполняется только после code preflight.
