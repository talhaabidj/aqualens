import type { ReactNode } from "react";

// A template re-mounts on every navigation (a layout does not), so each page settles in when you
// arrive. A CSS animation, not a scripted one: it runs from the first paint, before the page's
// JavaScript loads, and is switched off with reduced motion.
export default function Template({ children }: { children: ReactNode }) {
  return <div className="animate-page-in motion-reduce:animate-none">{children}</div>;
}
