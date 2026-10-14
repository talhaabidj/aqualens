/**
 * The operator key of a public deployment, kept only in this browser. The API asks for it to
 * delete or edit shared water bodies; visitors without it can still assess and watch lakes.
 */
const STORE = "aqualens.operator-key";

export function getOperatorKey(): string | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage.getItem(STORE);
  } catch {
    return null;
  }
}

export function setOperatorKey(key: string | null): void {
  try {
    if (key) window.localStorage.setItem(STORE, key);
    else window.localStorage.removeItem(STORE);
  } catch {
    // Storage blocked: the key works for nothing beyond this page view.
  }
}

/** What to tell a person whose request the API refused for lack of the key. */
export const OPERATOR_HINT = "If you run this deployment, add its operator key in Settings.";
