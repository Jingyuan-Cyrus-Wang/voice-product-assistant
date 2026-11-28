"""Package Git-visible project sources; omit credentials, datasets and run artifacts."""

import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT.parent / "voice-product-assistant-ui-handoff.zip"


def main():
    names = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=ROOT
    ).decode("utf-8").split("\0")
    files = sorted({name for name in names if name and (ROOT / name).is_file()})
    forbidden = {".env", ".streamlit/secrets.toml"}
    if any(name in forbidden or name.startswith((".venv/", ".ui-run/", ".betty-run/", "data/index/", "data/processed/")) for name in files):
        raise SystemExit("Refusing to package private configuration, datasets or run artifacts.")
    with ZipFile(OUTPUT, "w", compression=ZIP_DEFLATED) as archive:
        for name in files:
            archive.write(ROOT / name, f"voice-product-assistant/{name}")
    print(f"Packaged {len(files)} source/evidence files: {OUTPUT}")


if __name__ == "__main__":
    main()
