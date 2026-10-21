"use client";

import Link from "next/link";
import { Info } from "lucide-react";

import { Explainer } from "@/components/art/explainers";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { GLOSSARY, type GlossaryKey } from "@/lib/glossary";
import { cn } from "@/lib/utils";

type Side = "top" | "bottom" | "left" | "right";

/**
 * Small info-icon that opens a glossary note when tapped, clicked or pressed (Escape closes it).
 * Use this anywhere a technical term shows up so a non-expert can learn what it means without
 * leaving the screen. A popover, not a hover tooltip: a tooltip cannot be opened by touch, and
 * its "Learn more" link could not be reached from the keyboard.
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
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label={`What is ${entry.term}?`}
          className={cn(
            // the after: layer widens the tap target to 26 px without moving the 14 px icon
            "relative inline-flex size-3.5 shrink-0 items-center justify-center rounded-full text-muted-foreground transition-colors after:absolute after:-inset-1.5 after:content-[''] hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden",
            className,
          )}
        >
          <Info className="size-3.5" aria-hidden />
        </button>
      </PopoverTrigger>
      <PopoverContent side={side} className="space-y-1 w-72 max-w-[calc(100vw-2rem)] p-3 text-xs">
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
