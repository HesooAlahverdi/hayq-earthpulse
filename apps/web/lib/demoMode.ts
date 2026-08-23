// Single decision point for static-demo mode (Milestone 6A-Free). Read only
// here and in the app shell (Dashboard.tsx) -- individual tabs/components
// must never branch on this themselves; they call the same @/lib/api
// functions in both modes and get correct data back from whichever
// DataProvider is active. See docs/deployment/free-cloudflare-pages.md.
export function isStaticDemoMode(): boolean {
  return process.env.NEXT_PUBLIC_DEMO_MODE === "static";
}
