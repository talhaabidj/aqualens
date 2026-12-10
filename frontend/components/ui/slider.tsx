"use client";

import * as React from "react";
import * as SliderPrimitive from "@radix-ui/react-slider";
import { cn } from "@/lib/utils";

const Slider = React.forwardRef<
  React.ElementRef<typeof SliderPrimitive.Root>,
  React.ComponentPropsWithoutRef<typeof SliderPrimitive.Root>
>(({ className, "aria-label": label, "aria-labelledby": labelledBy, ...props }, ref) => (
  <SliderPrimitive.Root
    ref={ref}
    className={cn("relative flex w-full touch-none items-center select-none", className)}
    {...props}
  >
    <SliderPrimitive.Track className="relative h-1.5 w-full grow overflow-hidden rounded-full bg-muted">
      <SliderPrimitive.Range className="absolute h-full bg-aqua-500" />
    </SliderPrimitive.Track>
    {/* The name belongs on the thumb (role="slider"): the root is a plain span. */}
    <SliderPrimitive.Thumb
      aria-label={label}
      aria-labelledby={labelledBy}
      className="block size-4 rounded-full border-2 border-aqua-500 bg-card shadow-elev-2 transition-transform hover:scale-110 focus-visible:ring-4 focus-visible:ring-ring focus-visible:outline-hidden"
    />
  </SliderPrimitive.Root>
));
Slider.displayName = SliderPrimitive.Root.displayName;

export { Slider };
