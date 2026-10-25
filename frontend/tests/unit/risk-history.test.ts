import { describe, expect, it } from "vitest";

import {
  jumpsAcrossLevels,
  looksFrom,
  restatedText,
} from "@/components/water-body/risk-history-chart";
import type { MonitoringSessionListItem } from "@/lib/api-types";

function session(
  id: string,
  scene: string | null,
  score: number | null,
  status: MonitoringSessionListItem["status"] = "complete",
): MonitoringSessionListItem {
  return {
    id,
    water_body_id: "wb",
    water_body_name: "Reservoir",
    water_body_latitude: null,
    water_body_longitude: null,
    start_date: "2026-09-01",
    end_date: "2026-10-01",
    status,
    risk_level: score === null ? null : score < 0.33 ? "low" : score < 0.66 ? "medium" : "high",
    risk_score: score,
    scene_capture_date: scene,
    created_at: "2026-10-01T00:00:00Z",
    updated_at: "2026-10-01T00:00:00Z",
  };
}

describe("looksFrom", () => {
  it("collapses repeat assessments of one scene into the newest, oldest scene first", () => {
    const looks = looksFrom([
      session("newest", "2026-10-07T16:27:01Z", 0.3),
      session("older", "2026-10-07T16:27:01Z", 0.28),
      session("september", "2026-09-20T16:27:01Z", 0.4),
      session("running", null, null, "processing"),
    ]);
    expect(looks.map((l) => l.sessionId)).toEqual(["september", "newest"]);
    expect(looks[1]).toMatchObject({ score: 30, assessments: 2, range: [28, 30] });
  });
});

describe("jumpsAcrossLevels", () => {
  const look = (sceneDate: string, level: "low" | "medium" | "high") => ({
    sceneDate,
    score: level === "low" ? 20 : level === "medium" ? 50 : 70,
    level,
    sessionId: sceneDate,
    assessments: 1,
    range: [0, 0] as [number, number],
  });

  it("flags a straight jump between Low and High, as at Puno Bay", () => {
    const looks = [
      look("2026-07-29", "high"),
      look("2026-08-28", "low"),
      look("2026-09-27", "high"),
    ];
    expect(jumpsAcrossLevels(looks)).toBe(true);
  });

  it("does not flag gradual change through Medium, or a single look", () => {
    expect(
      jumpsAcrossLevels([
        look("2026-07-01", "low"),
        look("2026-08-01", "medium"),
        look("2026-09-01", "high"),
      ]),
    ).toBe(false);
    expect(jumpsAcrossLevels([look("2026-07-01", "high")])).toBe(false);
  });
});

describe("restatedText", () => {
  it("carries the newest assessment's restatement into the look and words it", () => {
    const restated = {
      from_version: "1.0.0",
      to_version: "1.1.0",
      old_score: 0.34,
      old_level: "medium",
      new_level: "low",
      at: "2026-10-17T13:00:00Z",
    };
    const [look] = looksFrom([{ ...session("a", "2026-09-26T05:00:00Z", 0.22), restated }]);
    expect(look!.restated).toEqual(restated);
    expect(restatedText(look!)).toMatch(
      /^Restated .*2026: science 1\.0\.0 → 1\.1\.0, 34 → 22 \(medium → low\)$/,
    );
    expect(restatedText({ restated: null, score: 22 })).toBeNull();
    expect(restatedText({ restated: { ...restated, new_level: "medium" }, score: 30 })).toMatch(
      /34 → 30$/,
    );
  });
});
