import sys
import lsrm_scen

# Только проверки 6 и 7 (сценарии, модель ширины): run_scen_only.py <exeDir> <workDir>
import lsrm_model
ok6 = lsrm_scen.run_all(sys.argv[1], sys.argv[2])
ok7 = lsrm_model.run_model(sys.argv[1], sys.argv[2])
sys.exit(0 if ok6 and ok7 else 1)
