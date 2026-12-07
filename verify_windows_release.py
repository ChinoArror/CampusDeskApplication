"""Verify a compiled standalone distribution using isolated synthetic pages only."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    directory = args.directory.resolve()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    executable = directory / "CampusDesk.exe"
    assert executable.is_file(), "Missing executable"
    registry_file = directory / "notification" / "sources.json"
    assert registry_file.is_file(), "Missing bundled notification source registry"
    registry = json.loads(registry_file.read_text(encoding="utf-8"))
    assert registry.get("sites"), "Bundled notification source registry is empty"
    forbidden = {".py", ".pyc", ".pyo", ".pdb", ".c", ".cpp", ".h", ".dwp"}
    leaked = [str(p.relative_to(directory)) for p in directory.rglob("*") if p.is_file() and p.suffix.lower() in forbidden]
    assert not leaked, f"Unexpected development artifacts: {leaked}"
    profile_files = {"accounts.json", "sessions.json"}
    profile_suffixes = {".lwp", ".har", ".pfx", ".p12", ".key", ".db", ".sqlite", ".sqlite3"}
    account_artifacts = [
        path for path in directory.rglob("*")
        if path.is_file() and (
            path.name.lower() in profile_files
            or path.name.lower().startswith(("accounts.json.", "sessions.json.", ".env"))
            or path.suffix.lower() in profile_suffixes
        )
    ]
    if account_artifacts:
        raise ValueError(f"Release contains {len(account_artifacts)} account or session artifacts.")
    results = []
    env = {key: value for key, value in os.environ.items()
           if key not in {"PYTHONPATH", "PYTHONHOME", "CAMPUS_DESK_OWNER_LIVE", "QT_QPA_PLATFORM"}}
    with tempfile.TemporaryDirectory(prefix="campus compiled smoke ") as work:
        for page, theme, width in (("catalog", "light", 1280), ("queue", "light", 1280),
                                   ("settings", "dark", 1000), ("preview", "light", 1280),
                                   ("rooms", "light", 1280), ("notices", "dark", 1280)):
            capture = output / f"compiled-{page}-{theme}.png"
            result = subprocess.run([str(executable), "--demo", "--page", page, "--theme", theme,
                                     "--width", str(width), "--screenshot", str(capture)],
                                    cwd=work, env=env, capture_output=True, timeout=90)
            entry = {"page": page, "theme": theme, "returncode": result.returncode,
                     "screenshot": capture.name, "bytes": capture.stat().st_size if capture.exists() else 0}
            results.append(entry)
            print(json.dumps(entry), flush=True)
            if result.returncode or not capture.is_file():
                print(result.stdout.decode(errors="replace"))
                print(result.stderr.decode(errors="replace"))
                raise RuntimeError(f"Compiled smoke failed on {page}")
    report = {"executable": str(executable), "sha256": hashlib.sha256(executable.read_bytes()).hexdigest(),
              "development_artifacts": leaked, "captures": results,
              "live_login_tested": False, "clean_machine_tested": False}
    (output / "verification.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
