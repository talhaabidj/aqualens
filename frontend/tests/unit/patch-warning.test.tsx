import { describe, expect, it } from "vitest";

import { PATCH_SHARE, patchWarning } from "@/components/session/assessment-hero";

describe("patchWarning", () => {
  it("warns about patches from 10 % of the scored water at WHO alert level 1", () => {
    expect(PATCH_SHARE).toBe(0.1);
    expect(patchWarning(0.3847)).toBe(
      "Patches of this water reach the WHO alert level (38 % of the water scored): avoid green or scummy areas.",
    );
    expect(patchWarning(0.1)).toMatch(/\(10 % of the water scored\)/);
  });

  it("says nothing below 10 % or without an extent", () => {
    expect(patchWarning(0.099)).toBeNull();
    expect(patchWarning(0)).toBeNull();
    expect(patchWarning(null)).toBeNull();
    expect(patchWarning(undefined)).toBeNull();
  });
});
