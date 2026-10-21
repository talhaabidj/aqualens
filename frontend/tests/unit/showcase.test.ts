import { describe, expect, it } from "vitest";

import type { MonitoringSessionListItem } from "@/lib/api-types";
import { pickPreview } from "@/lib/showcase";

function s(id: string, name: string, extra: Partial<MonitoringSessionListItem> = {}) {
  return {
    id,
    water_body_id: id,
    water_body_name: name,
    water_body_latitude: 14.7,
    water_body_longitude: -91.2,
    start_date: "2026-09-01",
    end_date: "2026-10-01",
    status: "complete",
    risk_level: "low",
    risk_score: 0.3,
    confidence: "high",
    scene_image: { url: "x", bbox: [0, 0, 1, 1], width: 720, height: 480 },
    scene_cloud_cover: 3,
    created_at: "2026-10-01T00:00:00Z",
    updated_at: "2026-10-01T00:00:00Z",
    ...extra,
  } as MonitoringSessionListItem;
}

describe("pickPreview", () => {
  it("passes over a newer cloudy look for a clear, confident one", () => {
    const sessions = [
      s("cloudy", "Lake Atitlán", { scene_cloud_cover: 62 }),
      s("medium", "Rawal Lake", { confidence: "medium" }),
      s("clear", "Lake Titicaca"),
    ];
    expect(pickPreview(sessions)?.id).toBe("clear");
  });

  it("prefers a named lake among the looks that show well", () => {
    const sessions = [s("coords", "33.700°N · 73.020°E"), s("named", "Winam Gulf")];
    expect(pickPreview(sessions)?.id).toBe("named");
  });

  it("falls back to the newest usable look when none is clear", () => {
    const sessions = [
      s("no-picture", "Lake Erie", { scene_image: null }),
      s("unsure", "Lake Erie", { confidence: "insufficient" }),
      s("cloudy", "Lake Atitlán", { scene_cloud_cover: 62 }),
      s("older", "Rawal Lake", { scene_cloud_cover: null }),
    ];
    expect(pickPreview(sessions)?.id).toBe("cloudy");
  });

  it("is empty when nothing is usable", () => {
    expect(pickPreview([s("running", "Lake Erie", { status: "processing" })])).toBeUndefined();
  });
});
