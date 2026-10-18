import { useSyncExternalStore } from "react";

const noop = () => () => {};

/** False on the server and during hydration, true after: for values only the browser knows. */
export function useMounted(): boolean {
  return useSyncExternalStore(
    noop,
    () => true,
    () => false,
  );
}
