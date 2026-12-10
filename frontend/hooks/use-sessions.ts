"use client";

import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Page, type SessionListParams } from "@/lib/api-client";
import type { SessionCreatePayload, UUID } from "@/lib/api-types";
import { queryKeys } from "@/lib/query-keys";

/** A short list (the newest few), for previews. Lists that must be complete use the hooks below. */
export function useSessions(params?: SessionListParams) {
  return useQuery({
    queryKey: queryKeys.sessions(params),
    queryFn: () => api.listSessions(params),
  });
}

/** Each water body's newest completed assessment, for overviews (all of them, not a page). */
export function useLatestSessions() {
  return useQuery({ queryKey: queryKeys.latestSessions, queryFn: api.listLatestSessions });
}

/** Where the next page starts, or undefined when every row is loaded (or a page came back empty). */
export function nextOffset<T>(last: Page<T>, pages: Page<T>[]): number | undefined {
  const loaded = pages.reduce((n, p) => n + p.items.length, 0);
  return loaded < last.total && last.items.length > 0 ? loaded : undefined;
}

/** Every assessment, newest first, a page of ``pageSize`` at a time, with the total. */
export function useSessionPages(pageSize = 100) {
  return useInfiniteQuery({
    queryKey: [...queryKeys.sessionPages, pageSize],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => api.listSessionsPage({ limit: pageSize, offset: pageParam }),
    getNextPageParam: nextOffset,
  });
}

export function useSession(id: UUID, options?: { polling?: boolean }) {
  return useQuery({
    queryKey: queryKeys.session(id),
    queryFn: () => api.getSession(id),
    enabled: Boolean(id), // callers that do not know the id yet pass ""
    refetchInterval: (query) => {
      if (!options?.polling) return false;
      const status = query.state.data?.status;
      return status === "processing" || status === "pending" ? 2_000 : false;
    },
  });
}

export function useCreateSession() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: SessionCreatePayload) => api.createSession(payload),
    onSuccess: (data) => {
      qc.invalidateQueries({ queryKey: queryKeys.allSessions });
      qc.setQueryData(queryKeys.session(data.id), data);
    },
  });
}
