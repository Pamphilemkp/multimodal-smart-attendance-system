"""Compare genuine and non-match images with the installed SFace model.

This prints cosine scores and false-accept / false-reject counts at sample thresholds.
It does not change the live threshold and it does not claim an accuracy percentage.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np

from app.recognition.opencv_sface import COSINE_TYPE, OpenCvSFaceAdapter, unpack_embedding


def _load(path: Path):
    data = np.fromfile(path, dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        raise SystemExit(f"Could not decode {path}")
    return image


def _embedding(adapter: OpenCvSFaceAdapter, path: Path) -> bytes:
    outcome = adapter.enroll(_load(path), min_face_size=20, min_blur_variance=0)
    if outcome.status != "ok" or not outcome.embedding:
        raise SystemExit(f"{path} was not usable ({outcome.status}: {outcome.message})")
    return outcome.embedding


def _score(adapter: OpenCvSFaceAdapter, left: bytes, right: bytes) -> float:
    return float(adapter._recognizer.match(unpack_embedding(left), unpack_embedding(right), COSINE_TYPE))


def main() -> int:
    parser = argparse.ArgumentParser(description="Review SFace cosine scores. Does not apply a threshold.")
    parser.add_argument("--reference", required=True, help="One image of the enrolled person")
    parser.add_argument("--genuine-dir", required=True, help="Other images of the same person")
    parser.add_argument("--other-dir", required=True, help="Images of different people")
    args = parser.parse_args()
    adapter = OpenCvSFaceAdapter()
    if not adapter.status().operational and not adapter.status().models_installed:
        print(adapter.status().message)
        return 1
    adapter.status()
    if not adapter.status().operational:
        print(adapter.status().message)
        return 1
    reference = _embedding(adapter, Path(args.reference))
    genuine = [_score(adapter, reference, _embedding(adapter, path)) for path in sorted(Path(args.genuine_dir).glob("*")) if path.suffix.lower() in {".jpg", ".jpeg", ".png"}]
    others = [_score(adapter, reference, _embedding(adapter, path)) for path in sorted(Path(args.other_dir).glob("*")) if path.suffix.lower() in {".jpg", ".jpeg", ".png"}]
    print(f"Genuine scores ({len(genuine)}): {', '.join(f'{score:.4f}' for score in genuine) or 'none'}")
    print(f"Non-match scores ({len(others)}): {', '.join(f'{score:.4f}' for score in others) or 'none'}")
    print("threshold  false_accepts  false_rejects  genuine  non_matches")
    for step in range(20, 61, 2):
        threshold = step / 100
        false_accepts = sum(score >= threshold for score in others)
        false_rejects = sum(score < threshold for score in genuine)
        print(f"{threshold:9.2f}  {false_accepts:13d}  {false_rejects:13d}  {len(genuine):7d}  {len(others):11d}")
    print("Pick a threshold from this table and set sface_cosine_threshold in Settings.")
    print("The counts above are only for the files you supplied. They are not a school-wide accuracy claim.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
