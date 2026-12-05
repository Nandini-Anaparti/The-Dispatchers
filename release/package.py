"""Build and package the current project Docker demo for submission."""

import argparse
from pathlib import Path
from secrets import token_urlsafe
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent.parent
IMAGE_ARCHIVE = "dispatchers-m3-images.tar"
IMAGES = ("dispatchers-m3-frontend:1", "dispatchers-m3-backend:1")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-only", action="store_true", help="Bundle source without Docker images")
    args = parser.parse_args()
    name = "Dispatchers-M3-Source" if args.source_only else "Dispatchers-M3-Docker"
    output = ROOT / "dist" / f"{name}.zip"
    output.parent.mkdir(exist_ok=True)
    compose = ["docker", "compose", "-f", "compose.yaml"]
    if not args.source_only:
        subprocess.run([*compose, "build", "backend", "frontend"], cwd=ROOT, check=True)

    with TemporaryDirectory(dir=output.parent) as temp:
        temp_path = Path(temp)
        images = temp_path / IMAGE_ARCHIVE
        if not args.source_only:
            subprocess.run(["docker", "image", "save", "-o", str(images), *IMAGES], check=True)
        with ZipFile(temp_path / output.name, "w", compression=ZIP_DEFLATED) as bundle:
            prefix = Path(name)
            for filename in (
                ".dockerignore", "Dockerfile.api", "Dockerfile.backend", "Dockerfile.frontend",
                "compose.yaml", "requirements.txt",
                "data/restaurants.json", "data/menu_items.json",
            ):
                bundle.write(ROOT / filename, prefix / filename)
            bundle.write(ROOT / "docs/DOCKER_DEMO.md", prefix / "START-HERE.md")
            bundle.writestr(
                (prefix / "release/demo.env").as_posix(),
                f"AUTH_SECRET_KEY={token_urlsafe(32)}\n",
            )
            for directory in ("app", "frontend", "release"):
                for path in sorted((ROOT / directory).rglob("*")):
                    if (path.is_file() and "__pycache__" not in path.parts
                            and path.suffix != ".pyc"
                            and path.name != "demo.env"):
                        bundle.write(path, prefix / path.relative_to(ROOT))
            if not args.source_only:
                bundle.write(images, prefix / IMAGE_ARCHIVE)
        (temp_path / output.name).replace(output)
    print(output)


if __name__ == "__main__":
    main()
