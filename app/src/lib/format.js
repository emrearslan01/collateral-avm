// Number formatting used everywhere in the app (Polish złoty, space as thousands separator).
const spaced = (value) => Math.round(value).toString().replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0");

export const pln = (value) => `${spaced(value)}\u00a0PLN`;
export const plnRounded = (value) => pln(Math.round(value / 1000) * 1000);     // valuations: nearest 1 000
export const plnMillions = (value) =>
  Math.abs(value) >= 1e9 ? `${(value / 1e9).toFixed(2)}\u00a0bn PLN` : `${(value / 1e6).toFixed(1)}\u00a0m PLN`;
export const number = (value) => spaced(value);
export const pct = (value, digits = 1) => `${value.toFixed(digits)}%`;
export const signedPct = (value, digits = 1) => `${value > 0 ? "+" : value < 0 ? "\u2212" : ""}${Math.abs(value).toFixed(digits)}%`;
