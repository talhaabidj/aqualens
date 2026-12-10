import { describe, expect, it } from "vitest";

import { sceneImageAt } from "@/lib/scene-image";

const URL_720 =
  "https://planetarycomputer.microsoft.com/api/data/v1/item/bbox/73.1,33.6,73.2,33.7/720x480.jpg?collection=sentinel-2-l2a&item=S2B_X";

describe("sceneImageAt", () => {
  it("asks the renderer for a smaller picture of the same frame", () => {
    expect(sceneImageAt(URL_720, 240)).toBe(URL_720.replace("/720x480.jpg", "/240x160.jpg"));
  });

  it("never asks for more than the original, and leaves other URLs alone", () => {
    expect(sceneImageAt(URL_720, 1440)).toBe(URL_720);
    expect(sceneImageAt("https://example.org/a.jpg", 240)).toBe("https://example.org/a.jpg");
  });
});
