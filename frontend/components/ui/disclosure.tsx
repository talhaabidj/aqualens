"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { ChevronDown } from "lucide-react";
import { useId, useState, type ReactNode } from "react";

import { cn } from "@/lib/utils";

/**
 * Details on demand: a heading row that opens a section below it. Pages show the answer and keep
 * the supporting detail one click away instead of all at once.
 */
export function Disclosure({
  title,
  summary,
  icon,
  defaultOpen = false,
  keepMounted = false,
  children,
  className,
}: {
  title: ReactNode;
  /** One line under the title saying what is inside. */
  summary?: ReactNode;
  icon?: ReactNode;
  defaultOpen?: boolean;
  /** Keep the content in the page while closed (collapsed and inert, so it cannot be focused):
   * its data loads with the page and opening it is instant. */
  keepMounted?: boolean;
  children: ReactNode;
  className?: string;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const reduce = useReducedMotion();
  const id = useId();
  return (
    <section className={cn("rounded-xl border border-border bg-card", className)}>
      <h2 className="m-0">
        <button
          type="button"
          aria-expanded={open}
          aria-controls={id}
          onClick={() => setOpen((v) => !v)}
          className="flex w-full items-center gap-3 rounded-xl px-5 py-4 text-left transition-colors hover:bg-secondary/40"
        >
          {icon ? <span className="shrink-0">{icon}</span> : null}
          <span className="min-w-0 flex-1">
            <span className="block text-base font-semibold tracking-tight">{title}</span>
            {summary ? (
              <span className="mt-0.5 block text-sm text-muted-foreground">{summary}</span>
            ) : null}
          </span>
          <ChevronDown
            className={cn(
              "size-4 shrink-0 text-muted-foreground transition-transform duration-[var(--duration-base)]",
              open && "rotate-180",
            )}
            aria-hidden
          />
        </button>
      </h2>
      {keepMounted ? (
        <div
          id={id}
          inert={!open}
          className={cn(
            "grid transition-[grid-template-rows,opacity] duration-300 ease-[var(--ease-brand)]",
            open ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0",
          )}
        >
          <div className="relative min-h-0 overflow-hidden">
            <div className="border-t border-border px-5 py-5">{children}</div>
          </div>
        </div>
      ) : null}
      {keepMounted ? null : (
        <AnimatePresence initial={false}>
          {open ? (
            <motion.div
              id={id}
              key="content"
              initial={reduce ? false : { height: 0, opacity: 0 }}
              animate={{ height: "auto", opacity: 1 }}
              exit={reduce ? { opacity: 0 } : { height: 0, opacity: 0 }}
              transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
              className="overflow-hidden"
            >
              <div className="border-t border-border px-5 py-5">{children}</div>
            </motion.div>
          ) : null}
        </AnimatePresence>
      )}
    </section>
  );
}
