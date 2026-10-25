import { beforeEach, describe, expect, it, onTestFinished, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { EmailWatch } from "@/components/water-body/email-watch";
import { api } from "@/lib/api-client";

vi.mock("@/lib/api-client", () => ({
  api: { getWatchConfig: vi.fn(), watchByEmail: vi.fn() },
}));

function renderForm() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <EmailWatch waterBodyId="wb-1" />
    </QueryClientProvider>,
  );
}

describe("EmailWatch", () => {
  beforeEach(() => vi.mocked(api.watchByEmail).mockReset());

  it("is hidden when the server has no email configured", async () => {
    vi.mocked(api.getWatchConfig).mockResolvedValue({ enabled: true, public_key: "k" });
    renderForm();
    await new Promise((r) => setTimeout(r, 0));
    expect(screen.queryByRole("button", { name: /Email alerts/ })).not.toBeInTheDocument();
  });

  it("signs up and asks the person to confirm from their inbox", async () => {
    vi.mocked(api.getWatchConfig).mockResolvedValue({
      enabled: false,
      public_key: null,
      email_enabled: true,
    });
    vi.mocked(api.watchByEmail).mockResolvedValue({ status: "check_your_inbox" });
    renderForm();
    await userEvent.click(await screen.findByRole("button", { name: /Email alerts/ }));
    await userEvent.type(
      screen.getByLabelText("Email me when the risk level changes"),
      " ops@utility.org ",
    );
    await userEvent.click(screen.getByRole("button", { name: "Send confirmation email" }));
    expect(api.watchByEmail).toHaveBeenCalledWith("wb-1", "ops@utility.org");
    expect(await screen.findByRole("status")).toHaveTextContent("Check your inbox");
  });

  it("shows why a sign-up failed", async () => {
    vi.mocked(api.getWatchConfig).mockResolvedValue({
      enabled: false,
      public_key: null,
      email_enabled: true,
    });
    // A plain function, not a spy: Vitest's spy tracks how returned promises settle, and that
    // tracking reports a handled rejection as unhandled.
    const spy = api.watchByEmail;
    Object.assign(api, {
      watchByEmail: async () => {
        throw new Error("Too many sign-ups from here");
      },
    });
    onTestFinished(() => {
      Object.assign(api, { watchByEmail: spy });
    });
    renderForm();
    await userEvent.click(await screen.findByRole("button", { name: /Email alerts/ }));
    await userEvent.type(screen.getByLabelText("Email me when the risk level changes"), "a@b.org");
    await userEvent.click(screen.getByRole("button", { name: "Send confirmation email" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many sign-ups from here");
  });
});

describe("EmailWatch with a line", () => {
  beforeEach(() => vi.mocked(api.watchByEmail).mockReset());

  it("refuses to sign up when the box is ticked but the number is missing", async () => {
    vi.mocked(api.getWatchConfig).mockResolvedValue({
      enabled: false,
      public_key: null,
      email_enabled: true,
    });
    vi.mocked(api.watchByEmail).mockResolvedValue({ status: "check_your_inbox" });
    renderForm();
    await userEvent.click(await screen.findByRole("button", { name: /Email alerts/ }));
    await userEvent.type(screen.getByLabelText("Email me when the risk level changes"), "a@b.org");
    await userEvent.click(screen.getByRole("checkbox"));
    await userEvent.clear(screen.getByLabelText("Chlorophyll line in micrograms per litre"));
    await userEvent.click(screen.getByRole("button", { name: "Send confirmation email" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter a line between 0 and 1000");
    expect(api.watchByEmail).not.toHaveBeenCalled();
  });
});

describe("thresholdFrom", () => {
  it("sends a chlorophyll line only when the box is ticked and the number is sane", async () => {
    const { thresholdFrom } = await import("@/components/water-body/email-watch");
    expect(thresholdFrom(false, "12")).toBeNull();
    expect(thresholdFrom(true, "12")).toEqual({ metric: "chla", value: 12 });
    expect(thresholdFrom(true, "24.5")).toEqual({ metric: "chla", value: 24.5 });
    expect(thresholdFrom(true, "")).toBeNull();
    expect(thresholdFrom(true, "-1")).toBeNull();
    expect(thresholdFrom(true, "5000")).toBeNull();
  });
});
