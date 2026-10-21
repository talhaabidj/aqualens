"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { CheckSquare2, Loader2, Plus, Square, Trash2, X } from "lucide-react";
import { toast } from "sonner";

import { LoadProblem } from "@/components/app/load-problem";
import { PageHeader } from "@/components/app/page-header";
import { GlyphLakes } from "@/components/art/glyphs";
import { ArtNoWater } from "@/components/art/illustrations";
import { FadeIn } from "@/components/motion/fade-in";
import { Stagger, StaggerItem } from "@/components/motion/stagger";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { WaterBodyActions } from "@/components/water-body/water-body-actions";
import { WaterCard } from "@/components/water-body/water-card";
import { useLatestSessions } from "@/hooks/use-sessions";
import { useBulkDeleteWaterBodies, useWaterBodies } from "@/hooks/use-water-bodies";
import type { MonitoringSessionListItem } from "@/lib/api-types";
import { actionError } from "@/lib/errors";

export default function WaterBodiesPage() {
  const { data, isLoading, error, refetch } = useWaterBodies();
  // The newest completed assessment of each water body (the API's latest view): its picture and
  // level on the card.
  const sessions = useLatestSessions();
  const latestByBody = useMemo(() => {
    const latest = new Map<string, MonitoringSessionListItem>();
    for (const s of sessions.data ?? []) {
      if (s.status === "complete" && !latest.has(s.water_body_id)) latest.set(s.water_body_id, s);
    }
    return latest;
  }, [sessions.data]);
  const bulkDelete = useBulkDeleteWaterBodies();
  const [selectionMode, setSelectionMode] = useState(false);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [confirmDeleteOpen, setConfirmDeleteOpen] = useState(false);

  const ids = useMemo(() => data?.map((wb) => wb.id) ?? [], [data]);
  const selectedCount = selectedIds.size;
  const allVisibleSelected = ids.length > 0 && ids.every((id) => selectedIds.has(id));

  const toggleSelected = (id: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const selectAllVisible = () => {
    setSelectedIds(new Set(ids));
  };

  const clearSelection = () => {
    setSelectedIds(new Set());
  };

  const openSelectionMode = () => {
    setSelectionMode(true);
    clearSelection();
  };

  const closeSelectionMode = () => {
    setSelectionMode(false);
    clearSelection();
  };

  const submitBulkDelete = async () => {
    if (selectedCount === 0) return;
    try {
      const result = await bulkDelete.mutateAsync({ ids: Array.from(selectedIds) });
      const noun = result.deleted_count === 1 ? "water body" : "water bodies";
      toast.success(`Deleted ${result.deleted_count} ${noun}.`);
      setConfirmDeleteOpen(false);
      closeSelectionMode();
    } catch (err) {
      toast.error(actionError(err, "Could not delete selected water bodies."));
    }
  };

  return (
    <div className="container max-w-7xl py-8 sm:py-10">
      <FadeIn>
        <PageHeader
          glyph={GlyphLakes}
          title="Water bodies"
          lead="Each lake, reservoir or river on this service. Open one for its history and a year of satellite images."
          actions={
            <>
              {selectionMode ? (
                <>
                  <Button
                    type="button"
                    variant="outline"
                    onClick={allVisibleSelected ? clearSelection : selectAllVisible}
                    disabled={ids.length === 0}
                  >
                    {allVisibleSelected ? (
                      <>
                        <CheckSquare2 className="size-4" />
                        All selected
                      </>
                    ) : (
                      <>
                        <Square className="size-4" />
                        Select all
                      </>
                    )}
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    onClick={clearSelection}
                    disabled={selectedCount === 0}
                  >
                    Clear
                  </Button>
                  <Button
                    type="button"
                    variant="destructive"
                    onClick={() => setConfirmDeleteOpen(true)}
                    disabled={selectedCount === 0 || bulkDelete.isPending}
                  >
                    {bulkDelete.isPending ? (
                      <Loader2 className="size-4 animate-spin" />
                    ) : (
                      <Trash2 className="size-4" />
                    )}
                    Delete selected ({selectedCount})
                  </Button>
                  <Button type="button" variant="ghost" onClick={closeSelectionMode}>
                    <X className="size-4" />
                    Done
                  </Button>
                </>
              ) : (
                <>
                  <Button
                    type="button"
                    variant="outline"
                    onClick={openSelectionMode}
                    disabled={!data || data.length === 0}
                  >
                    Select to delete
                  </Button>
                  <Button asChild>
                    <Link href="/monitor">
                      <Plus className="size-4" aria-hidden /> New assessment
                    </Link>
                  </Button>
                </>
              )}
            </>
          }
        />
      </FadeIn>

      <section className="mt-8" aria-labelledby="water-bodies-list">
        {/* The cards are h3: this keeps the outline h1 → h2 → h3 for screen readers. */}
        <h2 id="water-bodies-list" className="sr-only">
          All water bodies
        </h2>
        {error && !data ? (
          <LoadProblem error={error} what="list" onRetry={() => refetch()} />
        ) : isLoading ? (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="aspect-[4/3] w-full rounded-xl" />
            ))}
          </div>
        ) : data && data.length > 0 ? (
          <Stagger className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {data.map((wb, i) => (
              <StaggerItem key={wb.id} className="relative">
                {selectionMode ? (
                  <WaterCard
                    body={wb}
                    latest={latestByBody.get(wb.id) ?? null}
                    selected={selectedIds.has(wb.id)}
                    onSelect={() => toggleSelected(wb.id)}
                  />
                ) : (
                  <>
                    <WaterCard
                      body={wb}
                      latest={latestByBody.get(wb.id) ?? null}
                      priority={i < 3}
                    />
                    <div className="absolute top-3 right-3 rounded-md bg-background/85 shadow-elev-2 backdrop-blur-sm">
                      <WaterBodyActions waterBody={wb} />
                    </div>
                  </>
                )}
              </StaggerItem>
            ))}
          </Stagger>
        ) : (
          <EmptyState
            art={<ArtNoWater className="w-48" />}
            title="No water bodies yet"
            body="Search a lake or reservoir, paste coordinates or tap the map. AquaLens saves the outline, so you can assess it again any time."
            action={
              <Button asChild>
                <Link href="/monitor">Assess a water body</Link>
              </Button>
            }
          />
        )}
      </section>

      <Dialog open={confirmDeleteOpen} onOpenChange={setConfirmDeleteOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete selected water bodies?</DialogTitle>
            <DialogDescription>
              You selected <strong>{selectedCount}</strong>{" "}
              {selectedCount === 1 ? "water body" : "water bodies"}. This permanently removes each
              selection and all related sessions, reports, indices, and evidence.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => setConfirmDeleteOpen(false)}
              disabled={bulkDelete.isPending}
            >
              Cancel
            </Button>
            <Button
              type="button"
              variant="destructive"
              onClick={() => void submitBulkDelete()}
              disabled={selectedCount === 0 || bulkDelete.isPending}
            >
              {bulkDelete.isPending ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <Trash2 className="size-4" />
              )}
              Delete selected
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
