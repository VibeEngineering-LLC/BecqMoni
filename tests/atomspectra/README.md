# AtomSpectra test suite and mock board

Tests for the AtomSpectra input device of BecqMoni (the TCP bridge and the REST
client). They run against a mock board on `127.0.0.1`; no real board and no
network access are needed.

## Layout

| Path | Contents |
|---|---|
| `rest_suite.py` | Driver of the REST suite: builds the harness, starts the mock, runs the scenarios, runs the mutations. |
| `run_review_tests.py` | Driver of the TCP suite (session and calibration scenarios, TCP mutations). It also runs `rest_suite.py` at the end. |
| `run_mutations_subset.py` | Runs the REST suite with only the named source mutations. |
| `run_real_mutations_subset.py`, `run_bm22_mutations.py`, `run_pr2_mutations.py` | Run only some real-build mutations (by id, or the `bm22-*` / `pr2-*` ones against all real-build scenarios). |
| `hidden_desktop.py` | Starts a harness on a desktop of its own (`CreateDesktop`): the forms and message boxes a harness opens never appear on the desktop of the person at the machine. `rest_suite.py` runs every REST harness through it. |
| `run_window_checks.py`, `run_window_mutants.py` | The window checks of an external stand (the real `MainForm` on a hidden desktop): only with `PR2_GUI_DIR`; without it they print SKIPPED, which is not a pass, and `run_window_mutants.py` exits with 1. |
| `test_stand.py` | Quick tests of the stand itself (no build): the verdicts of the drivers, the port of the REST mock, the sums of the recorded fixtures. |
| `review_fixes.py` | Scenarios and mutations of the review fixes of 2026-12-05 and the reading of the mock's port. |
| `harness/*.cs` | Test harnesses compiled against `BecquerelMonitor.exe` (`RestHarness*.cs` for REST, `SessionHarness.cs` and `CalHarness.cs` for TCP). |
| `mocks/*.py` | Mock boards: `mock_rest.py` (REST), `mock_cmd.py` (TCP command bridge), `mock_board.py` and `mock_cal.py` (TCP framing and calibration). |
| `fixtures/` | Recorded board responses read by the mocks and the harness: `responses/` (cases for `mock_rest.py --cases`) and `spectrum_sample.json`. |

## Requirements

* Windows with the .NET Framework build tools: MSBuild and the Roslyn `csc.exe`
  (Visual Studio 2022 of any edition, or its Build Tools). The environment variables
  `ATOMSPECTRA_MSBUILD` and `ATOMSPECTRA_CSC` name them; without them the suites ask `vswhere`
  (`%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe -latest -products *
  -requires Microsoft.Component.MSBuild -find MSBuild\**\Bin\MSBuild.exe`) and take `csc.exe` from
  `Roslyn\` next to that MSBuild; the last fallback is the Build Tools location
  `C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\MSBuild\Current\Bin\...`.
* Python 3 (the suite was run with Python 3.14; only the standard library is used).
* Set `PYTHONIOENCODING=utf-8` when running from a console with a non-UTF-8 code page.

## Running

1. Build the application in Release configuration (from the repository root), into directories
   of its own:

   ```
   MSBuild.exe BecquerelMonitor\BecquerelMonitor.csproj /restore /t:Build /p:Configuration=Release /p:Platform=AnyCPU
     /p:SignManifests=false /p:GenerateManifests=false
     /p:OutputPath=bin\Release_atomspectra_tests\ /p:IntermediateOutputPath=obj\Release_atomspectra_tests\
   ```

   (one command line; it is split here for reading). Both directories are needed, not only
   `OutputPath`: `/p:GenerateManifests=false` embeds `app.manifest` into the exe, and such an exe
   left in the shared `obj\Release\` is taken as up to date by a ClickOnce Publish from the IDE —
   the update then fails with `RefDefValidation`. A release for the autoupdate is built
   without this key, by the IDE.

   The suite takes two arguments: the directory with the built
   `BecquerelMonitor.exe` and the project source directory
   (`BecquerelMonitor/`, the mutations patch copies of its `.cs` files).

2. Run the REST suite. By default it runs all scenarios on the real build and on a build from the
   sources, then ALL source mutations (146, many hours) and the 43 real-build mutations. Set
   `REST_NO_SOURCE_MUTATIONS=1` to run the scenarios and the real-build mutations only:

   ```
   set REST_NO_SOURCE_MUTATIONS=1
   python rest_suite.py <exeDir> <srcDir>
   ```

   Example: `python rest_suite.py BecquerelMonitor/bin/Release_atomspectra_tests BecquerelMonitor`.
   The work directory defaults to `%TEMP%\atomspectra_tests`; set `REST_WORK` to use another one
   (put it on a local disk).

3. Run only some scenarios: `python rest_suite.py <exeDir> <srcDir> <workDir> --only name1,name2`
   (scenario names are listed in `SCENARIOS` in `rest_suite.py`; set `REST_ONLY_SRC=1` to run
   them on the source build as well).

4. Run the TCP suite (the same two arguments; the REST suite is run at its end, so set
   `REST_NO_SOURCE_MUTATIONS=1` to keep the run short):

   ```
   python run_review_tests.py <exeDir> <srcDir>
   ```

   The work directory is `%TEMP%\atomspectra_tests_tcp` (or `REST_WORK`); its REST part uses
   `%TEMP%\atomspectra_rest_work`.

## When to run it

The common acceptance reader `tools/check_all.py` does not call this suite: the full run needs
MSBuild and takes hours. Run it separately, by hand, for every change in the AtomSpectra sources
(`BecquerelMonitor/AtomSpectra*`) or in this directory. `python test_stand.py` is a quick check
(seconds, Python only) of the stand's own verdicts: the drivers, the REST mock and the recorded
fixtures.

Last full run: 2026-12-07, working tree of round 5 (built into `bin/Release_atst_r4`, `test_stand.py` 23/23),
`run_review_tests.py` with `REST_NO_SOURCE_MUTATIONS=1`:

* TCP: real build 43/43, source build 41/43 plus 2 `n/a` (`fix-ctl-clear`, `fix-ctl-reset` need the controller of the real build), mutations red 40/40.
  Round 5: a drop asked by a Clear while the link was already down no longer drops the fresh connection again (`fix-clear-drop-wait`: `-rst`
  on connection 2 at 6.2 s before, on connection 1 at 5.2 s after; `drop-flag-stays` red).
  Round 4: `Dispose` no longer waits for the reader on the calling thread (5223 / 5213 ms before, 205-218 ms after; `dispose-waits-5s` red);
  `ReadCommands` of the harness throws when the log of the mock stays locked (`fix-readlog-locked`; `readlog-empty-on-lock` red).
  A scenario that did not run or checked nothing is `n/a` / NOT RUN, never a pass and never a caught mutation.
  `fix-reset` and `fix-ctl-reset` failed in round 2 for a test fault: the mock dropped the link before `-sta` went out (now the drop
  comes after the probe). `fix-orphan-sto` and `fix-clear-orphan` failed for a product defect: the reader of a deferred `-sto` closed
  the socket at once and the board lost the command (red in 1 of 8 to 12 of 16 runs before, 0 of 32 after; `fix-orphan-sto-late`
  red 3/3 before, 0/5 after). `fix-reset-early` is a drop before the first snapshot of the new run (`startnew-guard-zero` is red there only).
* REST: real build 278/278 (n/a 0), source build 210/278 plus 68 `n/a` (a scenario that ran no check is counted apart, never a pass:
  `runner_common.rest_na`, `count_verdicts`), real-build mutations red 43/43. Source
  mutations were NOT run in the full run; run apart (`deadline-ignored`, `browse-overstays`, `pr37-json-copy`, `BM10-no-network-waits`,
  `FX10-2a-no-jump-cap`, `FX6-one-window-1500`, `retry-no-budget`, `attempt-third`, `attempt-quarter`): all red, the unmutated build green.
* `rv-wait-close` on the real build: 8 runs in a row and 8 parallel, all PASS.
* Window checks: SKIPPED (`PR2_GUI_DIR` not set). A real instrument was not used.

## What is in the suites

* REST suite: 278 scenarios in `SCENARIOS` (the 21 of `LOCALE_SCENARIOS` once more under en-US and under ru-RU), each run on the real build and on a build from the
  sources. A scenario that is only possible on the real build (controller and forms, found by
  reflection) prints `n/a` on the source build and must execute a minimum number of checks
  (`REAL_ONLY_MIN_CHECKS`). The real build speaks the language of the machine (English or
  Russian), so a check of a text that comes from the resources accepts both. The source build
  compiles the client sources with a stub of `Properties.Resources` (the English values of
  `Resources.resx`) and of `AppUi`. The questions and messages of the controller scenarios (`bm22-*`, `pr2-*`, `*a275-*`) are answered and recorded through the test seam `AppUi.Probe` (always `null` in the program).
* TCP suite: 41 mock scenarios (real build and source build).
* Mutations show that the tests can fail. Each mutation patches a copy of the client source (the
  `(file, old text, new text)` triples in `rest_suite.py` and `run_review_tests.py`) and expects
  its target scenario to turn red:
  * `MUTATIONS` in `rest_suite.py` (with `bm21_mutations.py`, `review_fixes.py`): 146 source mutations (a full run takes many hours; select some
    with `python run_mutations_subset.py <exeDir> <srcDir> <workDir> id1,id2`).
  * `REAL_MUTATIONS` in `rest_suite.py` (with `bm21_mutations.py`, `pr2_mutations.py`, `pr2_mutations_tcp.py`, `review_fixes.py`): 43 mutations of the real build, run by default.
  * `run_review_tests.py`: 33 TCP mutations.
  * The `old text` of a mutation must match the source exactly. If a source file changes, a
    mutation whose text no longer matches fails to build and has to be updated.
