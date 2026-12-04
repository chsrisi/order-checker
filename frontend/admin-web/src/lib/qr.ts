import { drawingSVG, qrcode } from 'bwip-js/browser'

/**
 * An SVG QR code for [text] (bwip-js, V2_DEVICE_CONTROL_DELTA DC13). Only the QR encoder is
 * imported, so the rest of bwip-js stays out of the bundle. The SVG holds paths only (no text),
 * so it is safe to put into the page.
 */
export function qrSvg(text: string, scale = 4): string {
  return qrcode({ bcid: 'qrcode', text, scale, padding: 2 }, drawingSVG())
}

/** "ABCD1234" → "ABCD-1234", easier to read out and type. */
export function groupCode(code: string): string {
  return code.length === 8 ? `${code.slice(0, 4)}-${code.slice(4)}` : code
}
