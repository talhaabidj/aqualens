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
    body: "The newest free Sentinel-2 image of the last weeks that sees the water through the cloud is scored for algae and sediment, with how much water it could see.",
  },
  {
    Art: ArtClearAnswer,
    title: "Get a clear answer",
    body: "A risk level, what it means for swimming, pets, fishing and drinking water, and how sure it is. About a minute.",
  },
] as const;
