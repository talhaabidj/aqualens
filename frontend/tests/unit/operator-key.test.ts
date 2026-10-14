import { afterEach, describe, expect, it, vi } from "vitest";

import { api, BackendError } from "@/lib/api-client";
import { actionError } from "@/lib/errors";
import { setOperatorKey } from "@/lib/operator-key";

afterEach(() => {
  setOperatorKey(null);
  vi.restoreAllMocks();
});

describe("operator key", () => {
  it("is sent with changes only, never with reads", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async () => new Response(JSON.stringify([]), { status: 200 }));
    setOperatorKey("k3y");
    await api.listWaterBodies();
    await api.updateWaterBody("wb", { drinking_water_source: true });
    const [read, write] = fetchMock.mock.calls.map(([, init]) => new Headers(init?.headers));
    expect(read?.get("authorization")).toBeNull();
    expect(write?.get("authorization")).toBe("Bearer k3y");
  });

  it("turns a refusal into a hint about the key", () => {
    const refused = new BackendError(403, "Only the operator…", "Only the operator…");
    expect(actionError(refused, "x")).toContain("operator key in Settings");
    expect(actionError(new Error("boom"), "x")).toBe("boom");
  });
});
