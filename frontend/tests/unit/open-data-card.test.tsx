import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { OpenDataCard } from "@/components/session/open-data-card";

describe("OpenDataCard", () => {
  it("links the STAC item, the lake's CSV and the catalogue", () => {
    render(<OpenDataCard sessionId="s-1" waterBodyId="wb-9" />);
    expect(screen.getByRole("link", { name: /STAC item/ })).toHaveAttribute(
      "href",
      expect.stringMatching(/\/api\/v1\/stac\/items\/s-1$/),
    );
    expect(screen.getByRole("link", { name: /lake \(CSV\)/ })).toHaveAttribute(
      "href",
      expect.stringMatching(/assessments\.csv\?water_body_id=wb-9$/),
    );
    expect(screen.getByRole("link", { name: /GeoJSON/ })).toHaveAttribute(
      "href",
      expect.stringMatching(/assessments\.geojson\?water_body_id=wb-9$/),
    );
    expect(screen.getByRole("link", { name: /Full catalogue/ })).toHaveAttribute(
      "href",
      expect.stringMatching(/\/api\/v1\/stac$/),
    );
  });
});
