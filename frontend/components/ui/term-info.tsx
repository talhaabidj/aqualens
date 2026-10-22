"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type PointerEvent } from "react";
import { Info } from "lucide-react";

import { Explainer } from "@/components/art/explainers";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { GLOSSARY, type GlossaryKey } from "@/lib/glossary";
import { cn } from "@/lib/utils";

type Side = "top" | "bottom" | "left" | "right";

/** A short pause before opening, so a pointer passing over the icon does not flash the note. */
const HOVER_OPEN_MS = 120;
/** Time to move from the icon into the note (to reach "Learn more") before it closes. */
const HOVER_CLOSE_MS = 200;

/**
 * Small info-icon with a glossary note and its diagram. A mouse opens it by hovering (owner, QA
 * doc 28), and it stays open while the pointer is over the icon or the note; a tap, click or the
 * keyboard opens it as a popover that stays until Escape or a click elsewhere, so touch and
 * keyboard users get it too (a hover-only tooltip could not be opened by touch, and its "Learn
 * more" link could not be reached from the keyboard). A click on a hover-opened note pins it.
 * Hovering never moves focus.
 */
export function TermInfo({
  termKey,
  side = "top",
  className,
}: {
  termKey: GlossaryKey;
  side?: Side;
  className?: string;
}) {
  const entry = GLOSSARY[termKey];
  const [open, setOpen] = useState(false);
  // Opened by a click, tap or key (stays until dismissed), rather than by hovering.
  const pinned = useRef(false);
  // Closed by the pointer leaving, not by Escape or a click: focus stays where the user has it.
  const closedByHover = useRef(false);
  const timer = useRef<number | undefined>(undefined);
  const clear = () => window.clearTimeout(timer.current);
  useEffect(() => clear, []);

  const hoverIn = (e: PointerEvent) => {
    if (e.pointerType !== "mouse") return;
    clear();
    if (!open) timer.current = window.setTimeout(() => setOpen(true), HOVER_OPEN_MS);
  };
  const hoverOut = (e: PointerEvent) => {
    if (e.pointerType !== "mouse" || pinned.current) return;
    clear();
    timer.current = window.setTimeout(() => {
      closedByHover.current = true;
      setOpen(false);
    }, HOVER_CLOSE_MS);
  };

  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        clear();
        closedByHover.current = false;
        pinned.current = next;
        setOpen(next);
      }}
    >
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label={`What is ${entry.term}?`}
          onPointerEnter={hoverIn}
          onPointerLeave={hoverOut}
          onClick={(e) => {
            // A click on a note the mouse opened keeps it open instead of toggling it shut.
            if (open && !pinned.current) {
              e.preventDefault();
              pinned.current = true;
            }
          }}
          className={cn(
            // the after: layer widens the tap target to 26 px without moving the 14 px icon
            "relative inline-flex size-3.5 shrink-0 items-center justify-center rounded-full text-muted-foreground transition-colors after:absolute after:-inset-1.5 after:content-[''] hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden",
            className,
          )}
        >
          <Info className="size-3.5" aria-hidden />
        </button>
      </PopoverTrigger>
      <PopoverContent
        side={side}
        className="space-y-1 w-72 max-w-[calc(100vw-2rem)] p-3 text-xs"
        onPointerEnter={(e) => e.pointerType === "mouse" && clear()}
        onPointerLeave={hoverOut}
        // A hover shows the note without taking focus from where the user is.
        onOpenAutoFocus={(e) => {
          if (!pinned.current) e.preventDefault();
        }}
        // Closing after a hover does not send focus to the icon (Duo on MR 147).
        onCloseAutoFocus={(e) => {
          if (closedByHover.current) e.preventDefault();
          closedByHover.current = false;
        }}
      >
        {"visual" in entry && entry.visual ? <Explainer visual={entry.visual} /> : null}
        <p className="font-medium text-foreground">{entry.term}</p>
        <p className="text-muted-foreground">{entry.short}</p>
        {"detail" in entry && entry.detail ? (
          <p className="text-muted-foreground">{entry.detail}</p>
        ) : null}
        {"link" in entry && entry.link ? (
          <Link
            href={entry.link}
            className="block text-aqua-500 underline-offset-2 hover:underline"
          >
            Learn more →
          </Link>
        ) : null}
      </PopoverContent>
    </Popover>
  );
}
