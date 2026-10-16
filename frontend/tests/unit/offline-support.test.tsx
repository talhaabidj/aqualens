import { act, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import manifest from "@/app/manifest";
import { OfflineSupport } from "@/components/offline/offline-support";
import { SERVICE_WORKER_URL } from "@/lib/service-worker";

describe("installable app", () => {
  it("has a manifest with any and maskable icons that opens on the dashboard", () => {
    const m = manifest();
    expect(m.start_url).toBe("/dashboard");
    expect(m.display).toBe("standalone");
    const sizes = (m.icons ?? []).map((i) => `${i.sizes} ${i.purpose}`);
    expect(sizes).toEqual(
      expect.arrayContaining(["192x192 any", "512x512 any", "512x512 maskable"]),
    );
  });

  it("registers one worker URL that carries the API origin", () => {
    expect(SERVICE_WORKER_URL).toMatch(/^\/sw\.js\?api=http/);
  });
});

describe("OfflineSupport", () => {
  it("says so while the device is offline, and hides again online", () => {
    render(<OfflineSupport />);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    act(() => {
      Object.defineProperty(navigator, "onLine", { configurable: true, value: false });
      window.dispatchEvent(new Event("offline"));
    });
    expect(screen.getByRole("status")).toHaveTextContent("You are offline");
    act(() => {
      Object.defineProperty(navigator, "onLine", { configurable: true, value: true });
      window.dispatchEvent(new Event("online"));
    });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("warns when the worker serves saved copies while the device is online", () => {
    const listeners: ((e: MessageEvent) => void)[] = [];
    Object.defineProperty(navigator, "serviceWorker", {
      configurable: true,
      value: {
        addEventListener: (_: string, fn: (e: MessageEvent) => void) => listeners.push(fn),
        removeEventListener: () => undefined,
      },
    });
    render(<OfflineSupport />);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    act(() =>
      listeners.forEach((fn) => fn({ data: { type: "aqualens-saved-copy" } } as MessageEvent)),
    );
    expect(screen.getByRole("status")).toHaveTextContent("AquaLens cannot be reached");
    act(() => listeners.forEach((fn) => fn({ data: { type: "aqualens-fresh" } } as MessageEvent)));
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
});
