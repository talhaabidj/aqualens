"use client";

import { animate, useReducedMotion } from "framer-motion";
import { useEffect, useRef, useState } from "react";

export function AnimatedNumber({
  value,
  format,
  duration = 0.9,
  className,
}: {
  value: number;
  format?: (n: number) => string;
  duration?: number;
  className?: string;
}) {
  const reduce = useReducedMotion();
  const [display, setDisplay] = useState(value);
  const previous = useRef(value);

  useEffect(() => {
    if (reduce) {
      previous.current = value; // shown directly below; the next animation starts here
      return;
    }
    const controls = animate(previous.current, value, {
      duration,
      ease: [0.22, 1, 0.36, 1],
      onUpdate(latest) {
        setDisplay(latest);
      },
      onComplete() {
        previous.current = value;
      },
    });
    return () => controls.stop();
  }, [value, duration, reduce]);

  const shown = reduce ? value : display;
  return <span className={className}>{format ? format(shown) : Math.round(shown)}</span>;
}
