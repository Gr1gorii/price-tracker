"""Deploy the scoring API to a Hugging Face Space (Docker SDK).

    HF_TOKEN=... uv run --no-project --with huggingface_hub python ml/space/deploy.py <user>/<space>

Assembles the Space from the repository (Dockerfile at the root, the Space card as README.md, the
package, the lock file and the committed model), creates the Space if needed and uploads it.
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
    shutil.copy(ROOT / "ml/Dockerfile", out / "Dockerfile")
    shutil.copy(ROOT / "ml/space/README.md", out / "README.md")
    for name in ("pyproject.toml", "uv.lock"):
        shutil.copy(ROOT / name, out / name)
    shutil.copytree(ROOT / "src", out / "src", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copytree(ROOT / "ml/artifacts", out / "ml/artifacts")


def main() -> None:
    if len(sys.argv) != 2 or "/" not in sys.argv[1]:
        raise SystemExit("usage: deploy.py <user>/<space>")
    space, token = sys.argv[1], os.environ.get("HF_TOKEN")
    if not token:
        raise SystemExit("HF_TOKEN is not set")
    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    api = HfApi(token=token)
    api.create_repo(space, repo_type="space", space_sdk="docker", exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        assemble(Path(tmp))
        api.upload_folder(folder_path=tmp, repo_id=space, repo_type="space",
                          commit_message=f"Deploy {sha or 'local build'}", delete_patterns=["src/**", "ml/**"])
    print(f"https://huggingface.co/spaces/{space}")


if __name__ == "__main__":
    main()
