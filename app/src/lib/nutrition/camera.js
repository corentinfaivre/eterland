// Camera, photos and barcodes for the Nutrition page.
// - openCamera(video): back camera into a <video>, returns a stop() function (null when not allowed / absent).
// - snapshot(video) / fromFile(file): a ~1600 px JPEG data: URL (enough to read a plate, 20× lighter than 12 MP).
// - barcodes(): a BarcodeDetector. Native one when the browser has it (Chrome on Android), else the zxing-wasm
//   ponyfill (Safari on iPhone), its .wasm served by Eterland itself (no CDN).
import wasmUrl from 'zxing-wasm/reader/zxing_reader.wasm?url';

const MAX = 1600;
export const FORMATS = ['ean_13', 'ean_8', 'upc_a', 'upc_e', 'code_128'];

export async function openCamera(video, facingMode = 'environment') {
  if (!navigator.mediaDevices?.getUserMedia) return null;
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: false, video: { facingMode: { ideal: facingMode }, width: { ideal: 1920 }, height: { ideal: 1080 } },
    });
    video.srcObject = stream;
    video.setAttribute('playsinline', '');
    video.muted = true;
    await video.play().catch(() => {});
    const track = stream.getVideoTracks()[0];
    return {
      stop: () => stream.getTracks().forEach((t) => t.stop()),
      torch: track?.getCapabilities?.().torch ? (on) => track.applyConstraints({ advanced: [{ torch: on }] }) : null,
    };
  } catch {
    return null;
  }
}

function draw(source, w, h) {
  const scale = Math.min(1, MAX / Math.max(w, h));
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(w * scale);
  canvas.height = Math.round(h * scale);
  canvas.getContext('2d').drawImage(source, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL('image/jpeg', 0.82);
}

export function snapshot(video) {
  return draw(video, video.videoWidth, video.videoHeight);
}

export async function fromFile(file) {
  const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' }).catch(() => createImageBitmap(file));
  const url = draw(bitmap, bitmap.width, bitmap.height);
  bitmap.close?.();
  return url;
}

let detector = null;
export async function barcodes() {
  if (detector) return detector;
  if ('BarcodeDetector' in window) {
    try {
      const supported = await window.BarcodeDetector.getSupportedFormats();
      if (FORMATS.some((f) => supported.includes(f))) {
        detector = new window.BarcodeDetector({ formats: FORMATS.filter((f) => supported.includes(f)) });
        return detector;
      }
    } catch { /* fall back to the ponyfill */ }
  }
  const { BarcodeDetector, prepareZXingModule } = await import('barcode-detector/ponyfill');
  prepareZXingModule({ overrides: { locateFile: (path, prefix) => (path.endsWith('.wasm') ? wasmUrl : prefix + path) } });
  detector = new BarcodeDetector({ formats: FORMATS });
  return detector;
}
