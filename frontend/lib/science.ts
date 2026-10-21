import data from "@/lib/science.json";

/**
 * The science the public pages state, from `science.json`. The backend suite checks every value
 * there against the code (`backend/tests/test_public_science.py`), so pages that render from here
 * cannot fall behind a science change.
 */
export const SCIENCE = data;

export type IndexKey = "NDWI" | "MNDWI" | "NDCI" | "NDTI" | "NDVI" | "WRI";
export type IndexRole = "water" | "scored" | "shown";

export type IndexFact = {
  key: IndexKey;
  name: string;
  expr: string;
  bands: string[];
  role: IndexRole;
  reference?: string;
  what: string;
};

export const INDEX_FACTS = data.indices as IndexFact[];

export const ROLE_LABEL: Record<IndexRole, string> = {
  water: "Water test",
  scored: "In the score",
  shown: "Shown only",
};

const BAND_NAMES: Record<string, string> = {
  green: "Green",
  red: "Red",
  red_edge: "Red edge",
  nir: "NIR",
  swir: "SWIR",
};

/** A formula as people read it: "(green - nir) / (green + nir)" -> "(Green − NIR) / (Green + NIR)". */
export function readableFormula(expr: string): string {
  return expr.replace(/[a-z_]+/g, (band) => BAND_NAMES[band] ?? band).replace(/ - /g, " − ");
}

export function indexFact(key: IndexKey): IndexFact {
  const fact = INDEX_FACTS.find((f) => f.key === key);
  if (!fact) throw new Error(`no published facts for ${key}`);
  return fact;
}

/** 0.33 -> "33": score edges as the app shows scores (0–100). */
export const points = (fraction: number) => String(Math.round(fraction * 100));
