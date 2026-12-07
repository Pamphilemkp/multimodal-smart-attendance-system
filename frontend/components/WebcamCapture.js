"use client";

import { useEffect, useRef, useState } from "react";
import { describeCameraError } from "../lib/clientErrors.mjs";
import { Button } from "./ui";

export default function WebcamCapture({ onCapture, onClose, onPhase, autoStart = false, compact = false }) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const onPhaseRef = useRef(onPhase);
  const [error, setError] = useState("");
  const [ready, setReady] = useState(false);
  const [countdown, setCountdown] = useState(null);
  const [busy, setBusy] = useState(false);
  const autoStartedRef = useRef(false);

  function stop() {
    const stream = streamRef.current;
    if (stream) {
      stream.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) videoRef.current.srcObject = null;
  }

  useEffect(() => {
    onPhaseRef.current = onPhase;
  }, [onPhase]);

  useEffect(() => {
    let cancelled = false;
    async function start() {
      if (!navigator.mediaDevices?.getUserMedia) {
        setError(describeCameraError({ name: "Unavailable" }));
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
        if (!cancelled) onPhaseRef.current?.("CAMERA_READY");
      } catch (err) {
        if (!cancelled) {
          setError(describeCameraError(err));
          onPhaseRef.current?.("VERIFICATION_PENDING");
        }
      }
    }
    start();
    return () => {
      cancelled = true;
      stop();
    };
  }, []);

  useEffect(() => {
    if (!autoStart || !ready || autoStartedRef.current) return undefined;
    autoStartedRef.current = true;
    // Deferred so the state updates inside capture() do not run synchronously in the effect.
    const timer = setTimeout(() => capture(), 0);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoStart, ready]);

  async function capture() {
    setError("");
    setBusy(true);
    onPhaseRef.current?.("CAPTURING_IMAGE");
    try {
      for (let step = 3; step >= 1; step -= 1) {
        setCountdown(step);
        await new Promise((resolve) => setTimeout(resolve, 1000));
      }
      setCountdown(null);
      const video = videoRef.current;
      if (!video || !video.videoWidth) {
        setError("The camera disconnected before a frame could be captured. Nothing was uploaded.");
        onPhaseRef.current?.("VERIFICATION_PENDING");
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
      await onCapture(blob);
      stop();
    } catch (err) {
      if (err?.name !== "ApiError" && typeof err?.status !== "number") {
        setError(describeCameraError(err));
      }
    } finally {
      setBusy(false);
      setCountdown(null);
    }
  }

  return (
    <div className="space-y-3">
      <p className={`text-sm text-slate-600 ${compact ? "hidden" : ""}`}>
        Position your face in the center of the preview. Keep one person in the frame and hold still through the countdown. This takes one fresh JPEG. The server decides the match.
      </p>
      {error && <p className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-900">{error}</p>}
      <div className="relative overflow-hidden rounded-xl bg-slate-950">
        <video ref={videoRef} playsInline muted className={`w-full object-cover ${compact ? "h-[42vh] min-h-[200px] sm:h-[48vh]" : "aspect-video"}`} />
        {!ready && !error && (
          <div className="absolute inset-0 flex items-center justify-center bg-slate-950/70 text-sm font-medium text-white">Starting the camera…</div>
        )}
        {countdown && (
          <div className="absolute inset-0 flex flex-col items-center justify-center bg-slate-950/45 text-white" aria-live="assertive">
            <span key={countdown} className="countdown-pop text-[clamp(5rem,26vw,11rem)] font-bold leading-none drop-shadow-lg">{countdown}</span>
            <span className="mt-2 text-sm font-medium tracking-wide">Hold still and look at the camera</span>
          </div>
        )}
        {busy && !countdown && (
          <div className="absolute inset-0 flex items-center justify-center bg-slate-950/55 text-base font-semibold text-white">Checking your face…</div>
        )}
      </div>
      <div className="flex gap-2">
        <Button type="button" onClick={capture} disabled={!ready || busy}>
          {busy ? "Capturing…" : autoStart ? "Try again" : "Capture and verify"}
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
