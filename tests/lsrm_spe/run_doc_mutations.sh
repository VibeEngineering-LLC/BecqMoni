#!/bin/bash
# Мутации слоя документа (DocumentManager.cs): каждая собирается отдельно,
# затем проверки 1-3 драйвера; исходник после каждой мутации возвращается из git.
# Запуск: run_doc_mutations.sh <корень репозитория> <MSBuild.exe> <рабочая папка>
REPO="$1"; MSB="$2"; WORK="$3"
F="$REPO/BecquerelMonitor/DocumentManager.cs"
mutate() { # id, старый текст, новый текст
  python "$REPO/tests/lsrm_spe/sub.py" "$F" "$2" "$3" || return 1
  "$MSB" "$REPO/BecquerelMonitor/BecquerelMonitor.csproj" -restore -t:Build -p:Configuration=Release -p:Platform=AnyCPU \
    -p:SignManifests=false -p:GenerateManifests=false -p:OutputPath=bin/Release_dm_$1/ -p:IntermediateOutputPath=obj/Release_dm_$1/ \
    -v:q -nologo > "$WORK/build_$1.log" 2>&1
  git -C "$REPO" checkout -- BecquerelMonitor/DocumentManager.cs
  python "$REPO/tests/lsrm_spe/run_lsrm_spe.py" "$REPO/BecquerelMonitor/bin/Release_dm_$1" "$WORK/dm_$1" > "$WORK/dm_$1.log" 2>&1
  echo "== $1: $(grep '^VERDICT' "$WORK/dm_$1.log")"
}
export PYTHONIOENCODING=utf-8
mutate DM-R-SWAP 'energySpectrum.LiveTime = data.LiveTime;' 'energySpectrum.LiveTime = data.RealTime;'
mutate DM-W-SWAP 'data.LiveTime = energySpectrum.LiveTime;' 'data.LiveTime = energySpectrum.MeasurementTime;'
mutate DM-R-COEF 'energyCalibration.Coefficients = (double[])coefs.Clone();' 'energyCalibration.Coefficients = (double[])coefs.Clone(); energyCalibration.Coefficients[0] = 0.0;'
mutate DM-W-COEF 'cal.PolynomialOrder + 1);' 'cal.PolynomialOrder);'
mutate DM-W-FWHM-DEFAULT ' || (resultData.LsrmMarks.FwhmApplied == null && IsDefaultFwhmCurve(resultData, cal))' ''
mutate DM-W-FWHM-REFIT 'if (isUnchanged)' 'if (false)'
mutate DM-W-START 'DateTime startMoment = resultData.StartTime != ResultData.UnknownStartTime ? resultData.StartTime : info.Time;' 'DateTime startMoment = info.Time;'
mutate DM-W-MASS-DEFAULT 'bool hadMass = resultData.LsrmMarks.HadMass;' 'bool hadMass = true;'
