import { z } from "zod";

// Zod's JIT probes `new Function` when a schema is created, which the Content-Security-Policy
// (next.config.ts, no 'unsafe-eval') forbids. Without the JIT Zod validates the same way, just
// without generated code. Import z from here so this runs before any schema exists.
z.config({ jitless: true });

export { z };
