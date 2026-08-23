// Static demo mode's always-visible banner (Milestone 6A-Free) -- replaces
// StatusIndicator's live backend status, since static mode has no backend
// to poll. Required wording, verbatim -- see
// docs/deployment/free-cloudflare-pages.md.
export const DEMO_SNAPSHOT_HEADLINE = "Proof-of-concept snapshot · 1 pilot site · Public satellite data";
export const DEMO_SNAPSHOT_NOTICE =
  "This is a static demonstration snapshot, not live national monitoring.";

export default function DemoModeBanner() {
  return (
    <section className="demo-mode-banner" role="status" aria-label="Static demo mode">
      <p className="demo-mode-headline">{DEMO_SNAPSHOT_HEADLINE}</p>
      <p className="demo-mode-notice">{DEMO_SNAPSHOT_NOTICE}</p>
    </section>
  );
}
