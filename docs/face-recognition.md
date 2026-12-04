# Face recognition

The production adapter is OpenCV YuNet for detection and OpenCV SFace for comparison. The package is `opencv-python-headless` 4.14.0.94. `face_recognition` and `dlib` are not used. A second OpenCV distribution is not installed.

This is not a liveness detector. A printed photo or a face on a screen can still score as a match. The school has to treat that as a residual risk. No accuracy percentage is claimed.

## Installed API

Checked against the installed `cv2` module:

- `cv2.FaceDetectorYN.create(model, "", input_size, score_threshold, nms_threshold, top_k)` then `setInputSize((width, height))`.
- `detect` returns `retval, faces`. `faces` is `None` when nobody is found. A blank 320×240 image returned a count of zero (`no_face`).
- A detection row has 15 values. The score is at index 14. The box is `x, y, w, h`.
- `cv2.FaceRecognizerSF.create(model, "")`.
- `alignCrop` then `feature` produces a `(1, 128)` float32 vector.
- `cv2.FaceRecognizerSF_FR_COSINE` is `0`. `match(a, b, FR_COSINE)` is cosine similarity. Identical features score about `1.0`. Higher is more similar.
- `cv2.FaceRecognizerSF_FR_NORM_L2` is `1`. That call is a distance. Identical features score `0.0`.

The adapter uses cosine similarity only. It does not use a Euclidean threshold of 0.6.

A random pair of features scored about 0.31 cosine during a local check, which is below the starting threshold. That single pair is an illustration of the metric, not an evaluation.

## Models

Download from the OpenCV Zoo. The files are gitignored.

```powershell
python -m app.scripts.download_models
```

| File | SHA-256 |
| --- | --- |
| `face_detection_yunet_2023mar.onnx` | `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` |
| `face_recognition_sface_2021dec.onnx` | `0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79` |

URLs:

- `https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx`
- `https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx`

Embeddings are stored as the ASCII prefix `SF1` plus the float32 bytes, then encrypted with Fernet (`FACE_EMBEDDING_KEY`). Photos are not written to disk.

## Decision rules

Defaults, all configurable in settings:

| Check | Default | Result when it fails |
| --- | --- | --- |
| Models missing or not loaded | must be loaded | `DEVICE_ERROR` (`Device error`). Never a match |
| Face count | exactly one | `NO_FACE_DETECTED` or `MULTIPLE_FACES_DETECTED` |
| YuNet score | 0.9, NMS 0.3, top 5000 | a weak box is not a detection |
| Box size | at least 50 px on the short side | `NO_FACE_DETECTED`, message `Face too small` |
| Laplacian variance | 0, which disables the blur gate | `Poor face image` when a future calibration sets a floor |
| Cosine similarity | 0.363 | `FACE_MISMATCH` |
| Templates | only the RFID-selected student | `FACE_MISMATCH`, message `No face template`, when that student has none |

`0.363` is the starting threshold used by the OpenCV Zoo SFace sample. It is model-specific. It is not a measured false-accept rate for this school, this camera, or this lighting.

## Calibration

Collect genuine pairs (two photos of the same consenting person) and non-match pairs (different people), taken at the distances and angles the node will see. Run:

```powershell
python -m app.scripts.calibrate_threshold --reference person-a.jpg --genuine-dir genuine --other-dir others
```

`--reference` is one photo of the person. `--genuine-dir` holds other photos of that person. `--other-dir` holds photos of different people. The script prints cosine scores and, at candidate thresholds from 0.20 to 0.60, how many of those files would be rejected or accepted. It does not change the live threshold and it does not print an accuracy percentage. A person then sets `sface_cosine_threshold` in Settings.

Expect the score to move with lighting, distance, glasses, and the angle to the camera. Recalibrate if the camera or the room changes. Keep the sample set out of Git if it contains identifiable photos.

## Tests versus the real adapter

Pytest injects a scripted adapter at the service boundary. That adapter is identified by name and lives under `tests/`. It matches only when the template bytes passed into `verify` equal the token painted into the probe image. One test enrolls two students and asserts that a scan of the first card compares only the first student's template ids.

The real adapter is still constructed in two tests: one with an empty model directory, which must return an error rather than a match, and one with the zoo files present, which must return `no_face` for a blank image. CI skips the second test when the ONNX files are not installed. The dashboard shows the adapter's own message, either operational or needs configuration.

## Webcam in the development simulator

The Development Simulation page can open `navigator.mediaDevices.getUserMedia`, show a preview, wait three seconds, and POST one JPEG to `POST /api/v1/verification/{session_id}/image`. The browser does not choose the student and does not decide the match. The session id came from the RFID scan. The server still compares only that student's templates and does not store the JPEG. Tracks are stopped when verification finishes, the panel closes, or the page is left.

Browsers expose the camera on `http://localhost` (or `http://127.0.0.1`) and on HTTPS. Another plain `http` origin is blocked by the browser. A missing camera, a denied permission, or a camera that is already in use is reported in the page. Those cases are not a face mismatch.

## Enrollment

An administrator submits a JPEG or PNG with `consent_acknowledged` set. The same detector rules apply. The consent row records purpose `attendance_verification`, the actor, and the time. Deleting the enrollment deletes templates and revokes consent. Multiple active templates for one student are allowed; verification keeps the best cosine score against that student only.
