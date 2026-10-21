"use client";

import { useParams, useRouter } from "next/navigation";

import { PageHeader } from "@/components/app/page-header";
import { SectionCard } from "@/components/app/section-card";
import { GlyphFieldObservation } from "@/components/art/glyphs";
import { EvidenceForm } from "@/components/evidence/evidence-form";
import { FadeIn } from "@/components/motion/fade-in";

export default function EvidencePage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const id = params.id;

  return (
    <div className="container max-w-2xl py-10">
      <FadeIn>
        <PageHeader
          glyph={GlyphFieldObservation}
          title="Add a field observation"
          lead="What someone saw at the water today. It is kept with the assessment, and it changes the score once it is verified: sent by the operator or an organisation key, or confirmed by the operator."
          back={{ href: `/sessions/${id}`, label: "Back to the assessment" }}
        />
      </FadeIn>

      <div className="mt-8">
        <FadeIn>
          <SectionCard id="evidence-form-heading" title="What did you see?">
            <EvidenceForm
              sessionId={id}
              onSubmitted={() => {
                router.push(`/sessions/${id}`);
              }}
            />
          </SectionCard>
        </FadeIn>
      </div>
    </div>
  );
}
