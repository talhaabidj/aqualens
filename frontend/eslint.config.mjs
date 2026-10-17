// ESLint flat config (ESLint 10, eslint-config-next 16). Same rules as the former .eslintrc.json.
import nextCoreWebVitals from "eslint-config-next/core-web-vitals";
import nextTypescript from "eslint-config-next/typescript";

const config = [
  { ignores: [".next/**", "node_modules/**", "out/**", "playwright-report/**", "test-results/**"] },
  ...nextCoreWebVitals,
  ...nextTypescript,
  {
    rules: {
      "@typescript-eslint/no-unused-vars": [
        "error",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_", caughtErrorsIgnorePattern: "^_" },
      ],
      "@typescript-eslint/consistent-type-imports": [
        "warn",
        { prefer: "type-imports", fixStyle: "inline-type-imports" },
      ],
      "react/no-unescaped-entities": "off",
      // Zod must come from lib/zod.ts, which turns off its JIT (the CSP forbids eval).
      "no-restricted-imports": [
        "error",
        {
          // zod and its subpaths (zod/v4, zod/mini); not @hookform/resolvers/zod, which needs no JIT.
          patterns: [
            { regex: "^zod(/.*)?$", message: 'Import z from "@/lib/zod" (JIT off for the CSP).' },
          ],
        },
      ],
    },
  },
  { files: ["lib/zod.ts"], rules: { "no-restricted-imports": "off" } },
];

export default config;
