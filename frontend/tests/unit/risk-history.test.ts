import { describe, expect, it } from "vitest";

import { looksFrom } from "@/components/water-body/risk-history-chart";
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
