import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";

import DashboardPage from "@/app/(app)/dashboard/page";
import { LoadProblem, isNotFound } from "@/components/app/load-problem";
import { api, BackendError } from "@/lib/api-client";

afterEach(() => vi.restoreAllMocks());

describe("LoadProblem", () => {
  it("says a missing thing does not exist and offers a way back", () => {
    render(
      <LoadProblem
        error={new BackendError(404, "Session not found", "Session not found")}
        what="assessment"
        back={{ href: "/sessions", label: "All assessments" }}
      />,
    );
    expect(screen.getByText("This assessment does not exist")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "All assessments" })).toHaveAttribute(
      "href",
      "/sessions",
    );
  });

  it("says the service could not be reached, and retries on request", () => {
    const retry = vi.fn();
    render(<LoadProblem error={new TypeError("Failed to fetch")} what="list" onRetry={retry} />);
    expect(screen.getByText("AquaLens could not be reached")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /try again/i }));
    expect(retry).toHaveBeenCalledOnce();
  });

  it("treats a malformed id like a missing one", () => {
    expect(isNotFound(new BackendError(422, "bad id", "bad id"))).toBe(true);
    expect(isNotFound(new BackendError(503, "down", "down"))).toBe(false);
    expect(isNotFound(new Error("network"))).toBe(false);
  });
});

describe("Dashboard with the API down", () => {
  it("says so, instead of greeting an empty account", async () => {
    vi.spyOn(api, "listSessions").mockRejectedValue(new TypeError("Failed to fetch"));
    vi.spyOn(api, "listWaterBodies").mockRejectedValue(new TypeError("Failed to fetch"));
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <DashboardPage />
      </QueryClientProvider>,
    );
    expect(await screen.findByText("AquaLens could not be reached")).toBeInTheDocument();
    expect(screen.queryByText("Getting started")).toBeNull();
  });
});
