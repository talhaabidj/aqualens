import Link from "next/link";

import { ArtNotFound } from "@/components/art/illustrations";
import { Button } from "@/components/ui/button";
import { Logo } from "@/components/chrome/logo";

export default function NotFound() {
  return (
    <main className="grid min-h-screen place-items-center px-6">
      <div className="flex max-w-md flex-col items-center gap-5 text-center">
        <Logo className="justify-center" />
        <ArtNotFound className="w-56" />
        <p className="eyebrow">Page not found (404)</p>
        <h1 className="text-3xl font-semibold tracking-tight">Lost at sea.</h1>
        <p className="text-muted-foreground">
          There is nothing at this address. It may have been moved, or the link has a typo.
        </p>
        <div className="flex flex-wrap items-center justify-center gap-2">
          <Button asChild>
            <Link href="/dashboard">Open the app</Link>
          </Button>
          <Button asChild variant="outline">
            <Link href="/">Go home</Link>
          </Button>
        </div>
      </div>
    </main>
  );
}
