import { BackendError } from "@/lib/api-client";
import { OPERATOR_HINT } from "@/lib/operator-key";

/** A toast-ready message for a failed action, with the operator-key hint when the API refused it. */
export function actionError(err: unknown, fallback: string): string {
  if (err instanceof BackendError && err.status === 403) return `${err.message} ${OPERATOR_HINT}`;
  return err instanceof Error ? err.message : fallback;
}
