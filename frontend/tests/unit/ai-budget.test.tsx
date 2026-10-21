import { describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";

import { AgentTraceCard, BUDGET_NARRATOR } from "@/components/session/agent-trace";
import { api } from "@/lib/api-client";

describe("an assessment the AI budget did not cover", () => {
  it("says the agents did not run and that the science is unchanged", async () => {
    vi.spyOn(api, "getAgentTrace").mockResolvedValue(null as never);
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <AgentTraceCard sessionId="s1" sessionStatus="complete" modelId={BUDGET_NARRATOR} />
      </QueryClientProvider>,
    );
    expect(await screen.findByText("The AI agents did not run")).toBeInTheDocument();
    expect(screen.getByText(/worked out exactly as with the agents/)).toBeInTheDocument();
  });
});
