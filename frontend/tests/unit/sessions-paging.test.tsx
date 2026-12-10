import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { NuqsTestingAdapter } from "nuqs/adapters/testing";

import SessionsPage from "@/app/(app)/sessions/page";
import { api } from "@/lib/api-client";
import type { MonitoringSessionListItem } from "@/lib/api-types";

afterEach(() => vi.restoreAllMocks());

// The whole assessments page renders in jsdom: under a loaded machine or CI runner that has taken
// over 2 s, past Testing Library's 1 s default for findBy/waitFor.
const PAGE_RENDER_MS = 10_000;

const item = (i: number) =>
  ({
    id: `s${i}`,
    water_body_id: `w${i}`,
    water_body_name: `Lake ${i}`,
    status: "complete",
    risk_level: i % 2 ? "high" : "low",
    risk_score: 0.5,
    confidence: "high",
    created_at: "2026-10-01T00:00:00Z",
    updated_at: "2026-10-01T00:00:00Z",
  }) as unknown as MonitoringSessionListItem;

function renderPage(search: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <NuqsTestingAdapter searchParams={search}>
        <SessionsPage />
      </NuqsTestingAdapter>
    </QueryClientProvider>,
  );
}

describe("the assessment list with a filter on", { timeout: 2 * PAGE_RENDER_MS }, () => {
  it("stops loading after a page fails, says so, and offers to try again", async () => {
    const pages = vi
      .spyOn(api, "listSessionsPage")
      .mockResolvedValueOnce({ items: Array.from({ length: 100 }, (_, i) => item(i)), total: 150 })
      .mockRejectedValue(new TypeError("Failed to fetch"));
    renderPage("?risk=high");
    expect(
      await screen.findByRole("button", { name: "Try again" }, { timeout: PAGE_RENDER_MS }),
    ).toBeInTheDocument();
    expect(screen.getByText(/the rest could not be loaded/)).toBeInTheDocument();
    await new Promise((r) => setTimeout(r, 50));
    expect(pages).toHaveBeenCalledTimes(2); // one failed page, then no retry loop
    await waitFor(() => expect(screen.getAllByText(/^Lake \d+$/).length).toBe(50), {
      timeout: PAGE_RENDER_MS,
    });
  });

  it("never says nothing matches while pages it could not load remain", async () => {
    vi.spyOn(api, "listSessionsPage")
      .mockResolvedValueOnce({
        items: Array.from({ length: 100 }, (_, i) => ({ ...item(i), risk_level: "low" })),
        total: 150,
      })
      .mockRejectedValue(new TypeError("Failed to fetch"));
    renderPage("?risk=high");
    expect(
      await screen.findByRole("button", { name: "Try again" }, { timeout: PAGE_RENDER_MS }),
    ).toBeInTheDocument();
    expect(screen.getByText(/0 found in the newest 100 of 150/)).toBeInTheDocument();
    expect(screen.queryByText(/No assessment fits/i)).toBeNull();
  });
});
