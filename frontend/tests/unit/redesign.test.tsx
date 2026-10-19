import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import type { ImgHTMLAttributes } from "react";

import { WelcomeTour } from "@/components/onboarding/getting-started";
import { ActivityCards } from "@/components/session/activity-cards";
import { AssessmentHero } from "@/components/session/assessment-hero";
import { EmptyState } from "@/components/ui/empty-state";
import type { CitizenSummary, MonitoringSessionDetail } from "@/lib/api-types";
import { waterBodyTitle } from "@/lib/location";
import { windowEndingToday } from "@/lib/preferences";

vi.mock("next/image", () => ({
  default: ({ src, alt }: ImgHTMLAttributes<HTMLImageElement>) => (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={String(src)} alt={alt} />
  ),
}));

const SUMMARY: CitizenSummary = {
  tone: "safe",
  headline: "No warning signs today, based on what the satellite can see",
  bottom_line: "Indicators are in the calm range.",
  safety_for_humans: "Normal precautions.",
  safety_for_pets_and_kids: "Rinse dogs off.",
  what_we_could_not_check:
    "Satellites can't see bacteria. No one has submitted evidence yet. Model notes: long text that belongs elsewhere.",
  citations: [],
  activities: [
    { key: "swim", label: "Swimming and paddling", verdict: "ok", text: "Rinse off afterwards." },
    { key: "pets", label: "Dogs and pets", verdict: "ok", text: "Keep them out of scum." },
    { key: "fish", label: "Fishing", verdict: "ok", text: "Follow local advice." },
    { key: "drink", label: "Drinking", verdict: "treat", text: "Never drink untreated water." },
  ],
};

const SESSION = {
  id: "s1",
  water_body: {
    id: "w1",
    name: "Lake Titicaca, Puno Bay",
    geometry: {
      type: "Polygon",
      coordinates: [
        [
          [-70, -15.9],
          [-69.9, -15.9],
          [-69.9, -15.8],
          [-70, -15.8],
          [-70, -15.9],
        ],
      ],
    },
    centroid: { type: "Point", coordinates: [-69.95, -15.85] },
  },
  scene_image: {
    url: "https://planetarycomputer.microsoft.com/api/data/v1/item/bbox/x.jpg",
    bbox: [-70.1, -15.95, -69.8, -15.75],
    width: 720,
    height: 480,
  },
  scene_capture_date: "2026-10-12T14:47:00Z",
  quality: { level: "high", scored_pixels: 88300, water_pixels: 91900, reasons: [] },
  risk: { score: 0.22, level: "low", recommendation: "Routine." },
  citizen_summary: SUMMARY,
  restatements: [
    {
      id: "r1",
      old_score: 0.34,
      new_score: 0.22,
      old_level: "medium",
      new_level: "low",
      reason: "The 2022 reflectance offset is corrected.",
      from_version: "1.0.0",
      to_version: "1.1.0",
      release_url: null,
      created_at: "2026-10-15T00:00:00Z",
    },
  ],
} as unknown as MonitoringSessionDetail;

describe("waterBodyTitle", () => {
  it("shows the name without the coordinates the wizard used to append", () => {
    expect(waterBodyTitle({ name: "Lake Atitlán (14.700°N · 91.200°W)" })).toBe("Lake Atitlán");
    expect(waterBodyTitle({ name: "", lat: 14.7, lng: -91.2 })).toMatch(/14\.700/);
    // Named by its coordinates and shown without them (the landing page's cards): never "—".
    expect(waterBodyTitle({ name: "30.066°N · 70.809°E" })).toBe("30.066°N · 70.809°E");
  });
});

describe("windowEndingToday", () => {
  it("ends today and spans the asked number of days", () => {
    const { start_date, end_date } = windowEndingToday(30);
    expect(end_date).toBe(new Date().toISOString().slice(0, 10));
    const days = (Date.parse(end_date) - Date.parse(start_date)) / 86_400_000;
    expect(days).toBe(30);
  });
});

describe("AssessmentHero", () => {
  it("puts the level, the score, the verdict and how sure first", () => {
    render(<AssessmentHero session={SESSION} />);
    expect(screen.getByText("Low")).toBeInTheDocument();
    expect(screen.getByText("Risk score 22 out of 100")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: SUMMARY.headline })).toBeInTheDocument();
    expect(screen.getByText(/High confidence/)).toBeInTheDocument();
    // 88,300 scored pixels of 10 m: 883 ha, the same figure as the confidence card.
    expect(screen.getByText(/883 ha of clear water scored/)).toBeInTheDocument();
    expect(screen.getByAltText(/Sentinel-2 image of Lake Titicaca/)).toBeInTheDocument();
  });

  it("keeps a correction to one line until it is opened", () => {
    render(<AssessmentHero session={SESSION} />);
    const chip = screen.getByRole("button", { name: /Corrected/ });
    expect(chip).toHaveTextContent("34");
    expect(chip).toHaveTextContent("(medium → low)");
    expect(screen.queryByText(/reflectance offset is corrected/)).toBeNull();
    fireEvent.click(chip);
    expect(screen.getByText(/reflectance offset is corrected/)).toBeInTheDocument();
  });
});

describe("ActivityCards", () => {
  it("gives each everyday use its verdict and keeps the limitation short", () => {
    render(<ActivityCards summary={SUMMARY} />);
    expect(screen.getAllByRole("article")).toHaveLength(4);
    expect(screen.getByText("Treat first")).toBeInTheDocument();
    expect(screen.getAllByText("No warning signs")).toHaveLength(3);
    expect(screen.getByText(/No one has submitted evidence yet\./)).toBeInTheDocument();
    expect(screen.queryByText(/Model notes/)).toBeNull();
  });
});

describe("WelcomeTour", () => {
  it("opens on the first visit, steps through, and stays closed once dismissed", () => {
    window.localStorage.clear();
    const { unmount } = render(<WelcomeTour />);
    expect(screen.getByRole("dialog")).toHaveTextContent("step 1 of 3");
    fireEvent.click(screen.getByRole("button", { name: /Next/ }));
    expect(screen.getByRole("dialog")).toHaveTextContent("step 2 of 3");
    fireEvent.click(screen.getByRole("button", { name: /Back/ }));
    fireEvent.click(screen.getByRole("button", { name: "Skip" }));
    expect(window.localStorage.getItem("aqualens.onboarding.dismissed")).toBe("true");
    unmount();
    render(<WelcomeTour />);
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /How it works/ }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });
});

describe("EmptyState", () => {
  it("says what happened and offers the next step", () => {
    render(
      <EmptyState
        art={<span>art</span>}
        title="No assessments yet"
        body="Pick a lake."
        action={<button type="button">Assess a water body</button>}
      />,
    );
    expect(screen.getByRole("heading", { name: "No assessments yet" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Assess a water body" })).toBeInTheDocument();
  });
});
