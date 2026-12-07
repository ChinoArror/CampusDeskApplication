# Windows compilation report

## Artifact

- Directory: `release/CampusDesk-win64-20261111`
- Executable: `CampusDesk.exe`
- Build: Nuitka 4.3.5, CPython 3.13.15, standalone Windows x64 GUI subsystem.
- C backend: Zig 0.17.1, 799 linked objects.
- Icon: the multi-resolution ICO from the owner's `campus-desk-icon-01.zip`; 16, 20, 24, 32, 40, 48, 64, 128 and 256 pixel sizes.
- No console window is required for normal startup.

## Changes required for distribution

`CampusDesk.py` provides the production entry point and an explicit `--demo` branch. Production launch enables the existing owner gate; source development retains its original gate. Demo installs the existing offline guard and temporary profile. `run_live.py` resolves the runtime root from the executable when compiled. The shared window icon loader uses the supplied ICO. No business request format was changed for this build.

Three legacy tests still assumed a five-second deferred submit or a sequential submit/status order. Their assertions were updated to the already-requested immediate and concurrent behavior. The slow-submit test now explicitly checks that polling overlaps submission and exact verification follows acknowledgement.

## Verified

- Full offline source regression: 255 tests passed in 94.608 seconds.
- Nuitka build completed successfully, with its detailed report at `build/windows/compilation-report.xml`.
- Compiled executable launched from a temporary unrelated working directory, without PYTHONPATH or PYTHONHOME, and produced six native screenshots: catalog, workflow queue, settings, schedule preview, room finder, and notices.
- The same six checks passed again after copying to the final release directory.
- Screenshots cover light and dark appearance, plus a 1000-pixel-wide settings view. Main views were visually reviewed.
- PE header identifies AMD64 (0x8664) and Windows GUI subsystem (2).
- Windows successfully extracted the embedded application icon; the extracted icon was visually reviewed.
- Release scan found no Python source, bytecode, C source, headers, or debug files. No account/session database, HAR, or private capture is included.

Detailed offline results are retained in `outputs/packaging/release/verification.json`; screenshots in that directory contain synthetic English records only.

## Limits

- No authenticated login, capacity query, enrollment or withdrawal was performed.
- No separate clean-machine Windows installation or VM was available for verification.
- No code-signing identity was supplied; Authenticode status is NotSigned.
- Startup registration remains a planned feature and is not added by this compilation.
- Nuitka documents limitations around PyQt5 threading and callbacks. The compiled page checks exercised asynchronous loading and UI callbacks successfully, but this is not exhaustive live-workflow coverage. See [Nuitka's compatibility note](https://nuitka.net/info/pyqt5.html).
- Native compilation raises reverse-engineering effort; it cannot prevent binary copying or guarantee implementation secrecy. Do not distribute the build tree.
