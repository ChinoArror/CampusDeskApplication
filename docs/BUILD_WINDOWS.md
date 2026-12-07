# Windows standalone build

## Build

Run `./build_windows.ps1` from PowerShell. The script uses this project's virtual environment and Nuitka 4.3.5. It builds a 64-bit standalone distribution, embeds `assets/icons/campus-desk.ico`, and bundles the Qt runtime and non-code resources. Build tools also require `ordered-set==4.1.0` and `zstandard==0.25.0`.

The build tree and compilation report contain implementation details. Distribute only the validated release directory or its ZIP, never the `.build` directory, virtual environment, or source checkout.

## Launch

Double-click `CampusDesk.exe` for the owner's production workspace. This explicitly enables the existing owner entry point without requiring a shell environment variable. The source development entry point retains its owner gate.

For a synthetic offline workspace, use `CampusDesk.exe --demo`. For a repeatable offline capture, use `CampusDesk.exe --demo --page catalog --screenshot C:\\Temp\\campus-catalog.png`. Demo runs install the existing network guard and use a temporary isolated profile.

Keep the complete standalone folder together. The executable depends on the DLLs, Qt plugins, fonts and JSON resources beside it. No separately installed Python is needed.

## Data and limitations

The build does not bundle accounts, passwords, cookies, session stores or private captures. Production mode keeps the existing per-user encrypted account storage and session preferences. Building or testing in demo mode does not sign in. The owner is responsible for authenticated acceptance testing.

Native compilation raises the cost of recovering implementation details. It does not prevent copying or reverse engineering the executable. This build does not add or enable Windows startup registration and does not contain a code-signing certificate.

Nuitka reports limited PyQt5 threading/callback support; see [the official compatibility note](https://nuitka.net/info/pyqt5.html). Actual compiled UI smoke checks are required in addition to source tests. A production account/session test and a clean-machine Windows test must be reported separately from offline captures.
