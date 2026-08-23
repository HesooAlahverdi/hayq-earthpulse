"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useState } from "react";

import { fetchHealth, fetchReady, fetchSites } from "@/lib/api";
import { isStaticDemoMode } from "@/lib/demoMode";
import { filterFeaturesByType } from "@/lib/filters";
import { SITE_TYPE_ORDER } from "@/lib/siteTypes";
import type { HealthResponse, MonitoringSiteFeature, ReadyResponse, SiteType } from "@/lib/types";

import DemoModeBanner from "./DemoModeBanner";
import Legend from "./Legend";
import ProjectStatusStrip from "./ProjectStatusStrip";
import SidePanel from "./SidePanel";
import SiteDetailsDrawer from "./SiteDetailsDrawer";
import SiteTypeFilters from "./SiteTypeFilters";
import StatusIndicator from "./StatusIndicator";
import TopNav from "./TopNav";

// maplibre-gl touches window/canvas at module load time, so it must never be
// evaluated during server rendering.
const MapView = dynamic(() => import("./MapView"), { ssr: false });

const STATUS_POLL_INTERVAL_MS = 30_000;

export default function Dashboard() {
  const [features, setFeatures] = useState<MonitoringSiteFeature[]>([]);
  const [sitesLoaded, setSitesLoaded] = useState(false);
  const [selectedTypes, setSelectedTypes] = useState<Set<SiteType>>(
    () => new Set(SITE_TYPE_ORDER)
  );
  const [selectedSiteId, setSelectedSiteId] = useState<string | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [ready, setReady] = useState<ReadyResponse | null>(null);

  useEffect(() => {
    let cancelled = false;

    fetchSites().then((collection) => {
      if (cancelled) return;
      setFeatures(collection?.features ?? []);
      setSitesLoaded(true);
    });

    // Static demo mode has no backend to poll -- the DemoModeBanner is
    // shown instead of StatusIndicator below, so health/ready are never
    // even requested.
    if (isStaticDemoMode()) {
      return () => {
        cancelled = true;
      };
    }

    const pollStatus = () => {
      fetchHealth().then((value) => {
        if (!cancelled) setHealth(value);
      });
      fetchReady().then((value) => {
        if (!cancelled) setReady(value);
      });
    };
    pollStatus();
    const interval = setInterval(pollStatus, STATUS_POLL_INTERVAL_MS);

    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, []);

  const visibleFeatures = useMemo(
    () => filterFeaturesByType(features, selectedTypes),
    [features, selectedTypes]
  );

  const selectedFeature = useMemo(
    () => features.find((feature) => feature.id === selectedSiteId) ?? null,
    [features, selectedSiteId]
  );

  const toggleType = useCallback((siteType: SiteType) => {
    setSelectedTypes((current) => {
      const next = new Set(current);
      if (next.has(siteType)) {
        next.delete(siteType);
      } else {
        next.add(siteType);
      }
      return next;
    });
  }, []);

  const handleSelectFeature = useCallback((feature: MonitoringSiteFeature) => {
    setSelectedSiteId(feature.id);
  }, []);

  return (
    <div className="dashboard">
      <TopNav />
      <ProjectStatusStrip pilotSiteCount={features.length} />
      <div className="dashboard-body">
        <aside className="side-panel">
          {isStaticDemoMode() ? <DemoModeBanner /> : <StatusIndicator health={health} ready={ready} />}
          <SiteTypeFilters selectedTypes={selectedTypes} onToggle={toggleType} />
          <SidePanel
            loaded={sitesLoaded}
            totalCount={features.length}
            features={visibleFeatures}
            selectedSiteId={selectedSiteId}
            onSelectSite={setSelectedSiteId}
          />
        </aside>
        <main className="map-area">
          <MapView
            features={visibleFeatures}
            onSelectSite={handleSelectFeature}
            selectedSiteId={selectedSiteId}
          />
          <Legend />
          {selectedFeature && (
            <SiteDetailsDrawer site={selectedFeature} onClose={() => setSelectedSiteId(null)} />
          )}
        </main>
      </div>
    </div>
  );
}
