import { afterEach, describe, expect, it, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";

import { WakingNote } from "@/components/ui/waking-note";

afterEach(() => vi.useRealTimers());

describe("WakingNote", () => {
  it("says nothing for a quick load, then says the server is waking up", () => {
    vi.useFakeTimers();
    render(<WakingNote after={5000} />);
    expect(screen.queryByText(/waking up/)).toBeNull();
    act(() => vi.advanceTimersByTime(4999));
    expect(screen.queryByText(/waking up/)).toBeNull();
    act(() => vi.advanceTimersByTime(1));
    expect(screen.getByRole("status")).toHaveTextContent(
      "The server is waking up. The first answer can take up to a minute.",
    );
  });

  it("is gone when the load ends first", () => {
    vi.useFakeTimers();
    const { unmount } = render(<WakingNote after={5000} />);
    expect(vi.getTimerCount()).toBe(1);
    unmount();
    expect(vi.getTimerCount()).toBe(0);
    expect(() => act(() => vi.advanceTimersByTime(6000))).not.toThrow();
    expect(screen.queryByText(/waking up/)).toBeNull();
  });
});
