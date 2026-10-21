import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen } from "@testing-library/react";

import { MapSearch } from "@/components/map/map-search";
import { resetGeocodeCache } from "@/hooks/use-geocode";

const PLACE = [
  {
    place_id: 1,
    display_name: "Rawal Lake, Islamabad, Pakistan",
    name: "Rawal Lake",
    lat: "33.70",
    lon: "73.12",
    class: "natural",
    type: "water",
    importance: 0.5,
  },
];

beforeEach(() => {
  resetGeocodeCache();
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

function typeInto(input: HTMLElement, text: string) {
  for (let i = 1; i <= text.length; i++) {
    fireEvent.change(input, { target: { value: text.slice(0, i) } });
    act(() => vi.advanceTimersByTime(450)); // a normal typing pace, pauses included
  }
}

describe("MapSearch and the Nominatim usage policy", () => {
  it("sends nothing while typing, and one request with the browser's languages on Enter", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify(PLACE), { status: 200 }));
    render(<MapSearch onPick={() => {}} />);
    const box = screen.getByRole("combobox");
    fireEvent.focus(box);
    typeInto(box, "Rawal Lake");
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.getByText(/press enter to search places/i)).toBeInTheDocument();

    fireEvent.keyDown(box, { key: "Enter" });
    await act(async () => {
      vi.advanceTimersByTime(1100);
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const init = fetchMock.mock.calls[0]?.[1] as RequestInit;
    expect(new Headers(init.headers).get("accept-language")).toBeTruthy();
  });

  it("never sends coordinates out of range to the geocoder", () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    render(<MapSearch onPick={() => {}} />);
    const box = screen.getByRole("combobox");
    fireEvent.focus(box);
    fireEvent.change(box, { target: { value: "999, 999" } });
    fireEvent.keyDown(box, { key: "Enter" });
    act(() => vi.advanceTimersByTime(1500));
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.getByText(/not coordinates on earth/i)).toBeInTheDocument();
  });

  it("never picks a row of the previous search while the new one is on its way", async () => {
    const SIMLY = [{ ...PLACE[0], place_id: 2, name: "Simly Dam", display_name: "Simly Dam" }];
    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(new Response(JSON.stringify(PLACE), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify(SIMLY), { status: 200 }));
    const onPick = vi.fn();
    render(<MapSearch onPick={onPick} />);
    const box = screen.getByRole("combobox");
    fireEvent.focus(box);
    fireEvent.change(box, { target: { value: "Rawal Lake" } });
    fireEvent.keyDown(box, { key: "Enter" });
    await act(async () => {
      vi.advanceTimersByTime(100);
    });
    expect(screen.getByText("Rawal Lake, Islamabad, Pakistan")).toBeInTheDocument();

    fireEvent.change(box, { target: { value: "Simly Dam" } });
    fireEvent.keyDown(box, { key: "Enter" }); // searches, after the one-second gap
    fireEvent.keyDown(box, { key: "Enter" }); // pressed again while it waits
    expect(onPick).not.toHaveBeenCalled();
    await act(async () => {
      vi.advanceTimersByTime(1100);
    });
    fireEvent.keyDown(box, { key: "Enter" });
    expect(onPick).toHaveBeenCalledWith(expect.objectContaining({ name: "Simly Dam" }));
  });

  it("tries again when Enter is pressed after a failed search", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(new Response("busy", { status: 503 }))
      .mockResolvedValueOnce(new Response(JSON.stringify(PLACE), { status: 200 }));
    render(<MapSearch onPick={() => {}} />);
    const box = screen.getByRole("combobox");
    fireEvent.focus(box);
    fireEvent.change(box, { target: { value: "Rawal Lake" } });
    fireEvent.keyDown(box, { key: "Enter" });
    await act(async () => {
      vi.advanceTimersByTime(100);
    });
    expect(screen.getByText(/couldn.t reach/i)).toBeInTheDocument();

    fireEvent.keyDown(box, { key: "Enter" });
    await act(async () => {
      vi.advanceTimersByTime(1100);
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(screen.getByText("Rawal Lake, Islamabad, Pakistan")).toBeInTheDocument();
  });
});
