import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";

import { EvidenceForm, photoProblem } from "@/components/evidence/evidence-form";
import { EvidenceList } from "@/components/evidence/evidence-list";
import { api } from "@/lib/api-client";
import type { FieldEvidence } from "@/lib/api-types";
import { setOperatorKey } from "@/lib/operator-key";

const observation = (id: string, verified: boolean): FieldEvidence => ({
  id,
  session_id: "s1",
  water_color: "green",
  odor: "musty",
  algae_present: true,
  dead_fish_count: 0,
  rainfall_mm: 0,
  complaints_count: 0,
  notes: null,
  photo_url: null,
  latitude: null,
  longitude: null,
  reporter_name: null,
  verified,
  created_at: "2026-10-20T10:00:00Z",
});

function renderList(items: FieldEvidence[]) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <EvidenceList sessionId="s1" items={items} />
    </QueryClientProvider>,
  );
}

afterEach(() => {
  setOperatorKey(null);
  vi.restoreAllMocks();
});

describe("EvidenceList", () => {
  it("marks an unverified observation as not counted, and offers no actions to visitors", () => {
    renderList([observation("a", false), observation("b", true)]);
    expect(screen.getAllByText(/unverified · not in the score/i)).toHaveLength(1);
    expect(screen.queryByRole("button", { name: /count it in the score/i })).toBeNull();
    expect(screen.queryByRole("button", { name: /remove/i })).toBeNull();
  });

  it("lets the operator count an observation in the score", async () => {
    setOperatorKey("k3y");
    const confirm = vi.spyOn(api, "confirmEvidence").mockResolvedValue(observation("a", true));
    renderList([observation("a", false)]);
    fireEvent.click(await screen.findByRole("button", { name: /count it in the score/i }));
    await waitFor(() => expect(confirm).toHaveBeenCalledWith("s1", "a"));
  });

  it("lets the operator remove an observation", async () => {
    setOperatorKey("k3y");
    const remove = vi.spyOn(api, "deleteEvidence").mockResolvedValue(undefined);
    renderList([observation("b", true)]);
    expect(screen.queryByRole("button", { name: /count it in the score/i })).toBeNull();
    fireEvent.click(await screen.findByRole("button", { name: /remove/i }));
    await waitFor(() => expect(remove).toHaveBeenCalledWith("s1", "b"));
  });
});

describe("photoProblem", () => {
  it("refuses what the API would refuse, before uploading it", () => {
    expect(photoProblem(new File(["x"], "notes.txt", { type: "text/plain" }))).toMatch(/JPEG, PNG/);
    const big = new File([new Uint8Array(11 * 1024 * 1024)], "big.jpg", { type: "image/jpeg" });
    expect(photoProblem(big)).toMatch(/over 10 MB/);
    expect(photoProblem(new File(["x"], "ok.jpg", { type: "image/jpeg" }))).toBeNull();
  });
});

describe("evidence form messages", () => {
  it("say what to enter, in the API's limits", async () => {
    const { SCHEMA } = await import("@/components/evidence/evidence-form");
    const base = { water_color: "green", odor: "none", algae_present: false, rainfall_mm: 0 };
    const message = (fields: Record<string, unknown>) =>
      SCHEMA.safeParse({ ...base, dead_fish_count: 0, complaints_count: 0, ...fields }).error
        ?.issues[0]?.message;
    expect(message({ dead_fish_count: -1 })).toBe("Enter 0 or more.");
    expect(message({ complaints_count: 2.5 })).toBe("Enter a whole number.");
    expect(message({ dead_fish_count: 100_001 })).toBe("At most 100,000.");
    expect(message({ rainfall_mm: 2_001 })).toBe("At most 2,000 mm in 24 hours.");
    expect(message({})).toBeUndefined();
  });
});

describe("EvidenceForm", () => {
  it("opens the folded field-team numbers when one of them stops the submit", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const submit = vi.spyOn(api, "submitEvidence");
    const { container } = render(
      <QueryClientProvider client={client}>
        <EvidenceForm sessionId="s1" />
      </QueryClientProvider>,
    );
    const fold = container.querySelector("details")!;
    // The browser fires "toggle" after the change; let it reach React before going on.
    const setFold = async (open: boolean) => {
      fold.open = open;
      await act(() => new Promise((r) => setTimeout(r, 20)));
    };
    await setFold(true);
    fireEvent.change(screen.getByLabelText(/rain in the last 24 h/i), {
      target: { value: "5000" },
    });
    await setFold(false);
    expect(fold.open).toBe(false);
    fireEvent.submit(container.querySelector("form")!);
    expect(await screen.findByText(/at most 2,000 mm/i)).toBeTruthy();
    await waitFor(() => expect(fold.open).toBe(true));
    expect(submit).not.toHaveBeenCalled();
  });
});
