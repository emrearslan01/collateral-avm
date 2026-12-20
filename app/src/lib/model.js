// Loads the three ONNX models and runs them in the browser (WebAssembly, no server).
import * as ort from "onnxruntime-web/wasm";
import { buildFeatures, toPrices } from "./features.js";

const MODEL_NAMES = ["q10", "q50", "q90"];
let sessionsPromise = null;

// `loadBytes(name)` returns the bytes of one model file. The app fetches them; the unit
// test reads them from disk.
export function loadModels(loadBytes) {
  if (!sessionsPromise) {
    ort.env.wasm.numThreads = 1;                 // GitHub Pages cannot enable multi-threading
    sessionsPromise = Promise.all(MODEL_NAMES.map(async (name) =>
      ort.InferenceSession.create(await loadBytes(name), { executionProviders: ["wasm"] })));
  }
  return sessionsPromise;
}

// Values several flats in one call. Returns one { q10, q50, q90, ... } per flat.
export async function valueFlats(sessions, flats, market, tables) {
  const built = flats.map((flat) => buildFeatures(flat, market, tables));
  const width = tables.columns.length;
  const data = new Float32Array(built.length * width);
  built.forEach((item, row) => data.set(item.vector, row * width));
  const input = new ort.Tensor("float32", data, [built.length, width]);

  const outputs = [];
  for (const session of sessions) {             // one after another: the wasm backend is single-threaded
    const result = await session.run({ [session.inputNames[0]]: input });
    outputs.push(result[session.outputNames[0]].data);
  }
  return built.map((item, row) => ({
    ...toPrices(outputs.map((values) => values[row]), tables.calibration_delta, item.baselinePrice),
    baselinePrice: item.baselinePrice,
    encoding: item.encoding,
  }));
}
