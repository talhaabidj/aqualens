import { describe, expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

import { bloomExtentText, chlaText, shareText } from "@/components/session/confidence-card";
import { overlayBox, ScenePicture } from "@/components/session/scene-picture";

describe("overlayBox", () => {
  it("places a map by its bbox inside the picture, in percent", () => {
    const picture: [number, number, number, number] = [73.0, 33.6, 73.2, 33.8];
    expect(overlayBox([73.05, 33.65, 73.15, 33.75], picture)).toEqual({
      left: 25,
      top: 25,
      width: 50,
      height: 50,
    });
    expect(overlayBox(null, picture)).toBeNull();
    expect(overlayBox([73.2, 33.6, 73.1, 33.8], picture)).toBeNull(); // inverted: not a box
  });
});

describe("bloomExtentText", () => {
  it("rounds the share, and never hides a small one as zero", () => {
    expect(bloomExtentText({ pixels: 10, share_above_12: 0.3412, share_above_24: 0.08 })).toBe(
      "34 %",
    );
    expect(bloomExtentText({ pixels: 10, share_above_12: 0.004, share_above_24: 0 })).toBe(
      "under 1 %",
    );
    expect(bloomExtentText({ pixels: 10, share_above_12: 0, share_above_24: 0 })).toBe("0 %");
    // The level 2 share uses the same wording, so a few pixels never read as "0 %".
    expect(shareText(0.004)).toBe("under 1 %");
    expect(shareText(0.08)).toBe("8 %");
  });
});

describe("ScenePicture with a map", () => {
  it("offers a toggle and a legend only when a map and a picture are both there", () => {
    const image = {
      url: "https://img.example/x.jpg",
      bbox: [73.0, 33.6, 73.2, 33.8] as [number, number, number, number],
      width: 720,
      height: 480,
    };
    render(
      <ScenePicture
        image={image}
        alt="lake"
        overlay={{ url: "/uploads/bloom/x.png", bbox: [73.05, 33.65, 73.15, 33.75] }}
      />,
    );
    expect(screen.getByRole("button", { name: "Hide where the algae is" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByLabelText(/Map colours/)).toBeInTheDocument();
    const { container } = render(<ScenePicture image={image} alt="lake" />);
    expect(container.querySelector("button")).toBeNull();
  });

  it("drops the map, its toggle and legend when the map image is gone", () => {
    const image = {
      url: "https://img.example/x.jpg",
      bbox: [73.0, 33.6, 73.2, 33.8] as [number, number, number, number],
      width: 720,
      height: 480,
    };
    const { container } = render(
      <ScenePicture
        image={image}
        alt="lake"
        overlay={{ url: "/uploads/bloom/gone.png", bbox: [73.05, 33.65, 73.15, 33.75] }}
      />,
    );
    const map = container.querySelector('img[src="/uploads/bloom/gone.png"]');
    expect(map).not.toBeNull();
    fireEvent.error(map!);
    expect(container.querySelector('img[src="/uploads/bloom/gone.png"]')).toBeNull();
    expect(screen.queryByRole("button", { name: /where the algae is/ })).toBeNull();
    expect(screen.queryByLabelText(/Map colours/)).toBeNull();
  });
});

describe("chlaText", () => {
  it("never rounds the estimate across a WHO line", () => {
    expect(chlaText(11.5)).toBe("11.5");
    expect(chlaText(11.96)).toBe("11.9");
    expect(chlaText(12)).toBe("12");
    expect(chlaText(28.7)).toBe("28.7");
    expect(chlaText(150.04)).toBe("150");
  });
});
