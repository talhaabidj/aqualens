import { z } from "@/lib/zod";

const ClientEnvSchema = z.object({
  NEXT_PUBLIC_API_URL: z.url().default("http://localhost:8000"),
  NEXT_PUBLIC_SITE_URL: z.url().default("http://localhost:3000"),
});

export type ClientEnv = z.infer<typeof ClientEnvSchema>;

export const env: ClientEnv = ClientEnvSchema.parse({
  NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL,
  NEXT_PUBLIC_SITE_URL: process.env.NEXT_PUBLIC_SITE_URL,
});
