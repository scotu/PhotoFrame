// Image pipeline for the Inky Frame 7.3" (7-colour ACeP panel).
// Shared by the upload page (browser) and the research scripts (node).
// Pixels are RGBA Uint8ClampedArray / Uint8Array, like canvas ImageData.

export const WIDTH = 800;
export const HEIGHT = 480;

// Colours PicoGraphics matches against, in panel index order
// (pimoroni-pico libraries/pico_graphics/pico_graphics.hpp, PicoGraphics_PenInky7).
export const DEVICE_PALETTE = [
    [0, 0, 0],       // black
    [255, 255, 255], // white
    [0, 255, 0],     // green
    [0, 0, 255],     // blue
    [255, 0, 0],     // red
    [255, 255, 0],   // yellow
    [255, 128, 0],   // orange
];

// What the panel actually shows: Pimoroni's measured colours, kept as a comment
// next to DEVICE_PALETTE in the same header. Used for previews and smooth dithering.
export const PANEL_PALETTE = [
    [0x2b, 0x2a, 0x37],
    [0xdc, 0xcb, 0xba],
    [0x35, 0x56, 0x33],
    [0x33, 0x31, 0x47],
    [0x9c, 0x3b, 0x2e],
    [0xd3, 0xa9, 0x34],
    [0xab, 0x58, 0x37],
];

// ---------------------------------------------------------------------------
// Device emulation: what jpegdec + PicoGraphics do with an uploaded JPEG.

const DITHER16_PATTERN = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];

// RGB::distance from pico_graphics.hpp ("redmean" approximation, integer maths)
function deviceDistance(r, g, b, p) {
    const rmean = Math.trunc((r + p[0]) / 2);
    const rx = r - p[0], gx = g - p[1], bx = b - p[2];
    return Math.abs(Math.floor(((512 + rmean) * rx * rx) / 256) + 4 * gx * gx + Math.floor(((767 - rmean) * bx * bx) / 256));
}

function deviceClosest(r, g, b) {
    let best = -1, bestDistance = Infinity;
    for (let i = 0; i < DEVICE_PALETTE.length; i++) {
        const d = deviceDistance(r, g, b, DEVICE_PALETTE[i]);
        if (d < bestDistance) { best = i; bestDistance = d; }
    }
    return best;
}

const luminance = ([r, g, b]) => r * 21 + g * 72 + b * 7;

let candidateCache = null;

// PicoGraphics_PenInky7::set_pixel_dither builds 16 candidates for each of 512
// colours (3 bits per channel) and picks one with a 4x4 ordered pattern.
function buildCandidateCache() {
    candidateCache = [];
    for (let i = 0; i < 512; i++) {
        const r = (i & 0x1c0) >> 1, g = (i & 0x38) << 2, b = (i & 0x7) << 5;
        const col = [r | (r >> 3) | (r >> 6), g | (g >> 3) | (g >> 6), b | (b >> 3) | (b >> 6)];
        const error = [0, 0, 0];
        const candidates = [];
        for (let n = 0; n < 16; n++) {
            const c = deviceClosest(col[0] + error[0], col[1] + error[1], col[2] + error[2]);
            candidates.push(c);
            for (let k = 0; k < 3; k++) error[k] += col[k] - DEVICE_PALETTE[c][k];
        }
        candidates.sort((a, b) => luminance(DEVICE_PALETTE[b]) - luminance(DEVICE_PALETTE[a]));
        candidateCache.push(candidates);
    }
}

// Palette indices the device draws for decoded JPEG pixels (jpeg.decode() default dither=True).
export function deviceDither(rgba, width, height) {
    if (!candidateCache) buildCandidateCache();
    const out = new Uint8Array(width * height);
    for (let y = 0; y < height; y++) {
        for (let x = 0; x < width; x++) {
            const p = (y * width + x) * 4;
            // jpegdec hands PicoGraphics RGB565, which RGB(RGB565) widens without bit replication
            const r = rgba[p] & 0xf8, g = rgba[p + 1] & 0xfc, b = rgba[p + 2] & 0xf8;
            const key = ((r & 0xe0) << 1) | ((g & 0xe0) >> 2) | ((b & 0xe0) >> 5);
            out[y * width + x] = candidateCache[key][DITHER16_PATTERN[(x & 3) | ((y & 3) << 2)]];
        }
    }
    return out;
}

// ---------------------------------------------------------------------------
// Colour maths

const SRGB_TO_LINEAR = new Float32Array(256);
for (let i = 0; i < 256; i++) {
    const c = i / 255;
    SRGB_TO_LINEAR[i] = c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
}

function linearToSrgb8(c) {
    c = c <= 0 ? 0 : c >= 1 ? 1 : c;
    return Math.round(255 * (c <= 0.0031308 ? c * 12.92 : 1.055 * c ** (1 / 2.4) - 0.055));
}

// OKLab (Björn Ottosson), from linear sRGB
function linearToOklab(r, g, b) {
    const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
    const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
    const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
    return [
        0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
        1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
        0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
    ];
}

function oklabToLinear(L, a, b) {
    const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3;
    const m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3;
    const s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
    return [
        4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
    ];
}

// ---------------------------------------------------------------------------
// Adjustments, applied to the photo before it is dithered.
//
//   exposure    multiplies linear light (1 = unchanged)
//   contrast    S-curve strength around mid grey in OKLab lightness (0 = unchanged)
//   saturation  OKLab chroma multiplier (1 = unchanged)
//   autoLevels  stretch the 0.5%..99.5% lightness range to full black..white

export const DEFAULT_ADJUSTMENTS = { exposure: 1, contrast: 0, saturation: 1, autoLevels: false };

function lightnessPercentiles(rgba, lowFraction, highFraction) {
    const histogram = new Uint32Array(1024);
    let count = 0;
    for (let p = 0; p < rgba.length; p += 4) {
        const [L] = linearToOklab(SRGB_TO_LINEAR[rgba[p]], SRGB_TO_LINEAR[rgba[p + 1]], SRGB_TO_LINEAR[rgba[p + 2]]);
        histogram[Math.min(1023, Math.max(0, Math.round(L * 1023)))]++;
        count++;
    }
    const find = (fraction) => {
        let seen = 0;
        for (let i = 0; i < 1024; i++) {
            seen += histogram[i];
            if (seen >= fraction * count) return i / 1023;
        }
        return 1;
    };
    return [find(lowFraction), find(highFraction)];
}

export function adjust(rgba, settings) {
    const { exposure, contrast, saturation, autoLevels } = { ...DEFAULT_ADJUSTMENTS, ...settings };
    const out = new Uint8ClampedArray(rgba.length);
    let low = 0, high = 1;
    if (autoLevels) {
        [low, high] = lightnessPercentiles(rgba, 0.005, 0.995);
        if (high - low < 0.05) { low = 0; high = 1; }
    }
    for (let p = 0; p < rgba.length; p += 4) {
        const lin = [0, 1, 2].map((k) => SRGB_TO_LINEAR[rgba[p + k]] * exposure);
        let [L, a, b] = linearToOklab(...lin);
        L = (L - low) / (high - low);
        if (contrast) {
            // smooth S-curve blended in by `contrast`, keeps 0, 0.5 and 1 fixed
            const t = Math.min(1, Math.max(0, L));
            const curved = t < 0.5 ? 2 * t * t : 1 - 2 * (1 - t) * (1 - t);
            L = L + contrast * (curved - t);
        }
        a *= saturation;
        b *= saturation;
        const [r, g, bl] = oklabToLinear(L, a, b);
        out[p] = linearToSrgb8(r);
        out[p + 1] = linearToSrgb8(g);
        out[p + 2] = linearToSrgb8(bl);
        out[p + 3] = 255;
    }
    return out;
}

// ---------------------------------------------------------------------------
// Smooth dithering: error diffusion against the colours the panel really shows.
// The photo's black..white range is first mapped onto the panel's black..white,
// so the error being diffused is error the panel can actually correct.

const KERNELS = {
    // [dx, dy, weight]; weights of Atkinson sum to 3/4 on purpose (it drops some error)
    floyd: [[1, 0, 7 / 16], [-1, 1, 3 / 16], [0, 1, 5 / 16], [1, 1, 1 / 16]],
    atkinson: [[1, 0, 1 / 8], [2, 0, 1 / 8], [-1, 1, 1 / 8], [0, 1, 1 / 8], [1, 1, 1 / 8], [0, 2, 1 / 8]],
};

// Faces of the convex hull of the palette in linear RGB: every colour a dither can
// produce lies inside it. Brute force is fine for 7 points.
function hullFaces(points) {
    const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
    const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
    const faces = [];
    for (let i = 0; i < points.length; i++) {
        for (let j = i + 1; j < points.length; j++) {
            for (let k = j + 1; k < points.length; k++) {
                let normal = cross(sub(points[j], points[i]), sub(points[k], points[i]));
                const sides = points.map((p) => dot(normal, sub(p, points[i])));
                if (sides.every((s) => s <= 1e-9)) faces.push([normal, dot(normal, points[i])]);
                else if (sides.every((s) => s >= -1e-9)) {
                    normal = normal.map((v) => -v);
                    faces.push([normal, dot(normal, points[i])]);
                }
            }
        }
    }
    return faces;
}

const Y = (c) => 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];

// Pull a colour straight towards the panel's grey of the same brightness until the
// panel can mix it. Keeps the hue; without this, error diffusion turns skies green.
function makeGamutMapper(paletteLinear) {
    const faces = hullFaces(paletteLinear);
    const black = paletteLinear[0], white = paletteLinear[1];
    const yBlack = Y(black), yWhite = Y(white);
    const inside = (c) => faces.every(([n, d]) => n[0] * c[0] + n[1] * c[1] + n[2] * c[2] <= d + 1e-7);
    return (c) => {
        if (inside(c)) return c;
        const s = Math.min(1, Math.max(0, (Y(c) - yBlack) / (yWhite - yBlack)));
        const grey = [0, 1, 2].map((k) => black[k] + s * (white[k] - black[k]));
        let lo = 0, hi = 1;
        for (let step = 0; step < 10; step++) {
            const t = (lo + hi) / 2;
            if (inside([0, 1, 2].map((k) => grey[k] + t * (c[k] - grey[k])))) lo = t; else hi = t;
        }
        return [0, 1, 2].map((k) => grey[k] + lo * (c[k] - grey[k]));
    };
}

export function errorDiffusionDither(rgba, width, height, { kernel = 'floyd', palette = PANEL_PALETTE, gamutMap = true } = {}) {
    const weights = KERNELS[kernel];
    const paletteLinear = palette.map((c) => c.map((v) => SRGB_TO_LINEAR[v]));
    const paletteLab = paletteLinear.map((c) => linearToOklab(...c));
    const black = paletteLinear[0], white = paletteLinear[1];
    const toGamut = gamutMap ? makeGamutMapper(paletteLinear) : (c) => c;

    const buffer = new Float32Array(width * height * 3);
    for (let i = 0, p = 0; i < buffer.length; i += 3, p += 4) {
        const mapped = toGamut([0, 1, 2].map((k) => black[k] + SRGB_TO_LINEAR[rgba[p + k]] * (white[k] - black[k])));
        buffer.set(mapped, i);
    }

    const out = new Uint8Array(width * height);
    for (let y = 0; y < height; y++) {
        const leftToRight = y % 2 === 0; // serpentine scan avoids directional streaks
        for (let n = 0; n < width; n++) {
            const x = leftToRight ? n : width - 1 - n;
            const i = (y * width + x) * 3;
            // keep the colour inside what the palette can reach before matching
            const r = Math.min(1, Math.max(0, buffer[i]));
            const g = Math.min(1, Math.max(0, buffer[i + 1]));
            const b = Math.min(1, Math.max(0, buffer[i + 2]));
            const [L, A, B] = linearToOklab(r, g, b);
            let best = 0, bestDistance = Infinity;
            for (let c = 0; c < paletteLab.length; c++) {
                const dL = L - paletteLab[c][0], dA = A - paletteLab[c][1], dB = B - paletteLab[c][2];
                const d = dL * dL + dA * dA + dB * dB;
                if (d < bestDistance) { best = c; bestDistance = d; }
            }
            out[y * width + x] = best;
            const er = r - paletteLinear[best][0], eg = g - paletteLinear[best][1], eb = b - paletteLinear[best][2];
            for (const [dx, dy, w] of weights) {
                const nx = leftToRight ? x + dx : x - dx, ny = y + dy;
                if (nx < 0 || nx >= width || ny >= height) continue;
                const j = (ny * width + nx) * 3;
                buffer[j] += er * w;
                buffer[j + 1] += eg * w;
                buffer[j + 2] += eb * w;
            }
        }
    }
    return out;
}

// ---------------------------------------------------------------------------
// Output

// Paint palette indices with the given palette (PANEL_PALETTE = preview of the panel).
export function render(indices, palette = PANEL_PALETTE) {
    const out = new Uint8ClampedArray(indices.length * 4);
    for (let i = 0; i < indices.length; i++) {
        const c = palette[indices[i]];
        out[i * 4] = c[0];
        out[i * 4 + 1] = c[1];
        out[i * 4 + 2] = c[2];
        out[i * 4 + 3] = 255;
    }
    return out;
}

const CRC_TABLE = new Uint32Array(256).map((_, n) => {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    return c;
});

function crc32(bytes) {
    let c = 0xffffffff;
    for (const byte of bytes) c = CRC_TABLE[(c ^ byte) & 0xff] ^ (c >>> 8);
    return (c ^ 0xffffffff) >>> 0;
}

function pngChunk(type, data) {
    const chunk = new Uint8Array(12 + data.length);
    const view = new DataView(chunk.buffer);
    view.setUint32(0, data.length);
    const typeAndData = chunk.subarray(4, 8 + data.length);
    typeAndData.set([...type].map((ch) => ch.charCodeAt(0)));
    typeAndData.set(data, 4);
    view.setUint32(8 + data.length, crc32(typeAndData));
    return chunk;
}

// 4-bit indexed PNG whose palette holds DEVICE_PALETTE, so the device can draw it
// exactly with pngdec's POSTERISE mode (nearest palette colour, no dithering).
export async function encodeIndexedPng(indices, width, height, palette = DEVICE_PALETTE) {
    const rowBytes = Math.ceil(width / 2);
    const raw = new Uint8Array((rowBytes + 1) * height);
    for (let y = 0; y < height; y++) {
        const row = y * (rowBytes + 1); // first byte of each row: filter type 0
        for (let x = 0; x < width; x++) {
            raw[row + 1 + (x >> 1)] |= indices[y * width + x] << (x & 1 ? 0 : 4);
        }
    }
    const compressed = new Uint8Array(await new Response(
        new Blob([raw]).stream().pipeThrough(new CompressionStream('deflate')),
    ).arrayBuffer());

    const header = new Uint8Array(13);
    const view = new DataView(header.buffer);
    view.setUint32(0, width);
    view.setUint32(4, height);
    header.set([4, 3, 0, 0, 0], 8); // bit depth 4, colour type 3 (indexed)
    const parts = [
        new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
        pngChunk('IHDR', header),
        pngChunk('PLTE', new Uint8Array(palette.flat())),
        pngChunk('IDAT', compressed),
        pngChunk('IEND', new Uint8Array()),
    ];
    return new Blob(parts, { type: 'image/png' });
}
