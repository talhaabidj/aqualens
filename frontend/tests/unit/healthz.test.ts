import { describe, expect, it } from "vitest";

import { GET } from "@/app/healthz/route";

describe("GET /healthz", () => {
  it("answers ok with the build's commit, or null where no host names it", async () => {
    const body = await GET().json();
    expect(body.status).toBe("ok");
    expect(body.revision === null || typeof body.revision === "string").toBe(true);
  });
});
