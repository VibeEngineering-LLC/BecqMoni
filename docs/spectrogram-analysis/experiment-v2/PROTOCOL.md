# Замороженный протокол experiment-v2 / v1

Предложенные инженерные параметры, не доказанные оптимумы. Старые входы read-only. После независимого preflight плана и кода разрешён расчёт; до него только подготовка и проверка SHA/структуры. Итог принимает оркестратор.

## Вход, разделение, автозапуск

Используется только принятый cache7312×256. SHA user ASWF и snapshot должен равняться c363b3117a9d97e3f448b199323c64397f2e03d444ac05414072a7a7149a7c08, cache311246956876022a46da74a26108f0b600f89f261b48f82734a3506f6fdc61cc. Полный live snapshot, не closed-файл. Повтор ingestion не нужен. Первая четверть1828 — design/train (только выбор интенсивных групп и null mean); следующие5484 holdout. Выбор интенсивной группы не использует holdout outcomes.

Полный causal runner стартует БЕЗ готового train-профиля: первые60 пригодных минутных блоков накапливают counts/exposure; их prediction=NaN, status=learning_unknown_clean. Профиль публикуется лишь для следующего блока. После любого календарного gap первая новая строка начинает30-блочный warmup, старый профиль сохраняется отдельно в reference_before_gap; прогнозы этого warmup=NaN. Никаких нулей вместо gap. Готовность — операционное число блоков, не гарантия чистоты/стационарности. Valid/exposure<=0 не обучают. Прогноз перед update. Время календаря и exposure не смешивать.

## Методы и независимые признаки

Afast tau3600с, Aslow tau72000с (20×), Agated tau3600с и update×0.05 при |(counts-E*prediction)/sqrt(max(E*prediction,1))|>3. Рекурсия alpha=1-exp(-E/tau). Это счётная эвристика, не IMCRA и не вероятность. Общие startup/gap правила. Aslow честно проверяет, даёт ли gate пользу сверх инерции; номинальная tau не равна фактической селективной памяти.

B — независимый offline exposure-aware greedy split по32 макрополосам из8 групп; min8 строк, max12 сегментов на непрерывный участок, penalty=2*K*ln(n). Основа: принятый viewer segment.py, собственный изолированный runner; не PELT, не causal. Границы не управляют A, A не задаёт cost B.

Непрерывные absolute rate и форма берутся напрямую из counts/exposure, trailing окна1/5/15 наблюдаемых блоков (nominal минуты; только без gap). Суммируются counts/E. Shape distance =L1 нормированных accumulated counts относительно первоначального60-блочного профиля. Это дескриптивный ряд, не значимость. Исторический reference не заменяется при адаптации. Профили для рисунка: первые60 и следующие60 блоков holdout, полные counts/exposure; support/gaps подписаны, не истинные события.

## Серия paired controls — 144 сценария

Для каждой из3 позиций holdout-relative0/2000/4000 взять720 существующих блоков; независимый локальный causal старт60 блоков. Seeds101/202/303, amplitudes0.1/0.5 (доля train-rate выбранной группы): 8 семейств×18=144. Плюс9 none replays (3×3), null6=159 небольших прогонов; paired оригиналы переиспользуются. Тестовые изменения начинают index180; обычный конец360, короткое190.

1 short: Poisson добавка10 блоков; 2 return_step: добавка180:360; 3 permanent_step:180:end; 4 ramp: linear0→amp на180:360, затем plateau; 5 shape: биномиально перенести долю0.1/0.5 отсчётов из train-strongest группы в группу+8 (при выходе -8), сохранять total,180:360; 6 startup_contamination: Poisson добавка0:60, затем исходные данные; 7 bounded_shift: на180:360 долю0.1/0.5 counts каждого канала биномиально переместить в следующий, последний остаётся на месте; нет wrap/выхода за край, total сохраняется; 8 mixed: bounded_shift плюс shape-transfer на180:360.

Это искусственное субгрупповое координатное смешение на укрупнённых каналах, не физическая модель gain/offset и не solver. Отдельный gap-control: для каждого seed/amp взять первую из трёх позиций и удалить30 блоков вокруг return_step onset (165:195); времена оставшихся не сжимать. 6 дополнительных сценариев. В сумме165 сценарных записей. Натуральные разрывы остаются во всех replay. При перенесении отсчётов базовая матрица приводится к signed int64 для безопасной разности; отрицательных counts нет.

## Null и диагностические отметки

Отдельно stationary independent Poisson null mean=train sumcounts/sumE; реальные exposure/time из первой720-блочной holdout-позиции; чистота реального holdout НЕ предполагается. Seeds811/812/813 только calibration,921/922/923 только evaluation. Startup/gaps такие же, как A. Score строки=max_c |standardized predictive residual|. Episode — contiguous score>threshold, разрыв/невалидный прогноз закрывает эпизод. Для каждого A порог — минимальный из3,3.5,...,12 с calibration rate<=0.1 episode на календарный час наблюдаемых60-секундных buckets (N_valid/60); если порога нет — статус calibration_failed, соответствующие signal metrics=N/A. Это эмпирическая настройка на условном iid Poisson null, НЕ гарантированный Pfa/ARL, не модель подтверждённых real false alarms. Eval null отдельно даёт фактические rates с counts/time и без подбора порога по eval. B не имеет равного online alarm budget и не сравнивается по latency/Pfa; его split count на null — диагностический.

## Метрики и границы

Real holdout A: cell-rate RMSE/deviance только finite forecast, не event accuracy. Paired A: weighted projection absorption `sum(E*deltaPrediction*deltaObservedRate)/sum(E*deltaObservedRate²)` на support; дополнительно fraction summed added counts absorbed для positive additions. Знаковая shape/shift не делится на нулевой total. Сохраняются tail tracking (последние60 support), recovery (первые60 после return), effective alpha. Contamination: difference from paired clean prediction после startup, не «сохранение события». Gap: число warmup/valid, соответствующая поддержка. Для добавки steady plateau также оценить paired forecast error к внесённой rate: сохранение отклонения и tracking противоположны.

Paired original без добавки неизвестно-размечен: новые threshold crossings/задержка называются incremental diagnostic response и не power/false alarm. Есть finite/null case: latency первого exceedance на support, missed if none. B: число boundaries, nearest onset/end boundary distance при наличии чётких границ, число split внутри ramp; signed прирост split относительно paired original. Это response к controls, не ошибка истинных real boundaries; offline не latency. N/A при отсутствии support/границ/валидного прогноза.

Проверки: точные totals shape/shift; counts/exposure multiscale; none identity; real causal prefix cut30/60/200/1828/4000, все методы (включая startup/gaps), два control prefixes; independent branches; seed reproducibility и повтор решающего control; входные SHA до/после. Никакого физического drift correction, NMF/ML/STL. Полезность атласа для человека не измеряется. Любая доказанная ошибка фиксируется версией; замороженные параметры не подгонять под вывод.

## Контракт visual arrays

computation/real-arrays.npz: counts[N,256]int64, exposure[N]seconds, wall_seconds[N], valid[N], train scalar1828, group scalar; prediction_fast/slow/gated[N,256]CPS (NaN warmup), status[N]0learning/1ready; frozen_reference[256]CPS=первые60 строк; before_gap_reference[N,256]CPS (предыдущее состояние при gap, иначеNaN); scale_total_rate[3,N]CPS, scale_shape_l1[3,N], scale_support_start[3,N]int (-1 absent); profile_counts[2,256], profile_exposure[2], profile_bounds[2,2] абсолютные индексы. B bounds[M,2] half-open absolute indices, independent offline. Source/group mapping в schema.json.

computation/display-control.npz: case=permanent_step/position0/seed101/amp0.1 (первый, НЕ самый эффектный); counts_original/modified[720,256], delta_counts, exposure/time, prediction_original_METHOD/prediction_modified_METHOD[720,256], support bool[720], initial_reference[256] из clean startup, boundaries_original/modified[M,2]. case.json содержит точный ID/индексы/units/metrics. visual-agent может дополнительно агрегировать точно по этому контракту, но не менять метод/selection. Все authoritative числа: computation/metrics.json/scenarios.json/null.json/checks.json; одна команда runner пересоздаёт отдельный output-dir. manifests фиксируют SHA. Приёмка независимая.
