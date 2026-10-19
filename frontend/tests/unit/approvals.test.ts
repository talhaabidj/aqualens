import { describe, expect, it } from "vitest";

import { ledgerFile, ledgerName } from "@/components/verified/approvals";

describe("ledger names", () => {
  it("names a release by its tag and the work since it in words", () => {
    expect(ledgerName("1.1.0", "v1.0.0")).toBe("v1.1.0");
    expect(ledgerName("unreleased", "v1.1.0")).toBe("Since v1.1.0, not released");
    expect(ledgerName("unreleased", null)).toBe("Not released yet");
  });

  it("points to the file the verify command reads", () => {
    expect(ledgerFile("1.1.0")).toBe("backend/ledgers/v1.1.0.json");
    expect(ledgerFile("unreleased")).toBe("backend/ledgers/unreleased.json");
  });
});
