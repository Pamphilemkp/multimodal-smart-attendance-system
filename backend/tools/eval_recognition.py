"""Measure false-accept / false-reject on a labelled photo set with the REAL models.

    python -m tools.eval_recognition PHOTO_DIR [--threshold 0.363] [--json out.json]

PHOTO_DIR layout (one folder per consenting person, at least 3 photos each, ideally taken at the
distance, angle and lighting of the real door node, on different days):

    PHOTO_DIR/alice/1.jpg 2.jpg 3.jpg ...
    PHOTO_DIR/bob/1.jpg ...

Method: for every person the first photo is the ENROLLED template; every other photo of that
person is a genuine probe, and every photo of every other person is an impostor probe against
that template. Detection failures are counted separately (a probe the detector cannot use is a
false reject for a genuine person; it can never be a false accept).

The threshold is an input. This tool NEVER chooses or changes it. The sweep table is printed so
a human can see the trade-off, and the result is only meaningful with enough people and photos:
with N people there are only N enrolled templates, and a rate computed from a few dozen probes has
a very wide confidence interval. The 95% upper bound for zero observed errors in n trials is about
3/n (rule of three), printed below so a zero is not mistaken for "perfect".
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from app.recognition.base import TemplateView
from app.recognition.opencv_sface import OpenCvSFaceAdapter

SUFFIXES = {".jpg", ".jpeg", ".png"}


def _load(path: Path):
    return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)


def _offline_settings() -> None:
    """The adapter reads detector thresholds from settings. This tool needs no database or real
    secrets, so when no valid configuration exists it uses throw-away values for THIS process only."""
    import os
    import secrets

    from app.core.config import get_settings

    try:
        get_settings()
    except RuntimeError:
        os.environ["ENVIRONMENT"] = "test"
        for name in ("SECRET_KEY", "JWT_SECRET"):
            os.environ.setdefault(name, secrets.token_hex(32))
        from cryptography.fernet import Fernet

        os.environ.setdefault("FACE_EMBEDDING_KEY", Fernet.generate_key().decode())
        get_settings.cache_clear()


def evaluate(photo_dir: Path, threshold: float, model_dir: Path | None, min_face: int = 50) -> dict:
    _offline_settings()
    adapter = OpenCvSFaceAdapter(model_dir)
    status = adapter.status()
    if not status.operational:
        raise SystemExit(f"Recognizer not operational: {status.message}")
    people = {d.name: sorted(p for p in d.iterdir() if p.suffix.lower() in SUFFIXES) for d in sorted(photo_dir.iterdir()) if d.is_dir()}
    people = {name: files for name, files in people.items() if len(files) >= 2}
    if len(people) < 2:
        raise SystemExit("Need at least two people with two or more photos each.")
    genuine, impostor, unusable_genuine, unusable_impostor, unusable_enrol = [], [], 0, 0, []
    for name, files in people.items():
        enrolled = adapter.enroll(_load(files[0]), min_face, 0)
        if enrolled.status != "ok":
            unusable_enrol.append((name, enrolled.status))
            continue
        template = [TemplateView(template_id=1, student_id=1, embedding=enrolled.embedding)]
        for other, other_files in people.items():
            for path in (other_files[1:] if other == name else other_files):
                read = adapter.verify(_load(path), template, threshold, min_face, 0)
                bucket = genuine if other == name else impostor
                if read.score is None:
                    if other == name:
                        unusable_genuine += 1
                    else:
                        unusable_impostor += 1
                else:
                    bucket.append(read.score)
    g, i = np.array(genuine), np.array(impostor)
    total_genuine = len(g) + unusable_genuine
    sweep = []
    for t in [x / 100 for x in range(20, 61, 2)]:
        far = float((i >= t).sum()) / max(len(i), 1)
        frr = float(((g < t).sum() + unusable_genuine)) / max(total_genuine, 1)
        sweep.append({"threshold": t, "far": round(far, 4), "frr": round(frr, 4)})
    at = {
        "threshold": threshold,
        "false_accepts": int((i >= threshold).sum()),
        "impostor_probes_scored": int(len(i)),
        "false_rejects": int((g < threshold).sum() + unusable_genuine),
        "genuine_probes": int(total_genuine),
        "genuine_unusable_for_detection": int(unusable_genuine),
        "impostor_unusable_for_detection": int(unusable_impostor),
    }
    at["far"] = at["false_accepts"] / max(at["impostor_probes_scored"], 1)
    at["frr"] = at["false_rejects"] / max(at["genuine_probes"], 1)
    at["rule_of_three_upper_95_far_if_zero"] = None if at["false_accepts"] else round(3 / max(len(i), 1), 4)
    at["rule_of_three_upper_95_frr_if_zero"] = None if at["false_rejects"] else round(3 / max(total_genuine, 1), 4)
    return {
        "people": len(people),
        "enrollment_failures": unusable_enrol,
        "genuine_scores": [round(float(x), 4) for x in g],
        "impostor_scores": [round(float(x), 4) for x in i],
        "at_threshold": at,
        "sweep": sweep,
        "note": "Rates are only as good as the sample. This did not change any setting.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("photo_dir", type=Path)
    parser.add_argument("--threshold", type=float, default=0.363)
    parser.add_argument("--models", type=Path, default=Path(__file__).resolve().parents[1] / "models")
    parser.add_argument("--json", type=Path, default=None)
    args = parser.parse_args()
    report = evaluate(args.photo_dir, args.threshold, args.models)
    at = report["at_threshold"]
    print(f"People: {report['people']}  genuine probes: {at['genuine_probes']}  impostor probes scored: {at['impostor_probes_scored']}")
    rate = lambda n, d: "n/a (no usable probes)" if d == 0 else f"{n / d:.4f}"  # noqa: E731
    print(f"At threshold {at['threshold']}: FAR {at['false_accepts']}/{at['impostor_probes_scored']} = {rate(at['false_accepts'], at['impostor_probes_scored'])}   FRR {at['false_rejects']}/{at['genuine_probes']} = {rate(at['false_rejects'], at['genuine_probes'])}")
    print(f"Detection unusable: genuine {at['genuine_unusable_for_detection']}, impostor {at['impostor_unusable_for_detection']}. Enrollment failures: {report['enrollment_failures'] or 'none'}")
    if at["impostor_probes_scored"] < 100 or at["genuine_probes"] < 100:
        print("WARNING: fewer than 100 probes of a kind. These rates are anecdotes, not an evaluation.")
    print("threshold   FAR     FRR")
    for row in report["sweep"]:
        print(f"{row['threshold']:.2f}      {row['far']:.4f}  {row['frr']:.4f}")
    if args.json:
        args.json.write_text(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
