import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";

import { InboxCard, InboxCardView, inboxLead } from "@/components/dashboard/inbox-card";
import { api } from "@/lib/api-client";
import type { LifecycleReport } from "@/lib/api-types";
import { setOperatorKey } from "@/lib/operator-key";

afterEach(() => {
  vi.restoreAllMocks();
  setOperatorKey(null);
});

const ITEMS = [
  {
    kind: "Security",
    ref: "#13",
    url: "https://g/13",
    title: "Findings wait",
    next: "close it, or ask again",
  },
  {
    kind: "Merge request",
    ref: "!157",
    url: "https://g/mr/157",
    title: "Lockfile",
    next: "review it, then merge or close",
  },
];

const REPORT = {
  generated_at: "2026-10-25T12:00:00Z",
  main: { sha: "abc", status: "success", url: null, green_since: null, failing_issue: null },
  release: null,
  production: { deployed: false },
  stages: [],
  inbox: { url: "https://g/11", updated_at: "2026-10-25T10:55:00Z", items: ITEMS },
  incidents: [],
  pipelines_footprint: [],
} as unknown as LifecycleReport;

describe("inboxLead", () => {
  it("counts what waits", () => {
    expect(inboxLead(0)).toBe("Nothing waits for a go-ahead right now.");
    expect(inboxLead(1)).toBe("1 item waits for a go-ahead.");
    expect(inboxLead(3)).toBe("3 items wait for a go-ahead.");
  });
});

describe("InboxCardView", () => {
  it("survives a malformed refresh time", () => {
    render(<InboxCardView items={[]} url={null} updatedAt="not a date" />);
    expect(screen.getByText(/refreshed not yet/)).toBeInTheDocument();
  });

  it("lists each item with its link and next action, and links the inbox", () => {
    render(<InboxCardView items={ITEMS} url="https://g/11" updatedAt="2026-10-25T10:55:00Z" />);
    expect(screen.getByRole("link", { name: "#13" })).toHaveAttribute("href", "https://g/13");
    expect(screen.getByText("Next: review it, then merge or close")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Inbox on GitLab/ })).toHaveAttribute(
      "href",
      "https://g/11",
    );
    expect(screen.getByText(/refreshed 25 Oct 10:55 UTC/)).toBeInTheDocument();
  });
});

describe("InboxCard", () => {
  function renderCard() {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
      <QueryClientProvider client={client}>
        <InboxCard />
      </QueryClientProvider>,
    );
  }

  it("renders nothing for a visitor without the operator key", async () => {
    const spy = vi.spyOn(api, "getLifecycle").mockResolvedValue(REPORT);
    const { container } = renderCard();
    await new Promise((r) => setTimeout(r, 50));
    expect(container).toBeEmptyDOMElement();
    expect(spy).not.toHaveBeenCalled();
  });

  it("shows the inbox to the operator", async () => {
    setOperatorKey("secret");
    vi.spyOn(api, "getLifecycle").mockResolvedValue(REPORT);
    renderCard();
    expect(await screen.findByText("What waits for a person")).toBeInTheDocument();
    expect(screen.getByText("2 items wait for a go-ahead.")).toBeInTheDocument();
  });
});
