import { describe, expect, it } from "vitest";

import { reusedTitle } from "@/components/water-body/assess-again-button";

describe("reusedTitle", () => {
  it("names the date of the image already assessed, or says so without one", () => {
    expect(reusedTitle("2026-10-21T05:48:49Z")).toMatch(/^No new satellite image since /);
    expect(reusedTitle(null)).toBe("The newest satellite image is already assessed");
  });
});
