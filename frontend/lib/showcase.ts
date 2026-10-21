import type { MonitoringSessionListItem } from "@/lib/api-types";

/** Cloud (%) under which a scene reads as a clear picture of the water on the landing page. */
export const CLEAR_SCENE_CLOUD = 15;

/** Lakes with a real name first (a name made of coordinates says little on a landing page). */
export const hasName = (name: string) => /[A-Za-zÀ-ɏ]{3}/.test(name.replace(/[NSEW]\b/g, ""));

/** A look worth showing first: scored with high confidence, from a mostly clear scene. */
export function showsWell(s: MonitoringSessionListItem): boolean {
  return s.confidence === "high" && (s.scene_cloud_cover ?? 100) < CLEAR_SCENE_CLOUD;
}

/**
 * The assessment the landing page shows: the newest scored one with a satellite picture,
 * preferring a clear, confident look of a named lake, so the first assessment a visitor sees is
 * not a picture of cloud. Sessions arrive newest first.
 */
export function pickPreview(
  sessions: MonitoringSessionListItem[],
): MonitoringSessionListItem | undefined {
  const usable = sessions.filter(
    (s) =>
      s.status === "complete" && s.scene_image && s.risk_level && s.confidence !== "insufficient",
  );
  const named = (s: MonitoringSessionListItem) => hasName(s.water_body_name);
  return (
    usable.find((s) => showsWell(s) && named(s)) ??
    usable.find(showsWell) ??
    usable.find(named) ??
    usable[0]
  );
}
