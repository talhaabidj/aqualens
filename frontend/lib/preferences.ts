/**
 * Preferences saved in this browser (Settings): the default window and cloud limit for a new
 * assessment. Read by the new-assessment wizard and "Assess again".
 */
export const PREFS_KEY = "aqualens.prefs";

export type Preferences = {
  defaultLookbackDays: number;
  defaultCloud: number;
};

export const DEFAULT_PREFS: Preferences = { defaultLookbackDays: 30, defaultCloud: 30 };

export function parsePrefs(raw: string): Preferences {
  try {
    return { ...DEFAULT_PREFS, ...(JSON.parse(raw) as Partial<Preferences>) };
  } catch {
    return DEFAULT_PREFS;
  }
}

/** The saved preferences, or the defaults (private windows and blocked storage included). */
export function readPrefs(): Preferences {
  try {
    const raw = window.localStorage.getItem(PREFS_KEY);
    return raw ? parsePrefs(raw) : DEFAULT_PREFS;
  } catch {
    return DEFAULT_PREFS;
  }
}

/** start_date / end_date for a window of `days` ending today, as ISO dates. */
export function windowEndingToday(days: number): { start_date: string; end_date: string } {
  const end = new Date();
  const start = new Date(end.getTime() - days * 86_400_000);
  const iso = (d: Date) => d.toISOString().slice(0, 10);
  return { start_date: iso(start), end_date: iso(end) };
}
