import { env } from "@/lib/env";

/**
 * The one service worker URL, for push alerts and offline reads. The API origin rides along so
 * the worker knows which cross-origin reads it may keep for offline use. Registering any other
 * URL would replace the worker without it.
 */
export const SERVICE_WORKER_URL = `/sw.js?api=${encodeURIComponent(env.NEXT_PUBLIC_API_URL)}`;

export function registerServiceWorker(): Promise<ServiceWorkerRegistration> {
  return navigator.serviceWorker.register(SERVICE_WORKER_URL);
}
