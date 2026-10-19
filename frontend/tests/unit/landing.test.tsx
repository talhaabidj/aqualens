import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";

import * as Glyphs from "@/components/art/glyphs";
import { Features } from "@/components/marketing/features";
import { latestLooks } from "@/components/marketing/live-lakes";
import type { MonitoringSessionListItem } from "@/lib/api-types";

describe("glyphs", () => {
  it("each draws on its tile, decorative unless it is given a label", () => {
    const entries = Object.entries(Glyphs);
    expect(entries.length).toBeGreaterThanOrEqual(28);
    for (const [name, Glyph] of entries) {
      const html = renderToStaticMarkup(<Glyph />);
      expect(html, name).toContain('aria-hidden="true"');
      expect(html, name).toMatch(/url\(#aqg-(aqua|sky|green|amber|violet|rose)\)/);
    }
    render(<Glyphs.GlyphLab label="Lab check" />);
    expect(screen.getByRole("img", { name: "Lab check" })).toBeInTheDocument();
  });
});

const look = (id: string, name: string, extra: Partial<MonitoringSessionListItem> = {}) =>
  ({
    id,
    water_body_id: `wb-${id}`,
    water_body_name: name,
    status: "complete",
    risk_level: "low",
    risk_score: 0.2,
    confidence: "high",
    scene_image: { url: "x", bbox: [0, 0, 1, 1], width: 720, height: 480 },
    ...extra,
  }) as unknown as MonitoringSessionListItem;

describe("latestLooks", () => {
  it("shows named lakes before ones named by coordinates, and skips unscored looks", () => {
    const picked = latestLooks(
      [
        look("a", "30.066°N · 70.809°E"),
        look("b", "Lake Atitlán"),
        look("c", "Rawal Lake", { confidence: "insufficient" }),
        look("d", "Manchar Lake"),
      ],
      3,
    );
    expect(picked.map((s) => s.water_body_name)).toEqual([
      "Lake Atitlán",
      "Manchar Lake",
      "30.066°N · 70.809°E",
    ]);
  });
});

describe("Features", () => {
  it("is one product by what you do, with the 1.1 additions marked in place", () => {
    render(<Features />);
    for (const group of ["See", "Understand", "Act", "Trust"]) {
      expect(screen.getByRole("heading", { name: group })).toBeInTheDocument();
    }
    // Ten items are new in 1.1, plus the pill in the lead that explains the mark.
    expect(screen.getAllByText("New in 1.1")).toHaveLength(11);
    expect(screen.getByText("Five Gemini agents")).toBeInTheDocument();
  });
});
