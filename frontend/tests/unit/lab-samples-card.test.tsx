import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

import { LabSamplesCardView, matchLead } from "@/components/water-body/lab-samples-card";
import type { LabMatchUp } from "@/lib/api-types";

const MATCH: LabMatchUp = {
  samples: 3,
  paired: 2,
  same_band: 1,
  same_band_share: 0.5,
  median_difference_ug_l: -3.5,
  window_days: 1,
  pairs: [
    {
      sampled_at: "2026-10-21T00:00:00Z",
      lab: 15,
      station: "Intake",
      satellite: 19,
      session_id: "s1",
      days_apart: 0.2,
      lab_band: "alert level 1",
      satellite_band: "alert level 1",
      same_band: true,
    },
    {
      sampled_at: "2026-10-22T04:00:00Z",
      lab: 30,
      station: null,
      satellite: 19,
      session_id: "s1",
      days_apart: 0.96,
      lab_band: "alert level 2",
      satellite_band: "alert level 1",
      same_band: false,
    },
    {
      sampled_at: "2026-10-26T00:00:00Z",
      lab: 50,
      station: null,
      satellite: null,
      session_id: null,
      days_apart: null,
      lab_band: "alert level 2",
      satellite_band: null,
      same_band: null,
    },
  ],
};

describe("matchLead", () => {
  it("says how often the satellite was in the lab's band, and the middle difference", () => {
    expect(matchLead(MATCH)).toBe(
      "On 1 of 2 lab days with a satellite look within 1 day, the satellite was in the lab's WHO band; the satellite read 3.5 µg/L lower than the lab in the middle case.",
    );
    expect(matchLead({ ...MATCH, samples: 0, paired: 0, pairs: [] })).toBe("No lab samples yet.");
    expect(matchLead({ ...MATCH, paired: 0, same_band: 0, pairs: [] })).toMatch(
      /none within 1 day/,
    );
  });
});

describe("LabSamplesCardView", () => {
  it("shows each pair with its band verdict and links the satellite look", () => {
    render(<LabSamplesCardView match={MATCH} operator={false} />);
    expect(screen.getByText("same band")).toBeInTheDocument();
    expect(screen.getByText("other band")).toBeInTheDocument();
    expect(screen.getByText("no look within a day")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "19.0" })[0]).toHaveAttribute(
      "href",
      "/sessions/s1",
    );
    expect(screen.queryByLabelText(/Add lab samples/)).not.toBeInTheDocument();
  });

  it("hides itself from visitors without samples, and offers the operator an upload", () => {
    const empty = { ...MATCH, samples: 0, paired: 0, same_band: 0, pairs: [] };
    const { container } = render(<LabSamplesCardView match={empty} operator={false} />);
    expect(container).toBeEmptyDOMElement();
    const onUpload = vi.fn();
    render(<LabSamplesCardView match={empty} operator onUpload={onUpload} />);
    const box = screen.getByLabelText(/Add lab samples/);
    fireEvent.change(box, { target: { value: "sampled_at,chla_ug_l\n2026-10-21,15" } });
    fireEvent.click(screen.getByRole("button", { name: "Add samples" }));
    expect(onUpload).toHaveBeenCalledWith("sampled_at,chla_ug_l\n2026-10-21,15");
  });
});
