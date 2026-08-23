type ProjectStatusStripProps = {
  pilotSiteCount: number;
};

// A compact, always-visible strip communicating the project's actual scope
// -- a proof of concept with one pilot site on public satellite data --
// never implying national monitoring is currently active (see
// docs/README.md and the milestone's prohibited-claims list).
export default function ProjectStatusStrip({ pilotSiteCount }: ProjectStatusStripProps) {
  const siteLabel = pilotSiteCount === 1 ? "1 pilot site" : `${pilotSiteCount} pilot sites`;

  return (
    <div className="project-status-strip" role="status">
      <span>Proof of concept</span>
      <span aria-hidden="true">·</span>
      <span>{siteLabel}</span>
      <span aria-hidden="true">·</span>
      <span>Public satellite data</span>
    </div>
  );
}
