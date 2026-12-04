"""Download YuNet and SFace ONNX files from the OpenCV Zoo. They are not stored in Git."""

from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

from app.core.config import get_settings

MODELS = {
    "face_detection_yunet_2023mar.onnx": {
        "url": "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "sha256": "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    },
    "face_recognition_sface_2021dec.onnx": {
        "url": "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "sha256": "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
    },
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    target = Path(sys.argv[1] if len(sys.argv) > 1 else get_settings().recognition_model_dir)
    target.mkdir(parents=True, exist_ok=True)
    for name, spec in MODELS.items():
        path = target / name
        if path.is_file() and _sha256(path) == spec["sha256"]:
            print(f"Already present: {path}")
            continue
        print(f"Downloading {name}")
        urllib.request.urlretrieve(spec["url"], path)
        actual = _sha256(path)
        if actual != spec["sha256"]:
            path.unlink(missing_ok=True)
            print(f"Checksum mismatch for {name}. Expected {spec['sha256']} got {actual}.", file=sys.stderr)
            return 1
        print(f"Saved {path}")
    print("Model files are ready. They stay outside Git.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
