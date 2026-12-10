"use client";

import { motion, useReducedMotion, type Variants } from "framer-motion";
import type { ReactNode } from "react";

const VARIANTS: Variants = {
  hidden: { opacity: 0, y: 12 },
  show: { opacity: 1, y: 0 },
};

export function FadeIn({
  children,
  delay = 0,
  className,
  as = "div",
}: {
  children: ReactNode;
  delay?: number;
  className?: string;
  as?: "div" | "section" | "article" | "header" | "footer" | "main" | "li";
}) {
  const Tag = motion[as as keyof typeof motion] as typeof motion.div;
  // With "reduce motion" asked for in the system settings, content is simply there.
  const reduce = useReducedMotion();
  return (
    <Tag
      className={className}
      initial={reduce ? false : "hidden"}
      whileInView="show"
      // amount 0 + a margin below the fold: content is already in place when a fast scroll or a
      // jump link reaches it, instead of a blank area waiting for a quarter of it to be visible.
      viewport={{ once: true, amount: 0, margin: "0px 0px 120px 0px" }}
      transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1], delay }}
      variants={VARIANTS}
    >
      {children}
    </Tag>
  );
}
