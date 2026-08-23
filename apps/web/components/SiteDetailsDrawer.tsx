"use client";

import { useEffect, useRef, useState } from "react";

import { EXPLORATORY_ANALYSIS_DISCLAIMER } from "@/lib/spectralComparison";
import type { MonitoringSiteFeature } from "@/lib/types";

import EvidenceTab from "./tabs/EvidenceTab";
import OverviewTab from "./tabs/OverviewTab";
import SatelliteComparisonTab from "./tabs/SatelliteComparisonTab";
import TechnicalDetailsTab from "./tabs/TechnicalDetailsTab";

type TabId = "overview" | "comparison" | "evidence" | "technical";

const TABS: { id: TabId; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "comparison", label: "Satellite comparison" },
  { id: "evidence", label: "Evidence" },
  { id: "technical", label: "Technical details" },
];

type Props = {
  site: MonitoringSiteFeature;
  onClose: () => void;
};

// The redesigned selected-site experience (Milestone 5D): a responsive,
// independently-scrollable drawer with four accessible tabs, overlaying
// (never replacing) the still-usable map. Each tab component fetches its
// own data and stays mounted (hidden, not unmounted) while inactive, so
// switching tabs never re-triggers a fetch or a loading flicker.
export default function SiteDetailsDrawer({ site, onClose }: Props) {
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const tabRefs = useRef<Partial<Record<TabId, HTMLButtonElement | null>>>({});

  useEffect(() => {
    setActiveTab("overview");
  }, [site.id]);

  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  return (
    <aside className="site-details-drawer" aria-label={`${site.properties.name} details`}>
      <div className="drawer-header">
        <h2>{site.properties.name}</h2>
        <button type="button" className="drawer-close" onClick={onClose} aria-label="Close details">
          <span aria-hidden="true">×</span>
        </button>
      </div>

      <p className="drawer-disclaimer">{EXPLORATORY_ANALYSIS_DISCLAIMER}</p>

      <div
        role="tablist"
        aria-label="Site detail sections"
        className="drawer-tabs"
        onKeyDown={(event) => {
          const currentIndex = TABS.findIndex((t) => t.id === activeTab);
          let nextIndex: number | null = null;

          if (event.key === "ArrowRight") nextIndex = (currentIndex + 1) % TABS.length;
          else if (event.key === "ArrowLeft") nextIndex = (currentIndex - 1 + TABS.length) % TABS.length;
          else if (event.key === "Home") nextIndex = 0;
          else if (event.key === "End") nextIndex = TABS.length - 1;

          if (nextIndex !== null) {
            event.preventDefault();
            const nextTab = TABS[nextIndex].id;
            setActiveTab(nextTab);
            tabRefs.current[nextTab]?.focus();
          }
        }}
      >
        {TABS.map((tab) => (
          <button
            key={tab.id}
            ref={(el) => {
              tabRefs.current[tab.id] = el;
            }}
            role="tab"
            id={`drawer-tab-${tab.id}`}
            aria-selected={activeTab === tab.id}
            aria-controls={`drawer-panel-${tab.id}`}
            tabIndex={activeTab === tab.id ? 0 : -1}
            className={activeTab === tab.id ? "drawer-tab active" : "drawer-tab"}
            onClick={() => setActiveTab(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <div className="drawer-body">
        <div
          role="tabpanel"
          id="drawer-panel-overview"
          aria-labelledby="drawer-tab-overview"
          hidden={activeTab !== "overview"}
          tabIndex={0}
        >
          <OverviewTab siteId={site.id} site={site} />
        </div>
        <div
          role="tabpanel"
          id="drawer-panel-comparison"
          aria-labelledby="drawer-tab-comparison"
          hidden={activeTab !== "comparison"}
          tabIndex={0}
        >
          <SatelliteComparisonTab siteId={site.id} />
        </div>
        <div
          role="tabpanel"
          id="drawer-panel-evidence"
          aria-labelledby="drawer-tab-evidence"
          hidden={activeTab !== "evidence"}
          tabIndex={0}
        >
          <EvidenceTab siteId={site.id} site={site} />
        </div>
        <div
          role="tabpanel"
          id="drawer-panel-technical"
          aria-labelledby="drawer-tab-technical"
          hidden={activeTab !== "technical"}
          tabIndex={0}
        >
          <TechnicalDetailsTab siteId={site.id} />
        </div>
      </div>
    </aside>
  );
}
