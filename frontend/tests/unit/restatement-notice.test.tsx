import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { RestatementNotice } from "@/components/session/restatement-notice";
import type { Restatement } from "@/lib/api-types";

const BASE: Restatement = {
  id: "00000000-0000-0000-0000-000000000010",
  session_id: "00000000-0000-0000-0000-000000000002",
  from_version: "1.0.0",
  to_version: "1.1.0",
  old_score: 0.353,
  new_score: 0.162,
  old_level: "medium",
  new_level: "low",
  reason: "Sentinel-2 radiometric offset applied for processing baseline 04.00 and later",
  release_url: "https://example.test/releases/v1.1.0",
  scene_id: "S2C_MSIL2A_20250930T162111_R040_T17TMG_20250930T195014",
  created_at: "2026-10-20T10:00:00Z",
};

describe("RestatementNotice", () => {
  it("states what changed, why, and links the release notes", () => {
    render(<RestatementNotice restatements={[BASE]} />);
    expect(screen.getByRole("region", { name: /assessment was corrected/i })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(/35\.3.*16\.2/);
    expect(screen.getByText("medium")).toBeInTheDocument();
    expect(screen.getByText("low")).toBeInTheDocument();
    expect(screen.getByText(/radiometric offset/)).toHaveTextContent(/1\.0\.0 → 1\.1\.0/);
    expect(screen.getByRole("link", { name: /release notes/i })).toHaveAttribute(
      "href",
      BASE.release_url,
    );
  });

  it("renders nothing without restatements and counts earlier corrections", () => {
    const { container, rerender } = render(<RestatementNotice restatements={[]} />);
    expect(container).toBeEmptyDOMElement();
    rerender(<RestatementNotice restatements={[BASE, { ...BASE, id: "x" }]} />);
    expect(screen.getByText(/1 earlier correction on record/)).toBeInTheDocument();
  });
});
