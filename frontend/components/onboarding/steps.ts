import { ArtClearAnswer, ArtPickWater, ArtSatelliteReads } from "@/components/art/illustrations";

/** How AquaLens works in three steps: the app's onboarding and the landing page show the same. */
export const STEPS = [
  {
    Art: ArtPickWater,
    title: "Pick the water you look after",
    body: "Search a lake or reservoir, paste coordinates or tap the map. AquaLens traces the shoreline for you.",
  },
  {
    Art: ArtSatelliteReads,
    title: "The satellite reads it",
    body: "The clearest free Sentinel-2 image of the last weeks is scored for algae, sediment and how much water it could see.",
  },
  {
    Art: ArtClearAnswer,
    title: "Get a clear answer",
    body: "A risk level, what it means for swimming, pets, fishing and drinking water, and how sure it is. About a minute.",
  },
] as const;
