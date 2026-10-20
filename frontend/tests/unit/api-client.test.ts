import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { BackendError, api, describeDetail } from "@/lib/api-client";

const originalFetch = globalThis.fetch;

describe("api-client", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("returns parsed JSON for successful responses", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: "ok" }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    ) as typeof fetch;
    const result = await api.health();
    expect(result).toEqual({ status: "ok" });
  });

  it("throws a BackendError when the response is not ok", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "Not found" }), {
        status: 404,
        headers: { "content-type": "application/json" },
      }),
    ) as typeof fetch;
    await expect(api.health()).rejects.toBeInstanceOf(BackendError);
  });

  it("builds the correct report URL", () => {
    expect(api.reportUrl("abc-123")).toMatch(/\/api\/v1\/sessions\/abc-123\/report$/);
  });
});

describe("describeDetail", () => {
  it("keeps a plain message", () => {
    expect(describeDetail("Session not found")).toBe("Session not found");
  });

  it("names the field and the rule of a validation error", () => {
    expect(
      describeDetail([
        {
          loc: ["body", "dead_fish_count"],
          msg: "Input should be less than or equal to 100000",
          type: "x",
        },
      ]),
    ).toBe("dead fish count: Input should be less than or equal to 100000");
  });

  it("reads an object with a message", () => {
    expect(
      describeDetail({ message: "One or more water bodies were not found", missing_ids: [] }),
    ).toBe("One or more water bodies were not found");
  });

  it("gives up on an empty body", () => {
    expect(describeDetail(undefined)).toBeNull();
    expect(describeDetail([])).toBeNull();
  });
});
