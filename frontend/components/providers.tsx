"use client";

import "maplibre-gl/dist/maplibre-gl.css";

import { MotionConfig } from "framer-motion";
import { ThemeProvider } from "next-themes";
import { QueryClientProvider } from "@tanstack/react-query";
import { NuqsAdapter } from "nuqs/adapters/next/app";
import { Toaster } from "sonner";
import { useState, type ReactNode } from "react";

import { TooltipProvider } from "@/components/ui/tooltip";
import { makeQueryClient } from "@/lib/query-client";

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(() => makeQueryClient());

  return (
    <ThemeProvider attribute="class" defaultTheme="system" enableSystem disableTransitionOnChange>
      <NuqsAdapter>
        <QueryClientProvider client={queryClient}>
          {/* "user": people who ask their system for reduced motion get fades without movement. The
              same rule on the server and in the browser keeps hydration identical. */}
          <MotionConfig reducedMotion="user">
            <TooltipProvider delayDuration={150} skipDelayDuration={300}>
              {children}
            </TooltipProvider>
          </MotionConfig>
          <Toaster
            position="bottom-right"
            richColors
            closeButton
            toastOptions={{
              style: {
                background: "var(--card)",
                color: "var(--card-foreground)",
                border: "1px solid var(--border)",
                fontFamily: "var(--font-sans)",
              },
            }}
          />
        </QueryClientProvider>
      </NuqsAdapter>
    </ThemeProvider>
  );
}
