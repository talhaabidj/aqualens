import type { Metadata } from "next";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";

import { FadeIn } from "@/components/motion/fade-in";
import { LedgerView } from "@/components/verified/ledger-view";
import { buildMetadata } from "@/lib/seo";

type Props = { params: Promise<{ version: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { version } = await params;
  return buildMetadata({
    title: `Approval ledger v${version}`,
    description: `Every decision a person made and every step an agent took for AquaLens v${version}, read from GitLab and chained with SHA-256.`,
    path: `/verified/releases/${version}`,
  });
}

export default async function ReleaseLedgerPage({ params }: Props) {
  const { version } = await params;
  return (
    <article className="container max-w-5xl py-20">
      <FadeIn>
        <Link
          href="/verified"
          className="inline-flex items-center gap-1 text-sm text-muted-foreground underline-offset-4 hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden />
          Verified science
        </Link>
        <p className="mt-6 font-mono text-2xs tracking-wider text-muted-foreground uppercase">
          Approval ledger
        </p>
        <h1 className="mt-2 font-display text-4xl tracking-tight sm:text-5xl">
          Who approved v{version}, step by step.
        </h1>
        <p className="mt-4 max-w-2xl text-lg text-muted-foreground">
          Agents read the evidence, proposed fixes, reviewed code and drafted the notes. Nothing
          they proposed changed the product until a person said go ahead. This is the record of
          both, taken from the GitLab project.
        </p>
      </FadeIn>
      <div className="mt-12">
        <LedgerView version={version} />
      </div>
    </article>
  );
}
