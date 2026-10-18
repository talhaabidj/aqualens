"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft } from "lucide-react";

import { EvidenceForm } from "@/components/evidence/evidence-form";
import { FadeIn } from "@/components/motion/fade-in";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function EvidencePage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const id = params.id;

  return (
    <div className="container max-w-2xl py-10">
      <FadeIn>
        <Link
          href={`/sessions/${id}`}
          className="inline-flex items-center gap-1 eyebrow hover:text-foreground"
        >
          <ArrowLeft className="size-3.5" aria-hidden /> Back to the assessment
        </Link>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">
          Add a field observation
        </h1>
        <p className="mt-2 text-muted-foreground">
          What someone saw at the water today. The assessment is scored again with it, and its
          summary is rewritten.
        </p>
      </FadeIn>

      <div className="mt-8">
        <FadeIn>
          <Card>
            <CardHeader>
              <CardTitle>What did you see?</CardTitle>
            </CardHeader>
            <CardContent>
              <EvidenceForm
                sessionId={id}
                onSubmitted={() => {
                  router.push(`/sessions/${id}`);
                }}
              />
            </CardContent>
          </Card>
        </FadeIn>
      </div>
    </div>
  );
}
