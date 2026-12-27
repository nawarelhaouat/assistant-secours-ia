"""Download (once) the speech recognition model used by POST /api/transcribe.

Usage, from the root of the project:
    python scripts/setup_speech.py                 # into models/speech
    python scripts/setup_speech.py --check-only

Only needs Python. Downloads Whisper large-v3-turbo (int8, about 560 MB) and the Silero voice
detector from the official sherpa-onnx releases on GitHub, checks their SHA-256, and keeps
1 GB on the disk. After that, no Internet access is needed.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import sys
import tarfile
import urllib.error
import urllib.request
from pathlib import Path

RELEASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models"
ARCHIVE = "sherpa-onnx-whisper-turbo.tar.bz2"
ARCHIVE_SIZE = 563_790_207
ARCHIVE_SHA256 = "b11acbbcd660b44a8e0df33724feb5aaa709cf65668f2823d59f656312544f22"
DETECTOR = "silero_vad.onnx"
DETECTOR_SIZE = 643_854
DETECTOR_SHA256 = "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"
# Same names as MODEL_FILES in api/app/speech/recognizer.py.
WHISPER_FILES = ("turbo-encoder.int8.onnx", "turbo-decoder.int8.onnx", "turbo-tokens.txt")

DEFAULT_DIR = Path(__file__).resolve().parent.parent / "models" / "speech"


def download(name: str, size: int, sha256: str, target: Path) -> None:
    """Resumes an interrupted download: the file is large and connections can be slow."""
    partial = target.with_name(target.name + ".part")
    done = partial.stat().st_size if partial.exists() else 0
    if done < size:
        headers = {"Range": f"bytes={done}-"} if done else {}
        request = urllib.request.Request(f"{RELEASE}/{name}", headers=headers)
        with urllib.request.urlopen(request, timeout=60) as response:
            shown = -1
            with partial.open("ab" if response.status == 206 else "wb") as out:
                while chunk := response.read(1 << 20):
                    out.write(chunk)
                    step = 20 * out.tell() // size
                    if step != shown:
                        shown = step
                        print(f"  {name}: {step * 5} %", flush=True)
        if partial.stat().st_size < size:
            raise RuntimeError(f"{name}: connection cut, run the command again to resume")
    digest = hashlib.sha256()
    with partial.open("rb") as file:
        while chunk := file.read(1 << 20):
            digest.update(chunk)
    if digest.hexdigest() != sha256:
        partial.unlink()
        raise RuntimeError(f"{name}: unexpected content, deleted. Run the command again")
    os.replace(partial, target)


def extract(archive: Path, folder: Path) -> None:
    """Only the files that are needed, each one by name."""
    wanted = set(WHISPER_FILES)
    with tarfile.open(archive, "r:bz2") as tar:
        for member in tar:
            name = Path(member.name).name
            source = tar.extractfile(member) if member.isfile() and name in wanted else None
            if source is None:
                continue
            print(f"  {name}", flush=True)
            partial = folder / f"{name}.part"
            with source, partial.open("wb") as out:
                shutil.copyfileobj(source, out, 1 << 20)
            os.replace(partial, folder / name)
            wanted.discard(name)
    if wanted:
        raise RuntimeError(f"missing in the archive: {', '.join(sorted(wanted))}")


def missing_files(folder: Path) -> list[str]:
    return [name for name in (*WHISPER_FILES, DETECTOR) if not (folder / name).is_file()]


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR, help="folder of the model")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()

    missing = missing_files(args.dir)
    if not missing:
        print(f"[OK] speech model installed in {args.dir}")
        return 0
    if args.check_only:
        print(f"[MISSING] {', '.join(missing)} in {args.dir}")
        return 1
    try:
        args.dir.mkdir(parents=True, exist_ok=True)
        if DETECTOR in missing:
            download(DETECTOR, DETECTOR_SIZE, DETECTOR_SHA256, args.dir / DETECTOR)
        if any(name in missing for name in WHISPER_FILES):
            archive = args.dir / ARCHIVE
            if not archive.is_file():
                download(ARCHIVE, ARCHIVE_SIZE, ARCHIVE_SHA256, archive)
            print("Extracting (one to three minutes)...", flush=True)
            extract(archive, args.dir)
            archive.unlink()
    except (OSError, RuntimeError, tarfile.TarError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    print(f"[OK] speech model installed in {args.dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
