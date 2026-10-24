import sys
import lsrm_scen

# Только проверка 6 (сценарии): run_scen_only.py <exeDir> <workDir>
sys.exit(0 if lsrm_scen.run_all(sys.argv[1], sys.argv[2]) else 1)
