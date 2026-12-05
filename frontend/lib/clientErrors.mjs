export function describeRequestError(error) {
  const message = typeof error?.message === "string" ? error.message : "";
  const name = error?.name || "";
  if (
    name === "TypeError" ||
    /failed to fetch|networkerror|network request failed|load failed|econnrefused|enotfound/i.test(message)
  ) {
    return "The server could not be reached. Check that the API is running, then try again.";
  }
  if (message) return message;
  return "The request failed.";
}

export function describeCameraError(error) {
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
  if (!navigatorMediaDevices()) {
    return "This browser cannot open a camera. Use a current Chrome, Edge, or Firefox on localhost or HTTPS.";
  }
  return "The camera could not be opened. Use http://localhost or HTTPS. A plain http address other than localhost cannot open the camera.";
}

function navigatorMediaDevices() {
  return typeof navigator !== "undefined" && Boolean(navigator.mediaDevices?.getUserMedia);
}
