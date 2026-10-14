import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { WatchButton } from "@/components/water-body/watch-button";
import { api } from "@/lib/api-client";

vi.mock("@/lib/api-client", () => ({
  api: { getWatchConfig: vi.fn(), watchWaterBody: vi.fn(), unwatchWaterBody: vi.fn() },
}));

function renderButton() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <WatchButton waterBodyId="wb-1" />
    </QueryClientProvider>,
  );
}

const subscriptionJson = {
  endpoint: "https://push.example.com/x",
  keys: { p256dh: "p", auth: "a" },
};

function installPush() {
  const subscription = { endpoint: subscriptionJson.endpoint, toJSON: () => subscriptionJson };
  const pushManager = {
    getSubscription: vi.fn().mockResolvedValue(null),
    subscribe: vi.fn().mockResolvedValue(subscription),
  };
  const registration = { pushManager };
  Object.defineProperty(navigator, "serviceWorker", {
    configurable: true,
    value: {
      register: vi.fn().mockResolvedValue(registration),
      ready: Promise.resolve(registration),
      getRegistration: vi.fn().mockResolvedValue(registration),
    },
  });
  Object.defineProperty(window, "PushManager", {
    configurable: true,
    value: function PushManager() {},
  });
  Object.defineProperty(window, "Notification", {
    configurable: true,
    value: Object.assign(function Notification() {}, {
      permission: "default",
      requestPermission: vi.fn().mockResolvedValue("granted"),
    }),
  });
  return pushManager;
}

describe("WatchButton", () => {
  beforeEach(() => localStorage.clear());
  afterEach(() => {
    vi.clearAllMocks();
    // @ts-expect-error test cleanup of injected browser APIs
    delete navigator.serviceWorker;
    // @ts-expect-error test cleanup
    delete window.PushManager;
  });

  it("renders nothing when the browser cannot receive push", async () => {
    vi.mocked(api.getWatchConfig).mockResolvedValue({ enabled: true, public_key: "AQAB" });
    const { container } = renderButton();
    await waitFor(() => expect(api.getWatchConfig).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });

  it("renders nothing when the server has no alerts configured", async () => {
    installPush();
    vi.mocked(api.getWatchConfig).mockResolvedValue({ enabled: false, public_key: null });
    const { container } = renderButton();
    await waitFor(() => expect(api.getWatchConfig).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });

  it("subscribes and reports watching", async () => {
    const pushManager = installPush();
    vi.mocked(api.getWatchConfig).mockResolvedValue({ enabled: true, public_key: "BAEC" });
    vi.mocked(api.watchWaterBody).mockResolvedValue({ watching: true });
    renderButton();
    await userEvent.click(await screen.findByRole("button", { name: /Watch this lake/ }));
    await screen.findByRole("button", { name: /Watching/ });
    expect(pushManager.subscribe).toHaveBeenCalledWith(
      expect.objectContaining({ userVisibleOnly: true }),
    );
    expect(api.watchWaterBody).toHaveBeenCalledWith("wb-1", subscriptionJson);
    expect(JSON.parse(localStorage.getItem("aqualens-watched") ?? "[]")).toEqual(["wb-1"]);
  });
});
