"use client";

import { useEffect, useRef, useState } from "react";
import { Button } from "./ui";

function cameraMessage(error) {
  const name = error?.name || "";
  if (name === "NotAllowedError" || name === "PermissionDeniedError") {
    return "Camera permission was denied. Allow the camera for this site in the browser settings, then try again.";
  }
  if (name === "NotFoundError" || name === "DevicesNotFoundError") {
    return "No camera was found on this computer.";
  }
  if (name === "NotReadableError" || name === "TrackStartError" || name === "AbortError") {
    return "The camera is unavailable. It may be disconnected or in use by another application.";
  }
  return "The camera could not be opened. Use http://localhost or HTTPS. A plain http address other than localhost cannot open the camera.";
}

export default function WebcamCapture({ onCapture, onClose }) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [error, setError] = useState("");
  const [ready, setReady] = useState(false);
  const [countdown, setCountdown] = useState(null);
  const [busy, setBusy] = useState(false);

  function stop() {
    const stream = streamRef.current;
    if (stream) {
      stream.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) videoRef.current.srcObject = null;
  }

  useEffect(() => {
    let cancelled = false;
    async function start() {
      if (!navigator.mediaDevices?.getUserMedia) {
        setError("This browser cannot open a camera. Use a current Chrome, Edge, or Firefox on localhost or HTTPS.");
        return;
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: false,
          video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } },
        });
        if (cancelled) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play();
        }
        setReady(true);
      } catch (err) {
        if (!cancelled) setError(cameraMessage(err));
      }
    }
    start();
    return () => {
      cancelled = true;
      stop();
    };
  }, []);

  async function capture() {
    setError("");
    setBusy(true);
    try {
      for (let step = 3; step >= 1; step -= 1) {
        setCountdown(step);
        await new Promise((resolve) => setTimeout(resolve, 1000));
      }
      setCountdown(null);
      const video = videoRef.current;
      if (!video || !video.videoWidth) {
        setError("The camera disconnected before a frame could be captured.");
        return;
      }
      const canvas = document.createElement("canvas");
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      const context = canvas.getContext("2d");
      if (!context) {
        setError("The captured frame was not a valid image.");
        return;
      }
      context.drawImage(video, 0, 0);
      const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.92));
      if (!blob) {
        setError("The captured frame was not a valid image.");
        return;
      }
      stop();
      await onCapture(blob);
    } finally {
      setBusy(false);
      setCountdown(null);
    }
  }

  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-600">
        Face the camera, keep one person in frame, and hold still. The browser only captures a frame. The server decides the match.
      </p>
      {error && <p className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-900">{error}</p>}
      <div className="relative overflow-hidden rounded-xl bg-slate-950">
        <video ref={videoRef} playsInline muted className="aspect-video w-full object-cover" />
        {countdown && (
          <div className="absolute inset-0 flex items-center justify-center bg-slate-950/40 text-6xl font-semibold text-white">{countdown}</div>
        )}
      </div>
      <div className="flex gap-2">
        <Button type="button" onClick={capture} disabled={!ready || busy}>
          {busy ? "Capturing…" : "Capture and verify"}
        </Button>
        <Button
          type="button"
          tone="quiet"
          onClick={() => {
            stop();
            onClose();
          }}
        >
          Close camera
        </Button>
      </div>
    </div>
  );
}
