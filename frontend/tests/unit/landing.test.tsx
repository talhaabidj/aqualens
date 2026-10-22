import type { ComponentType } from "react";
import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";

import * as Glyphs from "@/components/art/glyphs";
import { Features } from "@/components/marketing/features";
import { latestLooks } from "@/components/marketing/live-lakes";
import type { MonitoringSessionListItem } from "@/lib/api-types";

describe("glyphs", () => {
  it("each draws on its tile, decorative unless it is given a label", () => {
    const entries = Object.entries(Glyphs).filter(([name]) => name.startsWith("Glyph")) as [
      string,
      ComponentType<{ label?: string }>,
    ][];
    expect(entries.length).toBeGreaterThanOrEqual(40);
    for (const [name, Glyph] of entries) {
      const html = renderToStaticMarkup(<Glyph />);
      expect(html, name).toContain('aria-hidden="true"');
      expect(html, name).toMatch(/url\(#ax-t-(sky|teal|green|violet|rose|amber)\)/);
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

describe("ArtDefs", () => {
  it("defines every tile tone the glyphs paint with, once, out of the way", () => {
    const html = renderToStaticMarkup(<Glyphs.ArtDefs />);
    for (const tone of ["sky", "teal", "green", "violet", "rose", "amber"]) {
      expect(html).toContain(`id="ax-t-${tone}"`);
    }
    expect(html).toContain('width="0"');
    expect(html).not.toContain("display:none");
  });
});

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

  it("puts clear, confident looks before cloudy ones, keeping each lake's newest look", () => {
    const clear = { scene_cloud_cover: 2 };
    const picked = latestLooks(
      [
        look("atitlan-new", "Lake Atitlán", { scene_cloud_cover: 51, water_body_id: "atitlan" }),
        look("atitlan-old", "Lake Atitlán", { ...clear, water_body_id: "atitlan" }),
        look("manchar", "Manchar Lake", { ...clear, confidence: "medium" }),
        look("coords", "30.066°N · 70.809°E", clear),
        look("titicaca", "Lake Titicaca", clear),
      ],
      4,
    );
    expect(picked.map((s) => s.id)).toEqual(["titicaca", "coords", "atitlan-new", "manchar"]);
  });
});

describe("Features", () => {
  it("is one product by what you do, in plain words, with no version badges", () => {
    render(<Features />);
    for (const group of ["See", "Understand", "Act"]) {
      expect(screen.getByRole("heading", { name: group })).toBeInTheDocument();
    }
    // How the science is checked is its own section next (SelfCheck), not repeated here.
    expect(screen.queryByRole("heading", { name: "Trust" })).toBeNull();
    // QA doc 28: "New in 1.1" badges read as a changelog to a first-time visitor.
    expect(screen.queryByText("New in 1.1")).toBeNull();
    expect(screen.getByText("A summary in plain words")).toBeInTheDocument();
    expect(screen.queryByText(/spectral|STAC|SDG/)).toBeNull();
  });
});
