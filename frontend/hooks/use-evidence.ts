"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api-client";
import type { EvidenceCreate, UUID } from "@/lib/api-types";
import { queryKeys } from "@/lib/query-keys";

function useRefresh(sessionId: UUID) {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: queryKeys.session(sessionId) });
    qc.invalidateQueries({ queryKey: queryKeys.evidence(sessionId) });
    qc.invalidateQueries({ queryKey: queryKeys.risk(sessionId) });
  };
}

/** Operator: count an unverified observation in the score (the assessment is scored again). */
export function useConfirmEvidence(sessionId: UUID) {
  const refresh = useRefresh(sessionId);
  return useMutation({
    mutationFn: (evidenceId: UUID) => api.confirmEvidence(sessionId, evidenceId),
    onSuccess: refresh,
  });
}

/** Operator: remove an observation (spam or a mistake). */
export function useDeleteEvidence(sessionId: UUID) {
  const refresh = useRefresh(sessionId);
  return useMutation({
    mutationFn: (evidenceId: UUID) => api.deleteEvidence(sessionId, evidenceId),
    onSuccess: refresh,
  });
}

export function useSubmitEvidence(sessionId: UUID) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ payload, photo }: { payload: EvidenceCreate; photo?: File | null }) =>
      api.submitEvidence(sessionId, payload, photo ?? undefined),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.session(sessionId) });
      qc.invalidateQueries({ queryKey: queryKeys.evidence(sessionId) });
      qc.invalidateQueries({ queryKey: queryKeys.risk(sessionId) });
    },
  });
}
