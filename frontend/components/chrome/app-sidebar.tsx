"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Droplet, History, LayoutGrid, Map, Plus, Settings } from "lucide-react";

import { Logo } from "@/components/chrome/logo";
import { ThemeToggle } from "@/components/chrome/theme-toggle";
import { cn } from "@/lib/utils";

// One name per idea: an assessment is one satellite look at one water body. The routes keep their
// original paths (/monitor, /sessions) so old links still work.
const ITEMS = [
  { href: "/dashboard", label: "Overview", short: "Overview", icon: LayoutGrid },
  { href: "/monitor", label: "New assessment", short: "New", icon: Plus },
  // Short labels: the full names do not fit five tabs on a 320 px phone (76 px in 64).
  { href: "/sessions", label: "Assessments", short: "History", icon: History },
  { href: "/water-bodies", label: "Water bodies", short: "Water", icon: Droplet },
  { href: "/settings", label: "Settings", short: "Settings", icon: Settings },
];

export function AppSidebar() {
  const pathname = usePathname();
  return (
    <aside
      aria-label="Primary navigation"
      className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-border bg-surface-1/60 backdrop-blur-sm lg:flex print:hidden"
    >
      <div className="flex h-14 items-center justify-between border-b border-border px-4">
        <Link href="/" aria-label="AquaLens home">
          <Logo />
        </Link>
        <ThemeToggle />
      </div>
      <nav aria-label="Primary navigation" className="space-y-0.5 flex-1 p-3">
        {ITEMS.map(({ href, label, icon: Icon }) => {
          const active = pathname === href || pathname.startsWith(`${href}/`);
          return (
            <Link
              key={href}
              href={href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex items-center gap-3 rounded-sm px-3 py-2 text-sm transition-colors",
                active
                  ? "bg-secondary text-foreground"
                  : "text-muted-foreground hover:bg-secondary/60 hover:text-foreground",
              )}
            >
              <Icon className="size-4" aria-hidden />
              {label}
            </Link>
          );
        })}
      </nav>
      <div className="border-t border-border p-3">
        <p className="eyebrow">
          <kbd className="rounded-xs border border-border bg-background px-1.5 py-0.5 font-mono text-2xs">
            Ctrl K
          </kbd>{" "}
          finds any water body or page
        </p>
      </div>
    </aside>
  );
}

export function MobileTabBar() {
  const pathname = usePathname();
  return (
    <nav
      aria-label="Primary navigation"
      className="fixed inset-x-0 bottom-0 z-30 flex h-16 items-center justify-around border-t border-border bg-surface-1/95 backdrop-blur-sm lg:hidden print:hidden"
    >
      {ITEMS.map(({ href, label, short, icon: Icon }) => {
        const active = pathname === href || pathname.startsWith(`${href}/`);
        return (
          <Link
            key={href}
            href={href}
            title={label}
            aria-current={active ? "page" : undefined}
            className={cn(
              // Five equal tabs, so a longer label never pushes the others off a small phone.
              "flex min-w-0 flex-1 flex-col items-center justify-center gap-0.5 px-0.5 py-2 text-center text-2xs whitespace-nowrap transition-colors",
              active ? "text-primary" : "text-muted-foreground",
            )}
          >
            <Icon className="size-5" aria-hidden />
            {short}
          </Link>
        );
      })}
    </nav>
  );
}

export { Map as MapIcon };
