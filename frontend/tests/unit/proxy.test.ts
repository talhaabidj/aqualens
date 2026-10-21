// @vitest-environment node
import { afterEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";

import { proxy } from "@/proxy";

const request = (path: string) => new NextRequest(new URL(path, "http://localhost:3000"));
const answer = (status: number, body: unknown = {}) =>
  vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(body), { status }));

afterEach(() => vi.restoreAllMocks());

describe("proxy: a missing page is a real 404", () => {
  it("answers 404 for an assessment or water body the API does not know", async () => {
    answer(404);
    expect((await proxy(request("/sessions/00000000-0000-0000-0000-000000000000"))).status).toBe(
      404,
    );
    expect(
      (await proxy(request("/water-bodies/00000000-0000-0000-0000-000000000000"))).status,
    ).toBe(404);
  });

  it("treats a malformed id the same way", async () => {
    answer(422);
    expect((await proxy(request("/sessions/not-a-uuid/report"))).status).toBe(404);
  });

  it("lets an existing page through", async () => {
    const fetchMock = answer(200, { score: 0.5 });
    const response = await proxy(request("/sessions/s1"));
    expect(response.status).toBe(200);
    expect(String(fetchMock.mock.calls[0]?.[0])).toContain("/api/v1/sessions/s1/risk");
  });

  it("asks the API nothing for a prefetch or a client navigation", async () => {
    const fetchMock = answer(404);
    for (const header of ["rsc", "next-router-prefetch"]) {
      const req = new NextRequest(new URL("/sessions/s1", "http://localhost:3000"), {
        headers: { [header]: "1" },
      });
      expect((await proxy(req)).status).toBe(200);
    }
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("lets the page through when the API cannot be reached, so it can say so itself", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("fetch failed"));
    expect((await proxy(request("/water-bodies/w1"))).status).toBe(200);
  });

  it("knows releases from the list of ledgers", async () => {
    answer(200, { approvals: [{ version: "1.1.0" }, { version: "unreleased" }] });
    expect((await proxy(request("/verified/releases/1.1.0"))).status).toBe(200);
    expect((await proxy(request("/verified/releases/9.9.9"))).status).toBe(404);
  });
});
