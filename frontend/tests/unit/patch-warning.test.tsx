import { describe, expect, it } from "vitest";

import {
  PATCH_SHARE,
  patchWarning,
  resultPatchWarning,
} from "@/components/session/assessment-hero";

describe("patchWarning", () => {
  it("warns a Low look from 10 % of the scored water at WHO alert level 1", () => {
    expect(PATCH_SHARE).toBe(0.1);
    expect(patchWarning(0.3847, "low")).toBe(
      "Patches of this water reach the WHO alert level (38 % of the water scored): avoid green or scummy areas.",
    );
    expect(patchWarning(0.1, "low")).toMatch(/\(10 % of the water scored\)/);
  });

  it("says most, not patches, from half the water", () => {
    expect(patchWarning(0.495, "low")).toMatch(
      /^Most of this water reaches the WHO alert level \(50 %/,
    );
    expect(patchWarning(0.494, "low")).toMatch(
      /^Patches of this water reach the WHO alert level \(49 %/,
    );
  });

  it("says nothing below 10 %, without an extent, or when the level is not Low", () => {
    expect(patchWarning(0.099, "low")).toBeNull();
    expect(patchWarning(0, "low")).toBeNull();
    expect(patchWarning(null, "low")).toBeNull();
    expect(patchWarning(undefined, "low")).toBeNull();
    expect(patchWarning(1, "medium")).toBeNull();
    expect(patchWarning(1, "high")).toBeNull();
    expect(patchWarning(0.5, null)).toBeNull();
  });
});

describe("resultPatchWarning", () => {
  it("rounds half up, as the PDF does, and says nothing where there is no verdict", () => {
    const shown = { insufficient: false, notWater: false, level: "low" as const };
    expect(resultPatchWarning(0.385, shown)).toMatch(/\(39 % of the water scored\)/);
    expect(resultPatchWarning(0.3, { ...shown, insufficient: true })).toBeNull();
    expect(resultPatchWarning(0.3, { ...shown, notWater: true })).toBeNull();
    expect(resultPatchWarning(0.05, shown)).toBeNull();
  });
});
