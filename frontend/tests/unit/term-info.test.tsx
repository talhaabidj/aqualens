import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen } from "@testing-library/react";

import { TermInfo } from "@/components/ui/term-info";

const trigger = () => screen.getByRole("button", { name: /what is/i });
const note = () => screen.queryByRole("dialog");
const mouse = { pointerType: "mouse" };

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe("TermInfo", () => {
  it("opens when a mouse hovers the icon, and closes when it leaves", () => {
    render(<TermInfo termKey="riskLevels" />);
    fireEvent.pointerEnter(trigger(), mouse);
    expect(note()).toBeNull(); // a short pause first, so passing over it does not flash
    act(() => vi.advanceTimersByTime(150));
    expect(note()).not.toBeNull();
    expect(document.activeElement).not.toBe(note()); // hovering never moves focus
    fireEvent.pointerLeave(trigger(), mouse);
    act(() => vi.advanceTimersByTime(250));
    expect(note()).toBeNull();
  });

  it("leaves focus where it was when a hover-opened note closes", () => {
    render(
      <>
        <input aria-label="search" />
        <TermInfo termKey="riskLevels" />
      </>,
    );
    const input = screen.getByRole("textbox", { name: "search" });
    input.focus();
    fireEvent.pointerEnter(trigger(), mouse);
    act(() => vi.advanceTimersByTime(150));
    fireEvent.pointerLeave(trigger(), mouse);
    act(() => vi.advanceTimersByTime(250));
    expect(note()).toBeNull();
    act(() => vi.runAllTimers()); // the focus scope restores focus on a timer after closing
    expect(document.activeElement).toBe(input);
  });

  it("stays open while the pointer moves from the icon into the note", () => {
    render(<TermInfo termKey="riskLevels" />);
    fireEvent.pointerEnter(trigger(), mouse);
    act(() => vi.advanceTimersByTime(150));
    fireEvent.pointerLeave(trigger(), mouse);
    fireEvent.pointerEnter(note()!, mouse);
    act(() => vi.advanceTimersByTime(500));
    expect(note()).not.toBeNull();
  });

  it("stays open after a click on a hover-opened note", () => {
    render(<TermInfo termKey="riskLevels" />);
    fireEvent.pointerEnter(trigger(), mouse);
    act(() => vi.advanceTimersByTime(150));
    fireEvent.click(trigger());
    fireEvent.pointerLeave(trigger(), mouse);
    act(() => vi.advanceTimersByTime(500));
    expect(note()).not.toBeNull();
  });

  it("does not open on a touch hover; a tap opens it", () => {
    render(<TermInfo termKey="riskLevels" />);
    fireEvent.pointerEnter(trigger(), { pointerType: "touch" });
    act(() => vi.advanceTimersByTime(500));
    expect(note()).toBeNull();
    fireEvent.click(trigger());
    expect(note()).not.toBeNull();
  });
});
