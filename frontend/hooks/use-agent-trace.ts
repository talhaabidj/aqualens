"use client";

/**
 * The multi-agent trace. It polls while the session is processing so the
 * user sees agent decisions stream in without a manual refresh; once the
 * session is complete (or the endpoint 404s) polling stops.
 */
import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api-client";
import type { SessionStatus, UUID } from "@/lib/api-types";
import { queryKeys } from "@/lib/query-keys";

const POLL_INTERVAL_MS = 2_000;

/** Polls until the trace appears (and the session is no longer running). */
export function useAgentTrace(sessionId: UUID | undefined, sessionStatus?: SessionStatus) {
  return useQuery({
    queryKey: sessionId ? queryKeys.agentTrace(sessionId) : ["agent-trace", "noop"],
    queryFn: () => api.getAgentTrace(sessionId as UUID),
    enabled: Boolean(sessionId),
    refetchInterval: (query) => {
      // Stop polling once we have a non-null trace AND the session is done.
      const data = query.state.data;
      const stillRunning = sessionStatus === "processing" || sessionStatus === "pending";
      if (!stillRunning && data) return false;
      if (!stillRunning) return false;
      return POLL_INTERVAL_MS;
    },
  });
}
