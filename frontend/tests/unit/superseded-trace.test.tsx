import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { SupersededNotice } from "@/components/session/agent-trace";

describe("SupersededNotice", () => {
  it("says which result the agents wrote about and what it is now", () => {
    render(
      <SupersededNotice
        superseded={{
          from_version: "1.0.0",
          to_version: "1.1.0",
          old_score: 31,
          new_score: 54,
          old_level: "low",
          new_level: "medium",
          restated_at: "2026-10-15T09:00:00Z",
        }}
      />,
    );
    const note = screen.getByRole("note");
    expect(note).toHaveTextContent("written for the earlier result, Low 31/100");
    expect(note).toHaveTextContent("Science 1.1.0 restated it");
    expect(note).toHaveTextContent("to Medium 54/100");
  });
});
