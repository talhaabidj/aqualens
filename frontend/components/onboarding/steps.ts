import { ArtClearAnswer, ArtPickWater, ArtSatelliteReads } from "@/components/art/illustrations";

/** How AquaLens works in three steps: the app's onboarding and the landing page show the same. */
export const STEPS = [
  {
    Art: ArtPickWater,
    title: "Pick a lake",
    body: "Search for it, paste coordinates or tap it on the map. AquaLens draws its outline for you.",
  },
  {
    Art: ArtSatelliteReads,
    title: "The satellite reads it",
    body: "AquaLens finds the newest clear satellite photo of the lake and reads its colour for algae, mud and floating plants.",
  },
  {
    Art: ArtClearAnswer,
    title: "Get a clear answer",
    body: "Low, Medium or High, what it means for swimming, pets, fishing and drinking water, and how sure it is. About a minute.",
  },
] as const;
