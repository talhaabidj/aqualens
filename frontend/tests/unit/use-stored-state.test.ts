import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { useStoredState } from "@/hooks/use-stored-state";

const parse = (raw: string) => JSON.parse(raw) as string;

describe("useStoredState", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it("keeps a change in memory when storage refuses the write but still reads an old value", () => {
    window.localStorage.setItem("basemap", JSON.stringify("street"));
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("quota exceeded", "QuotaExceededError");
    });
    const { result } = renderHook(() => useStoredState("basemap", "street", parse));
    act(() => result.current[1]("satellite"));
    expect(result.current[0]).toBe("satellite");
  });

  it("goes back to storage once a write succeeds again", () => {
    const failing = vi.spyOn(Storage.prototype, "setItem").mockImplementationOnce(() => {
      throw new DOMException("quota exceeded", "QuotaExceededError");
    });
    const { result } = renderHook(() => useStoredState("theme-test", "a", parse));
    act(() => result.current[1]("b"));
    failing.mockRestore();
    act(() => result.current[1]("c"));
    expect(result.current[0]).toBe("c");
    expect(window.localStorage.getItem("theme-test")).toBe(JSON.stringify("c"));
  });
});
