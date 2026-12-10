import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { ApiKeysCard } from "@/components/settings/api-keys-card";
import { api } from "@/lib/api-client";
import { setOperatorKey } from "@/lib/operator-key";

function wrap(ui: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

const KEY = {
  id: "k1",
  organisation: "Lake Victoria Basin Commission",
  key_prefix: "aql_ab12",
  assessments_per_hour: 120,
  created_at: "2026-10-19T08:00:00Z",
  last_used_at: null,
  revoked_at: null,
};

describe("ApiKeysCard", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    setOperatorKey(null);
  });

  it("asks for the operator key first", () => {
    wrap(<ApiKeysCard />);
    expect(screen.getByText(/save the operator key above/i)).toBeInTheDocument();
  });

  it("lists keys, issues one shown once, and revokes", async () => {
    setOperatorKey("op-secret");
    const list = vi.spyOn(api, "listApiKeys").mockResolvedValue([KEY]);
    const issue = vi
      .spyOn(api, "issueApiKey")
      .mockResolvedValue({ ...KEY, id: "k2", organisation: "City water", key: "aql_full_key" });
    const revoke = vi.spyOn(api, "revokeApiKey").mockResolvedValue({ ...KEY, revoked_at: "x" });
    wrap(<ApiKeysCard />);
    expect(await screen.findByText("Lake Victoria Basin Commission")).toBeInTheDocument();
    expect(list).toHaveBeenCalledWith("op-secret");
    fireEvent.change(screen.getByLabelText("Organisation"), { target: { value: "City water" } });
    fireEvent.click(screen.getByRole("button", { name: "Issue key" }));
    expect(await screen.findByText("aql_full_key")).toBeInTheDocument();
    expect(issue).toHaveBeenCalledWith("City water", 60);
    fireEvent.click(screen.getByRole("button", { name: /revoke the key of lake victoria/i }));
    await waitFor(() => expect(revoke).toHaveBeenCalledWith("k1"));
  });
});
