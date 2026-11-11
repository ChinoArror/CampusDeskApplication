# Campus Desk development handoff

This folder is the working copy for the next implementation agent. The English UI is in `english_ui/desktop_ui`. The current live service adapter is in `english_ui/live.py`. The shared service clients and earlier desktop implementation are included as references for feature parity.

1. Give the agent [AGENT_PROMPT.md](AGENT_PROMPT.md).
2. Use [AUDIT.md](AUDIT.md) for the current status of every tracked feature.
3. Use [REQUIREMENTS.md](REQUIREMENTS.md) for user-visible behavior and data handling.
4. Require the agent to complete [CHECKPOINT.md](CHECKPOINT.md) with evidence for every ID.
5. Use [SOURCE_GUIDE.md](SOURCE_GUIDE.md) and [DATA_CONTRACT.md](DATA_CONTRACT.md) to find the implementation and design synthetic response fixtures.

## Offline development

Use Python 3.13 and the dependencies from `pyproject.toml` and `uv.lock`. If needed, create the environment with `uv sync --locked` and use its Python executable. Dependency installation is a separate setup step. Once installed, use only synthetic fixtures, mocked service clients or a loopback test server.

```powershell
python -B run.py
python -B check.py
```

The launch and test wrappers use a temporary profile, an empty keyring, and a process guard against external sockets and DNS.

In offline mode, registration pages run the production registration adapter (`english_ui/registration.py`, the automation layer, scheduler and executor) over a synthetic selection service (`english_ui/registration_fixture.py`), so every registration write in `run.py` is a mocked write. Useful tools:

```powershell
python -B english_ui\tools\capture_registration.py outputs\screenshots
python -B english_ui\tools\profile_appearance.py --rows 3000 --repeat 5
```

See [VERIFICATION.md](VERIFICATION.md) for the checkpoint-by-checkpoint results, test totals, the U03 root cause, the U04 measurements and the owner-only checklist. The registration contract extension is documented in `english_ui/registration_contract.py`. The real account owner controls the separate live verification described in [OWNER_TEST.md](OWNER_TEST.md).

This folder contains source, synthetic fixtures, tests and artwork. User profiles, credentials, HAR captures, recordings, databases, caches, binaries and virtual environments are excluded. Source text contains no literal Chinese characters. Escaped protocol strings are kept where existing parsers and official service values depend on them. The application UI stays English and authenticated records retain their original text.

