"""Deploy the scorer to a Hugging Face Space as a static page (free hosting, scored in the browser).

    HF_TOKEN=... uv run --no-project --with huggingface_hub python ml/space/deploy.py [<user>/]<space>

Assembles the Space from the repository (the page, scorer.js, the Space card as README.md and the
committed model.json exported by bfp.ml.export), creates the Space if needed and uploads it.
Without a user part the Space goes to the account the token belongs to.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parents[2]


def assemble(out: Path) -> None:
    for name in ("index.html", "scorer.js", "README.md"):
        shutil.copy(ROOT / "ml/space" / name, out / name)
    shutil.copy(ROOT / "ml/artifacts/model.json", out / "model.json")


def main() -> None:
    if len(sys.argv) != 2 or not sys.argv[1].strip("/"):
        raise SystemExit("usage: deploy.py [<user>/]<space>")
    space, token = sys.argv[1].strip("/"), os.environ.get("HF_TOKEN")
    if not token:
        raise SystemExit("HF_TOKEN is not set")
    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    api = HfApi(token=token)
    if "/" not in space:
        space = f"{api.whoami()['name']}/{space}"
    api.create_repo(space, repo_type="space", space_sdk="static", exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        assemble(Path(tmp))
        api.upload_folder(folder_path=tmp, repo_id=space, repo_type="space",
                          commit_message=f"Deploy {sha or 'local build'}", delete_patterns=["*.html", "*.js", "*.json"])
    print(f"https://huggingface.co/spaces/{space}")


if __name__ == "__main__":
    main()
