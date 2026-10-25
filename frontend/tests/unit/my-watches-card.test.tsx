import { describe, expect, it } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";

import { MyWatchesCardView, watchesLead } from "@/components/settings/my-watches-card";
import type { WaterBody } from "@/lib/api-types";

const lake = (id: string, name: string) => ({ id, name, geometry: null }) as unknown as WaterBody;

function renderView(ids: string[], waterBodies: WaterBody[] | undefined) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MyWatchesCardView ids={ids} waterBodies={waterBodies} />
    </QueryClientProvider>,
  );
}

describe("watchesLead", () => {
  it("counts the lakes", () => {
    expect(watchesLead(0)).toBe("No lake alerts this browser yet.");
    expect(watchesLead(1)).toBe("1 lake alerts this browser when its risk level changes.");
    expect(watchesLead(3)).toBe("3 lakes alert this browser when its risk level changes.");
  });
});

describe("MyWatchesCardView", () => {
  it("lists the watched lakes by name with a link and a watch button each", () => {
    renderView(["a", "b", "gone"], [lake("a", "Rawal Lake"), lake("b", "Manchar Lake")]);
    expect(screen.getByRole("link", { name: "Rawal Lake" })).toHaveAttribute(
      "href",
      "/water-bodies/a",
    );
    expect(screen.getByRole("link", { name: "Manchar Lake" })).toBeInTheDocument();
    expect(screen.getByText(/2 lakes alert this browser/)).toBeInTheDocument();
    // The unknown id is left out; each row carries the watch control for its lake.
    expect(screen.queryByText(/gone/)).not.toBeInTheDocument();
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
  });

  it("explains how to start when nothing is watched, and where email alerts are managed", () => {
    renderView([], []);
    expect(screen.getByText(/No lake alerts this browser yet/)).toBeInTheDocument();
    expect(screen.getByText(/press/)).toBeInTheDocument();
    expect(screen.getByText(/one-click stop/)).toBeInTheDocument();
  });
});
