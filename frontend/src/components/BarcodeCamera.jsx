import { useEffect, useEffectEvent, useRef, useState } from "react";
import { Feedback } from "./Feedback";

const retryableErrors = new Set(["NotFoundException", "ChecksumException", "FormatException"]);

export default function BarcodeCamera({ onScan, active, onActiveChange, disabled }) {
  const video = useRef(null);
  const [error, setError] = useState(null);
  const reportResult = useEffectEvent((result, failure) => {
    onActiveChange(false);
    if (failure) setError(failure);
    if (result) {
      void onScan(result.getText());
    }
  });

  useEffect(() => {
    if (!active) return;
    const preview = video.current;
    let stopped = false;
    let stream;
    let controls;

    function stop() {
      if (stopped) return;
      stopped = true;
      controls?.stop();
      stream?.getTracks().forEach((track) => track.stop());
      preview.srcObject = null;
    }

    async function scan() {
      try {
        const { BrowserMultiFormatReader } = await import("@zxing/browser");
        if (stopped) return;
        stream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: { ideal: "environment" },
            width: { ideal: 1920 },
            height: { ideal: 1080 },
            frameRate: { ideal: 30 },
          },
          audio: false,
        });
        if (stopped) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }
        const track = stream.getVideoTracks()[0];
        track?.addEventListener("ended", () => {
          if (stopped) return;
          stop();
          reportResult(null, "Camera disconnected. Open it again to retry.");
        }, { once: true });

        const reader = new BrowserMultiFormatReader(
          undefined,
          {
            delayBetweenScanAttempts: 100,
            delayBetweenScanSuccess: 300,
          }
        );
        const scanner = await reader.decodeFromStream(stream, preview, (result, scanError, scanControls) => {
          if (stopped || (!result && retryableErrors.has(scanError?.getKind?.()))) return;
          // Accept only the first result from each explicit camera activation.
          controls = scanControls;
          stop();
          reportResult(result, result ? null : "Could not read the camera feed. Open it again to retry.");
        });
        // ZXing can deliver a result before its startup promise resolves.
        if (stopped && !controls) scanner.stop();
        if (!stopped) controls = scanner;
      } catch {
        if (stopped) return;
        stop();
        reportResult(null, "Could not open the camera. Check camera permissions and try again.");
      }
    }

    void scan();
    return stop;
  }, [active]);

  function toggle() {
    if (active) {
      onActiveChange(false);
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      setError("Camera access requires HTTPS or localhost.");
      return;
    }
    setError(null);
    onActiveChange(true);
  }

  return (
    <div className="stack">
      <button type="button" className="button secondary self-start" disabled={disabled && !active}
        onClick={toggle}>{active ? "Stop camera" : "Scan barcode"}</button>
      {active && <>
        <video ref={video} autoPlay muted playsInline aria-label="Barcode camera preview"
          style={{ width: "100%", maxWidth: 480, borderRadius: 8 }} />
        <p>Hold the barcode steady in good lighting. Slowly adjust the distance until it is clear.</p>
      </>}
      <Feedback error={error} />
    </div>
  );
}
