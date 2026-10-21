import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { IndexGrid } from "@/components/session/index-grid";
import type { SpectralIndex } from "@/lib/api-types";

const index = (name: SpectralIndex["name"], value: number | null): SpectralIndex =>
  ({
    id: `i-${name}`,
    session_id: "s",
    name,
    value,
    min_value: null,
    max_value: null,
    stddev: null,
    interpretation: value === null ? "not measurable over this water" : "low turbidity",
    bands: ["B04 (Red)", "B03 (Green)"],
    sample_count: value === null ? 0 : 900,
    extra: null,
    created_at: "2026-10-21T00:00:00Z",
  }) as SpectralIndex;

describe("IndexGrid", () => {
  it("shows an index that was not measurable as such, with no made-up curve", () => {
    render(<IndexGrid indices={[index("NDVI", null), index("NDTI", -0.35)]} />);
    expect(screen.getByText("Not measurable here")).toBeInTheDocument();
    expect(screen.getByText("not measurable over this water")).toBeInTheDocument();
    expect(screen.getAllByText("—").length).toBeGreaterThan(0);
  });
});
