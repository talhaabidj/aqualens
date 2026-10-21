import { afterEach, describe, expect, it, vi } from "vitest";

import { nextOffset } from "@/hooks/use-sessions";
import { api, MAX_PAGE } from "@/lib/api-client";

afterEach(() => vi.restoreAllMocks());

const page = (n: number, total: number, start = 0) =>
  new Response(JSON.stringify(Array.from({ length: n }, (_, i) => ({ id: `w${start + i}` }))), {
    status: 200,
    headers: { "x-total-count": String(total) },
  });

describe("lists past the first page", () => {
  it("reads every water body, a page at a time, until the API's total", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(page(MAX_PAGE, MAX_PAGE + 3))
      .mockResolvedValueOnce(page(3, MAX_PAGE + 3, MAX_PAGE));
    const bodies = await api.listWaterBodies();
    expect(bodies).toHaveLength(MAX_PAGE + 3);
    expect(String(fetchMock.mock.calls[1]?.[0])).toContain(`offset=${MAX_PAGE}`);
  });

  it("reads one page of assessments with the total of all of them", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(page(100, 240));
    const first = await api.listSessionsPage({ limit: 100 });
    expect(first.items).toHaveLength(100);
    expect(first.total).toBe(240);
  });

  it("asks for the next page until every row is loaded", () => {
    const p = (n: number) => ({ items: Array.from({ length: n }), total: 240 });
    expect(nextOffset(p(100), [p(100)])).toBe(100);
    expect(nextOffset(p(40), [p(100), p(100), p(40)])).toBeUndefined();
    expect(
      nextOffset({ items: [], total: 240 }, [p(100), { items: [], total: 240 }]),
    ).toBeUndefined();
  });
});
