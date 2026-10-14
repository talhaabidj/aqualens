import { describe, expect, it } from "vitest";

import { pickShowcase } from "@/components/marketing/live-assessment";
import type { MonitoringSessionListItem } from "@/lib/api-types";

function s(
  id: string,
  body: string,
  scene: string,
  status = "complete",
): MonitoringSessionListItem {
  return {
    id,
    water_body_id: body,
    water_body_name: body,
    water_body_latitude: 41.75,
    water_body_longitude: -83.25,
    start_date: "2026-07-01",
    end_date: "2026-07-31",
    status: status as MonitoringSessionListItem["status"],
    risk_level: "low",
    risk_score: 0.3,
    scene_capture_date: scene,
    created_at: scene,
    updated_at: scene,
  };
}

describe("pickShowcase", () => {
  it("shows the water body with the most satellite looks, from its newest assessment", () => {
    const sessions = [
      s("new-single", "rawal", "2026-10-10T00:00:00Z"),
      s("erie-oct", "erie", "2026-10-07T00:00:00Z"),
      s("erie-oct-again", "erie", "2026-10-07T00:00:00Z"),
      s("erie-sep", "erie", "2026-09-25T00:00:00Z"),
      s("failed", "taihu", "2026-10-11T00:00:00Z", "failed"),
    ];
    const pick = pickShowcase(sessions);
    expect(pick?.latest.id).toBe("erie-oct");
    expect(pick?.looks).toHaveLength(2); // repeat assessments of one scene count once
  });

  it("is empty when nothing has completed", () => {
    expect(pickShowcase([s("x", "a", "2026-10-01T00:00:00Z", "processing")])).toBeNull();
  });
});
