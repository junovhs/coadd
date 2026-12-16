import { applyTone } from "./tone-balance.js?v=tone-suite-1";
import { hybridChannels, makeHybridGrade, makeWavelengthGrade, paintHybrid, paintWavelength, visibility, xrayHybridChannels } from "./hybrid.js";
import { exportMasks } from "./masks.js";
import { firstIndexAtOrAfter, makeGrade, prepareNativeRows } from "./render.js?v=native-view-2";

export function nativeRender({ metadata, folder, settings, layers, layerOrder, selected, planes, repairs,
  cleanup, turns, mirrored, readBytes, readRepairs, tone }) {
  const [width, height] = metadata.parent_pixels;
  const clean = cleanup && selected < 0;
  const regionLayers = (row, count) => exportMasks(layers, metadata.width, metadata.height, width, height, row, count);
  const frame = { width, height, turns, mirrored, stripRows: metadata.stripRows ?? 128,
    magnetic: metadata.magnetic, settings, selected };
  if (metadata.hybrid) {
    const grade = metadata.xray ? makeWavelengthGrade(settings, layers, 2, layerOrder) : makeHybridGrade(settings, layers, layerOrder);
    const paint = metadata.xray ? paintWavelength : paintHybrid;
    const stride = metadata.xray ? xrayHybridChannels : hybridChannels;
    let patch;
    frame.render = async (row, count, x0 = 0, x1 = width) => {
      if (clean && repairs) patch ??= readBytes(folder + "optical-repair-8k.bin")
        .then(bytes => readRepairs(bytes, width * height, 2));
      const [bytes, corrections] = await Promise.all([readBytes(folder + "strips/" + row + ".f32"), patch]);
      const data = new Float32Array(bytes);
      if (data.length !== count * width * stride) throw new Error("Unexpected native strip length.");
      const colStart = Math.max(0, Math.min(width, x0 | 0));
      const colEnd = Math.max(colStart, Math.min(width, x1 | 0));
      const span = colEnd - colStart;
      const out = new Uint8ClampedArray(count * span * 4);
      const stripGrade = { ...grade, layers: regionLayers(row, count) };
      if (colStart === 0 && colEnd === width) {
        let record = corrections ? firstIndexAtOrAfter(corrections.indices, row * width) : 0;
        for (let i = 0, j = 0; j < out.length; i += stride, j += 4) {
          if (corrections?.indices[record] === row * width + j / 4) {
            const offset = record++ * 2;
            paint(out, j, data, i, stripGrade, selected, corrections.values[offset], corrections.values[offset + 1]);
          } else paint(out, j, data, i, stripGrade, selected);
        }
      } else {
        for (let dy = 0; dy < count; dy++) {
          const globalRow = (row + dy) * width;
          let record = corrections ? firstIndexAtOrAfter(corrections.indices, globalRow + colStart) : 0;
          let i = (dy * width + colStart) * stride;
          let j = dy * span * 4;
          for (let x = colStart; x < colEnd; x++, i += stride, j += 4) {
            if (corrections?.indices[record] === globalRow + x) {
              const offset = record++ * 2;
              paint(out, j, data, i, stripGrade, selected, corrections.values[offset], corrections.values[offset + 1]);
            } else paint(out, j, data, i, stripGrade, selected);
          }
        }
      }
      return applyTone(out,tone);
    };
  } else {
    const mono = selected === metadata.luminanceLayer;
    const prepare = () => Promise.all([
      readBytes(folder + "native-vis.f32"), clean ? readBytes(folder + "native-repair.bin") : null,
    ]).then(([bytes, nativePatch]) => {
      const vis = new Float32Array(bytes);
      if (vis.length !== width * height || (nativePatch && nativePatch.byteLength % 8)) {
        throw new Error("Unexpected native layer size.");
      }
      return prepareNativeRows({ width, height, previewWidth: metadata.width, previewHeight: metadata.height,
        planes, vis, nativePatch, colorPatch: repairs, clean, mono, grade: makeGrade(settings, metadata.skyStep) });
    });
    let ready;
    frame.render = async (row, count, x0 = 0, x1 = width) => {
      const paint = await (ready ??= prepare());
      const out = paint(row, count);
      if (!mono) {
        const [layer] = regionLayers(row, count);
        for (let j = 3; j < out.length; j += 4) out[j] *= visibility(layer, (j - 3) / 4);
      }
      const toned = applyTone(out,tone);
      // The 100% view asks for its visible columns only.
      const colStart = Math.max(0, Math.min(width, x0 | 0));
      const colEnd = Math.max(colStart, Math.min(width, x1 | 0));
      if (colStart === 0 && colEnd === width) return toned;
      const rows = toned.length / (width * 4);
      const span = colEnd - colStart;
      const cropped = new Uint8ClampedArray(rows * span * 4);
      for (let y = 0; y < rows; y++) {
        cropped.set(toned.subarray((y * width + colStart) * 4, (y * width + colEnd) * 4), y * span * 4);
      }
      return cropped;
    };
  }
  return frame;
}

export function nativeStripDrawer(canvas, { width, height, turns, mirrored }) {
  canvas.width = turns % 2 ? height : width;
  canvas.height = turns % 2 ? width : height;
  const context = canvas.getContext("2d");
  if (turns === 0 && !mirrored) {
    return (row, count, out) => context.putImageData(new ImageData(out, width, count), 0, row);
  }
  const strip = document.createElement("canvas");
  strip.width = width;
  context.imageSmoothingEnabled = false;
  context.translate(canvas.width / 2, canvas.height / 2);
  context.rotate(turns * Math.PI / 2);
  if (mirrored) context.scale(-1, 1);
  return (row, count, out) => {
    strip.height = count;
    strip.getContext("2d").putImageData(new ImageData(out, width, count), 0, 0);
    context.drawImage(strip, -width / 2, row - height / 2);
  };
}
