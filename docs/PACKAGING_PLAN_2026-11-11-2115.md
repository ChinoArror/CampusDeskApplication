# Windows release and startup plan

Status: proposal only. No executable build, installer, or startup registration is performed by this document.

## Release format

Compile the production entry point and application modules with Nuitka. Validate a standalone distribution first; consider onefile only after the standalone build passes. Include the required Qt plugins, fonts, icons, JSON resources, certificate bundle, and credential-storage integrations explicitly. A release must run without a separately installed Python interpreter. Follow the [Nuitka build tutorial](https://nuitka.net/user-documentation/tutorial-setup-and-build.html) and [deployment guide](https://nuitka.net/tours/deployment.html).

Keep user state outside the installation directory, in a per-user AppData directory. Preserve encrypted credentials and the operating-system credential vault; never embed passwords, cookies, tokens, or a shared decryption secret in the executable. Version and migrate settings and local databases safely during upgrades.

The compiled entry point must support normal interactive startup and an explicit background mode. It must not require a PowerShell environment variable to launch. Keep demonstration mode explicitly separate from production mode.

## Source protection and its limits

Compile application modules into native binaries and exclude Python source, bytecode, test fixtures, private reports, development caches, source maps, build logs, and debug artifacts from the shipped directory. Inspect the final distribution, including bundled resources, rather than relying on a filename extension.

Compilation raises the effort required to inspect implementation details. It cannot guarantee that a local executable cannot be copied, inspected, or reverse engineered. No desktop packaging method can honestly promise absolute source confidentiality. Treat embedded data as recoverable; protect user credentials through operating-system storage and access controls.

## Settings: launch at sign-in

Add an English `Launch at sign-in` switch, initially off, plus a separate `Start minimized` preference. Register only the current user's entry under `HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run`, using a quoted absolute executable path and an explicit background argument. No administrator privileges are needed. Windows may delay Run entries after sign-in, so this is not a precise scheduling mechanism. See [Microsoft Run and RunOnce documentation](https://learn.microsoft.com/en-us/windows/win32/setupapi/run-and-runonce-registry-keys).

Read back registration after every change and show the actual result. Repair the application's own path during upgrade; remove only its own entry on disable or uninstall. Handle paths containing spaces and non-ASCII characters. Use a single-instance guard and forward activation to the existing process.

Startup must restore the vault and sessions according to existing preferences. If authentication or verification is needed, pause protected tasks and notify the user. Reconcile unfinished enrollment results before any new write. Do not silently execute a missed scheduled workflow after a restart; require its configured missed-start policy.

## Acceptance checklist

- [ ] Reproducible, pinned build configuration and dependency inventory.
- [ ] Standalone build works on clean supported Windows 10 and 11 installations without Python.
- [ ] No source, bytecode, credentials, real-user fixtures, or private diagnostics in the release.
- [ ] Qt platform plugins, TLS certificates, icons, fonts, and dynamically imported services work.
- [ ] Frameless windows, dialogs, scaling, multiple monitors, light/dark appearance, and theme colors pass visual checks.
- [ ] Credential persistence survives restart and upgrade without plaintext export.
- [ ] Startup switch reflects registry state and handles disable, update, relocation, uninstall, and paths with spaces.
- [ ] Background launch does not open extra windows and respects tray preferences.
- [ ] Duplicate launches do not create competing schedulers or enrollment writers.
- [ ] Interrupted writes are reconciled; authentication loss pauses tasks correctly.
- [ ] Offline/mock regression checks pass; the owner performs a separately authorized live acceptance run.
- [ ] Publish hashes and sign the executable/installer when a signing identity is available.

## Suggested delivery order

1. Stabilize the current source application and keep the existing English interface.
2. Introduce a release entry point and a versioned AppData migration.
3. Build and inspect standalone output.
4. Add startup registration and settings integration.
5. Verify on clean Windows environments, then evaluate an installer or onefile build.
