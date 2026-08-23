import { readFileSync } from "node:fs";
import path from "node:path";

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// End-to-end static-demo-mode check (Milestone 6A-Free): renders the real
// tab components against the real @/lib/api seam (never mocked, unlike
// every other *.test.tsx in this directory) with NEXT_PUBLIC_DEMO_MODE
// forced to "static" and only `fetch` stubbed to serve the actual frozen
// snapshot.json. Proves the whole pipeline -- api.ts's provider selection,
// StaticSnapshotDataProvider, and the tab components -- produces the same
// presentation a reviewer sees against the live API, with zero requests to
// any HAYQ API endpoint.
const snapshotPath = path.resolve(import.meta.dirname, "../../public/demo/data/snapshot.json");
const realSnapshot = JSON.parse(readFileSync(snapshotPath, "utf-8"));
const site = realSnapshot.site;

function mockSnapshotFetch() {
  return vi.fn().mockResolvedValue({
    ok: true,
    json: () => Promise.resolve(realSnapshot),
  });
}

async function importFreshTabs() {
  vi.resetModules();
  const [{ default: OverviewTab }, { default: EvidenceTab }, { default: SatelliteComparisonTab }] =
    await Promise.all([
      import("./OverviewTab"),
      import("./EvidenceTab"),
      import("./SatelliteComparisonTab"),
    ]);
  return { OverviewTab, EvidenceTab, SatelliteComparisonTab };
}

describe("static demo mode (end-to-end, real @/lib/api)", () => {
  beforeEach(() => {
    vi.stubEnv("NEXT_PUBLIC_DEMO_MODE", "static");
    global.fetch = mockSnapshotFetch();
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    vi.restoreAllMocks();
  });

  it("renders correct data in Overview and Evidence tabs with zero calls to any HAYQ API endpoint", async () => {
    const { OverviewTab, EvidenceTab } = await importFreshTabs();

    render(
      <>
        <OverviewTab siteId={site.id} site={site} />
        <EvidenceTab siteId={site.id} site={site} />
      </>
    );

    await waitFor(() => expect(screen.getByText("14 catalogued scenes")).toBeInTheDocument());
    expect(screen.getByText("3 of 14 scenes quality-assessed")).toBeInTheDocument();
    expect(screen.getAllByText("2 supporting sources").length).toBeGreaterThan(0);
    await waitFor(() =>
      expect(screen.getByText("Armenia: Strategic Mineral Sector Sustainability Assessment")).toBeInTheDocument()
    );
    expect(screen.getByText("Sustainability Report 2024")).toBeInTheDocument();

    const calledUrls = vi.mocked(global.fetch).mock.calls.map((call) => String(call[0]));
    expect(calledUrls.length).toBeGreaterThan(0);
    for (const url of calledUrls) {
      expect(url).not.toContain("localhost");
      expect(url).not.toMatch(/\/v1\//);
    }
  });

  it("keeps the before/after slider and index selector functional, resolving artifacts to registered static PNGs", async () => {
    const { SatelliteComparisonTab } = await importFreshTabs();
    const user = userEvent.setup();

    render(<SatelliteComparisonTab siteId={site.id} />);

    await waitFor(() => expect(screen.getByRole("slider")).toBeInTheDocument());
    const slider = screen.getByRole("slider");
    expect(slider).toHaveValue("50");

    // Checked via the raw `src` attribute, not the DOM `.src` property --
    // jsdom's property getter always resolves relative URLs against
    // window.location (a "http://localhost:3000" test origin), which would
    // make this assertion fail for an unrelated reason.
    const beforeImg = screen.getByAltText(/Before — /) as HTMLImageElement;
    const afterImg = screen.getByAltText(/After — /) as HTMLImageElement;
    expect(beforeImg.getAttribute("src")).toMatch(/^\/demo\/artifacts\/[0-9a-f-]+\.png$/);
    expect(afterImg.getAttribute("src")).toMatch(/^\/demo\/artifacts\/[0-9a-f-]+\.png$/);

    await user.selectOptions(screen.getByRole("combobox"), "NDVI");
    expect(screen.getByText("Vegetation greenness response.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Difference" }));
    expect(screen.getByAltText("NDVI difference, after minus before")).toBeInTheDocument();
  });

  it("shows the required exploratory/AOI disclaimers verbatim and never a verdict-style environmental claim", async () => {
    const { SatelliteComparisonTab } = await importFreshTabs();

    render(<SatelliteComparisonTab siteId={site.id} />);

    await waitFor(() =>
      expect(
        screen.getByText("Observed spectral differences within an exploratory 5 km search AOI.")
      ).toBeInTheDocument()
    );
    expect(
      screen.getByText("This AOI is not the facility boundary, impact zone, or risk zone.")
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "These results do not establish pollution, leakage, structural instability, " +
          "environmental damage, or safety conditions."
      )
    ).toBeInTheDocument();

    const bodyText = document.body.textContent ?? "";
    expect(bodyText).not.toMatch(/anomaly detected/i);
    expect(bodyText).not.toMatch(/pollution detected/i);
    expect(bodyText).not.toMatch(/\bis safe\b/i);
    expect(bodyText).not.toMatch(/\bis unsafe\b/i);
    expect(bodyText).not.toMatch(/\bhigh risk\b/i);
    expect(bodyText).not.toMatch(/\blow risk\b/i);
  });
});
