import type { Metadata } from "next";
import type { ReactNode } from "react";

import { AppSidebar, MobileTabBar } from "@/components/chrome/app-sidebar";

/**
 * The app is a tool over shared, changing data: kept out of search results and the sitemap, and
 * without the home page's canonical (inherited, it told search engines every app page was a copy
 * of the home page).
 */
export const metadata: Metadata = {
  robots: { index: false, follow: true },
  alternates: { canonical: null },
};

export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen">
      <AppSidebar />
      <div className="flex min-h-screen min-w-0 flex-1 flex-col">
        <main id="main" className="flex-1 pb-20 lg:pb-0 print:pb-0">
          {children}
        </main>
        <MobileTabBar />
      </div>
    </div>
  );
}
