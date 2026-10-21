import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";

vi.mock("next/navigation", () => ({ usePathname: () => "/sessions" }));

import { MobileTabBar } from "@/components/chrome/app-sidebar";
import { TopNav } from "@/components/chrome/top-nav";
import { FilterGroup } from "@/components/session/filter-group";

describe("phone navigation", () => {
  it("marks the current tab", () => {
    render(<MobileTabBar />);
    const tabs = within(screen.getByRole("navigation"));
    expect(tabs.getByRole("link", { name: "History" })).toHaveAttribute("aria-current", "page");
  });

  it("keeps 'Assess a water body' in the menu for screens too narrow for the button", async () => {
    render(<TopNav />);
    fireEvent.pointerDown(screen.getByRole("button", { name: "Menu" }), {
      button: 0,
      ctrlKey: false,
    });
    expect(await screen.findByRole("menuitem", { name: "Assess a water body" })).toHaveAttribute(
      "href",
      "/monitor",
    );
  });
});

describe("FilterGroup", () => {
  it("tells assistive technology which option is selected", () => {
    const onChange = vi.fn();
    render(
      <FilterGroup
        label="Status"
        value="failed"
        options={[
          { value: "all", label: "All" },
          { value: "failed", label: "Stopped" },
        ]}
        onChange={onChange}
      />,
    );
    const group = screen.getByRole("group", { name: "Status" });
    expect(within(group).getByRole("button", { name: "Stopped" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    fireEvent.click(within(group).getByRole("button", { name: "All" }));
    expect(onChange).toHaveBeenCalledWith("all");
  });

  it("keeps its name with a spaced label, and two groups with one label stay apart", () => {
    const options = [{ value: "all", label: "Any" }];
    render(
      <>
        <FilterGroup label="Risk level" value="all" options={options} onChange={() => {}} />
        <FilterGroup label="Risk level" value="all" options={options} onChange={() => {}} />
      </>,
    );
    const groups = screen.getAllByRole("group", { name: "Risk level" });
    expect(groups).toHaveLength(2);
    expect(groups[0]?.getAttribute("aria-labelledby")).not.toBe(
      groups[1]?.getAttribute("aria-labelledby"),
    );
  });
});
