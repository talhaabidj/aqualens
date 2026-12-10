"use client";

import { Download } from "lucide-react";

import { Button } from "@/components/ui/button";
import { api, ownerHeaders } from "@/lib/api-client";
import type { UUID } from "@/lib/api-types";

export function DownloadReportButton({
  sessionId,
  className,
}: {
  sessionId: UUID;
  className?: string;
}) {
  const dateTag = new Date().toISOString().slice(0, 10).replaceAll("-", "");
  const filename = `aqualens-analysis-${dateTag}.pdf`;

  const download = async () => {
    const response = await fetch(api.reportUrl(sessionId), { headers: ownerHeaders() });
    if (!response.ok) return;
    const blob = await response.blob();
    const objectUrl = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = objectUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    // The browser reads the blob after click returns. Revoking here can save an empty file.
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
  };

  return (
    <Button type="button" className={className} onClick={() => void download()}>
      <Download className="size-4" />
      Download PDF
    </Button>
  );
}
