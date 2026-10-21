"use client";

import { Share2 } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/**
 * Share an assessment: the phone's share sheet where there is one, else the link is copied. On a
 * phone the answer is something to send to a friend or a colleague, more often than a PDF.
 */
export function ShareButton({
  title,
  text,
  className,
}: {
  title: string;
  text: string;
  className?: string;
}) {
  const share = async () => {
    const url = window.location.href;
    if (typeof navigator.share === "function") {
      try {
        await navigator.share({ title, text, url });
        return;
      } catch (err) {
        if ((err as Error)?.name === "AbortError") return; // the person closed the sheet
      }
    }
    try {
      await navigator.clipboard.writeText(url);
      toast.success("Link copied");
    } catch {
      toast.error("Could not copy the link");
    }
  };
  return (
    <Button
      type="button"
      variant="outline"
      size="sm"
      onClick={share}
      className={cn("gap-1.5", className)}
    >
      <Share2 className="size-4" aria-hidden /> Share
    </Button>
  );
}
