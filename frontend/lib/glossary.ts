/**
 * Plain-English definitions for every technical term used across the app.
 *
 * Anything jargony — index acronyms, sensor terms, risk levels — should
 * be looked up here so the wording stays consistent on the landing page,
 * the session detail screen, the PDF report, and tooltips.
 */

import type { ExplainerKey } from "@/components/art/explainers";
import { SCIENCE } from "@/lib/science";

const LAB = SCIENCE.confidence;

export type GlossaryEntry = {
  /** Short label as it appears in the UI (NDWI, "Cloud cover", "Risk score"). */
  term: string;
  /** One sentence a non-expert can read in a tooltip. */
  short: string;
  /** Optional second sentence with more detail. */
  detail?: string;
  /** Optional in-app link to a more thorough explanation. */
  link?: string;
  /** Optional small diagram shown above the sentence (components/art/explainers). */
  visual?: ExplainerKey;
};

export const GLOSSARY = {
  // --- Indices --------------------------------------------------------
  ndwi: {
    term: "NDWI",
    short: "Tells us where water actually is in the scene.",
    detail:
      "Built from green and near-infrared light: water reflects more green. Above zero, together with MNDWI above zero, is the water test.",
    link: "/methodology",
  },
  mndwi: {
    term: "MNDWI",
    short: "A water-detection signal that holds up better in cities.",
    detail:
      "Same idea as NDWI but uses short-wave infrared instead of near-infrared, so concrete and rooftops are not mistaken for water.",
    link: "/methodology",
  },
  ndti: {
    term: "NDTI",
    short: "How murky or sediment-loaded the water looks.",
    visual: "murky",
    detail:
      "Higher values mean the water is reflecting more red light, which often comes from suspended sediment.",
    link: "/methodology",
  },
  ndci: {
    term: "NDCI",
    short: "How much algae the water holds, read from its colour: an early sign of a bloom.",
    visual: "algae",
    detail:
      "Uses the red-edge band that healthy algae reflect strongly. Elevated values are a heads-up, not a confirmed bloom.",
    link: "/methodology",
  },
  ndvi: {
    term: "NDVI",
    short: "Plants on the water: floating biomass or weed growing into the lake.",
    visual: "plants",
    detail:
      "Read over the water only (shore pixels are left out). A smaller part of the score than chlorophyll or turbidity.",
    link: "/methodology",
  },
  wri: {
    term: "WRI",
    short: "A second water-vs-land moisture signal.",
    detail:
      "Values above about 2.5 usually mean open water. Shown for reference; not in the score.",
    link: "/methodology",
  },

  // --- Risk -----------------------------------------------------------
  riskScore: {
    term: "Risk score",
    short:
      "A 0–100 screening score from chlorophyll, turbidity, floating plants and field reports: where to sample first, never a verdict that the water is safe.",
    detail:
      "Calculated by a deterministic formula. Chlorophyll is placed on the WHO alert levels: 12 µg/L starts Medium (33), 24 µg/L starts High (66). How well the satellite saw the water is shown separately as confidence and never changes the score.",
    link: "/methodology",
  },
  riskLow: {
    term: "Low",
    short: "The satellite sees little algae, mud or floating plants: no sign of WHO alert level 1.",
    detail: "It cannot see bacteria or chemicals, so untreated water is still not drinking water.",
    visual: "levels",
  },
  riskMedium: {
    term: "Medium",
    short:
      "The water reads like the WHO's first alert level (algae building up), or it is murky or weedy.",
    detail:
      "Keep pets out, avoid swallowing the water, and stay out where it looks green or scummy.",
    visual: "levels",
  },
  riskHigh: {
    term: "High",
    short:
      "The water reads like the WHO's second alert level (a bloom may be under way), or shows several signs together.",
    detail: "Keep people and pets out of the water and tell whoever manages it.",
    visual: "levels",
  },
  riskLevels: {
    term: "Low, Medium, High",
    short: "What one satellite photo suggests, read against the WHO's algae alert levels.",
    detail: "The 0–100 score behind it: below 33 Low, 33–65 Medium, 66 and above High.",
    visual: "levels",
    link: "/methodology",
  },
  whoLevels: {
    term: "WHO alert levels",
    short:
      "The World Health Organization's two warning points for algae in water people swim in: 12 and 24 µg/L of chlorophyll.",
    detail: "Medium starts at the first, High at the second.",
    visual: "who",
  },
  seenAgo: {
    term: "When the satellite saw it",
    short:
      "The date of the satellite photo used. Sentinel-2 passes about every 5 days, and cloud can hide the water, so the newest clear photo can be a week or two old.",
    visual: "seenAgo",
  },
  sampleFirst: {
    term: "Where to sample first",
    short:
      "Lakes in the order a lab sample would tell you most: those close to a level boundary, seen longest ago, or supplying drinking water come first.",
    visual: "sampleFirst",
    link: "/methodology",
  },
  changeChance: {
    term: "Chance a sample changes the level",
    short:
      "How likely a lab test is to put this water in a different level than the satellite did. It is higher near a boundary and when the photo is old.",
    visual: "changeChance",
  },
  drinkingSource: {
    term: "Drinking-water source",
    short:
      "Water that supplies a tap. It is sampled first, and its alerts stay on screen until someone acknowledges them.",
    visual: "drinking",
  },
  cannotSee: {
    term: "What a satellite cannot see",
    short:
      "Bacteria, parasites, toxins and dissolved chemicals are invisible from space. Only a water sample finds them.",
    visual: "cannotSee",
  },
  urgency: {
    term: "Urgency",
    short: "How fast the field team should respond.",
    detail: "Routine = next planned visit. Elevated = within a week. Immediate = within 48 hours.",
  },

  // --- Imagery / scene ------------------------------------------------
  sentinel2: {
    term: "Sentinel-2",
    short: "An ESA Earth-observation satellite that revisits each spot every ~5 days.",
    detail:
      "AquaLens uses the L2A surface-reflectance product, which is already corrected for the atmosphere.",
  },
  cloudCover: {
    term: "Cloud cover",
    short: "What percentage of the scene was hidden behind clouds.",
    detail:
      "We pick the most recent scene below the threshold you set. Lower is stricter; many lakes have plenty of clear-sky options at 30%.",
  },
  sceneId: {
    term: "Scene ID",
    short: "A unique identifier for the satellite acquisition we used.",
    detail: "Helpful if you want to cross-reference the imagery in another tool.",
  },
  provider: {
    term: "Provider",
    short: "Where the imagery came from.",
    detail: "AquaLens streams Sentinel-2 from Microsoft Planetary Computer (free, no API key).",
  },
  aoi: {
    term: "AOI",
    short: "Area of interest — the polygon we analyse.",
    detail:
      "Tap a lake and AquaLens uses its outline from the JRC Global Surface Water map; elsewhere, a square around your pin becomes the AOI.",
  },
  buffer: {
    term: "Buffer",
    short: "A small box drawn around your pin so we have an area to average over.",
  },
  bandMath: {
    term: "Band math",
    short: "Combining different colour channels of the satellite image with simple formulas.",
  },

  // --- Pipeline -------------------------------------------------------
  fieldEvidence: {
    term: "Field evidence",
    short: "Observations a field team adds (colour, odor, dead fish, recent rain, etc.).",
    detail:
      "Submitting evidence reweights the risk score and refreshes the narrative — it never overrides the satellite-derived numbers.",
  },
  reasoning: {
    term: "Reasoning",
    short: "A plain-English explanation of why the score landed where it did.",
    detail:
      "Generated by Gemini from the deterministic numbers above. The model can only describe; it cannot change the score.",
  },
  confidence: {
    term: "Confidence",
    short:
      "How well the satellite saw the water: how much of it was clear of cloud, haze and glare. It never changes the score.",
    visual: "confidence",
    detail:
      "Lowered one step each by cloud over the area, sun glint or haze on the water, a water body so narrow that every pixel touches the shore, or very patchy water. Fewer than 50 clear water pixels (0.5 ha) is not enough to score at all.",
  },
  labAccuracy: {
    term: "Lab-checked accuracy",
    short: `How close lab tests came to the algae part of the score: within ${Math.round(LAB.lab_rms_points)} points on ${Math.round(LAB.lab_within_rms_share * 100)}% of samples.`,
    detail: `Measured on ${LAB.lab_rms_samples} lab samples from western Lake Erie taken on the same days as a clear satellite image: the algae part of the score was within ${Math.round(LAB.lab_rms_points)} points of the lab on ${Math.round(LAB.lab_within_rms_share * 100)}% of them, and read ${Math.abs(Math.round(LAB.lab_bias_points))} points low on average. Labs did not measure the other parts (murkiness, plants). A score of 50 could be Low or High in the lab: the level says where to sample first, it is not a lab result.`,
  },
  chla: {
    term: "Chlorophyll-a (estimated)",
    visual: "algae",
    short:
      "How much algae is in the water, estimated from its colour. The WHO's alert levels are 12 and 24 µg/L.",
    detail:
      "Experimental: against 213 lab samples from Lake Erie it is off by about 8 µg/L and tends to read low, so a lab test is the precise number.",
  },
  limitations: {
    term: "What a satellite cannot tell",
    short:
      "What this result cannot say. It screens the water; it does not certify that it is safe.",
  },
} as const satisfies Record<string, GlossaryEntry>;

export type GlossaryKey = keyof typeof GLOSSARY;
