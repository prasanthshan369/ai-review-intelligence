/** Demo-only switch (public, not a secret): show the green status badge when healthy. */
export function showHealthyStatus(): boolean {
  return import.meta.env.VITE_SHOW_API_STATUS === 'true'
}
