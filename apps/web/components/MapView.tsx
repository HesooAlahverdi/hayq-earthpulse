"use client";

import "maplibre-gl/dist/maplibre-gl.css";
import { Map as MapLibreMap, Marker, NavigationControl, Popup } from "maplibre-gl";
import { useCallback, useEffect, useRef, useState } from "react";

import { fetchSiteSources } from "@/lib/api";
import {
  ARMENIA_BOUNDS,
  ARMENIA_BOUNDS_PADDING,
  FALLBACK_BASEMAP_STYLE,
  MAP_LOAD_TIMEOUT_MS,
  PRIMARY_BASEMAP_STYLE,
  RETURN_TO_ARMENIA_LABEL,
  buildArmeniaReturnPadding,
  buildSiteFocusCameraOptions,
} from "@/lib/mapConfig";
import { buildPopupContent } from "@/lib/popup";
import { resolveSiteColor } from "@/lib/siteTypes";
import type { MonitoringSiteFeature } from "@/lib/types";

type MapViewProps = {
  features: MonitoringSiteFeature[];
  onSelectSite: (feature: MonitoringSiteFeature) => void;
  selectedSiteId?: string | null;
};

type MapStatus = "loading" | "loaded" | "failed";

export default function MapView({ features, onSelectSite, selectedSiteId = null }: MapViewProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const markersRef = useRef<Marker[]>([]);

  const [status, setStatus] = useState<MapStatus>("loading");
  const [usingFallback, setUsingFallback] = useState(false);
  const [errorDetail, setErrorDetail] = useState<string | null>(null);
  const [retryToken, setRetryToken] = useState(0);

  // Read inside the selection-focus effect below without making `features`
  // itself a dependency -- the focus effect must fire only when the
  // *selected site* changes, never merely because the features array's
  // identity changed (e.g. a filter toggle), so a user's manual pan/zoom is
  // never yanked back.
  const featuresRef = useRef(features);
  featuresRef.current = features;

  useEffect(() => {
    if (!containerRef.current) return;

    setStatus("loading");
    setUsingFallback(false);
    setErrorDetail(null);

    let attemptedFallback = false;
    let timeoutId: ReturnType<typeof setTimeout> | null = null;

    // `bounds` fits the whole country on first load (Yerevan sits centrally
    // enough to always stay in view); this only runs once per mount/retry --
    // nothing here re-fits the view after the user has panned or zoomed.
    const map = new MapLibreMap({
      container: containerRef.current,
      style: PRIMARY_BASEMAP_STYLE,
      bounds: ARMENIA_BOUNDS,
      fitBoundsOptions: { padding: ARMENIA_BOUNDS_PADDING },
    });
    map.addControl(new NavigationControl(), "top-right");
    mapRef.current = map;

    const clearLoadTimeout = () => {
      if (timeoutId !== null) {
        clearTimeout(timeoutId);
        timeoutId = null;
      }
    };

    const armLoadTimeout = () => {
      clearLoadTimeout();
      timeoutId = setTimeout(() => {
        handleFailure("The basemap did not finish loading in time.");
      }, MAP_LOAD_TIMEOUT_MS);
    };

    const waitForIdle = () => {
      map.once("idle", () => {
        clearLoadTimeout();
        setStatus("loaded");
      });
    };

    // Does not hide failures: every path here ends in either a successful
    // 'loaded' status or a visible 'failed' status with a message -- never
    // a silently blank/stuck map.
    const handleFailure = (message: string) => {
      clearLoadTimeout();
      if (!attemptedFallback) {
        attemptedFallback = true;
        setUsingFallback(true);
        setErrorDetail(message);
        map.setStyle(FALLBACK_BASEMAP_STYLE);
        waitForIdle();
        armLoadTimeout();
      } else {
        setStatus("failed");
        setErrorDetail(message);
      }
    };

    map.on("error", (event) => {
      const message = event.error?.message ?? "Unknown map error";
      console.error("MapLibre error", event.error);
      handleFailure(message);
    });

    waitForIdle();
    armLoadTimeout();

    return () => {
      clearLoadTimeout();
      map.remove();
      mapRef.current = null;
    };
  }, [retryToken]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    let cancelled = false;

    const sync = async () => {
      // Fetched up front (rather than lazily on popup open) so the popup
      // can be built synchronously below -- there are only ever a handful
      // of sites today, so one request per visible site per sync is cheap.
      const sourcesByFeatureId = new Map<string, Awaited<ReturnType<typeof fetchSiteSources>>>();
      await Promise.all(
        features.map(async (feature) => {
          const result = await fetchSiteSources(feature.id);
          sourcesByFeatureId.set(feature.id, result);
        })
      );

      if (cancelled) return;

      markersRef.current.forEach((marker) => marker.remove());
      markersRef.current = [];

      for (const feature of features) {
        if (!feature.geometry || feature.geometry.type !== "Point") continue;
        const [lng, lat] = feature.geometry.coordinates as [number, number];

        const sources = sourcesByFeatureId.get(feature.id)?.sources ?? null;
        const popup = new Popup({ offset: 18, maxWidth: "320px" }).setDOMContent(
          buildPopupContent(feature, sources)
        );

        const marker = new Marker({ color: resolveSiteColor(feature.properties.site_type) })
          .setLngLat([lng, lat])
          .setPopup(popup)
          .addTo(map);

        marker.getElement().addEventListener("click", () => onSelectSite(feature));
        markersRef.current.push(marker);
      }
    };

    sync();

    return () => {
      cancelled = true;
    };
  }, [features, onSelectSite, retryToken]);

  // Focuses the map on a newly-selected site's marker at a fixed, modest
  // local/regional zoom (never a country- or region-wide fitBounds), with
  // padding that keeps the marker visible beside the details drawer. Keyed
  // only on [selectedSiteId, status] -- never re-runs for an unrelated
  // re-render, so a user's manual pan/zoom afterward is preserved.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !selectedSiteId || status !== "loaded") return;

    const feature = featuresRef.current.find((f) => f.id === selectedSiteId);
    if (!feature?.geometry || feature.geometry.type !== "Point") return;

    const [lng, lat] = feature.geometry.coordinates as [number, number];
    map.flyTo(buildSiteFocusCameraOptions(lng, lat, true));
  }, [selectedSiteId, status]);

  const handleRetry = useCallback(() => {
    setRetryToken((token) => token + 1);
  }, []);

  const handleReturnToArmenia = useCallback(() => {
    const map = mapRef.current;
    if (!map) return;
    map.fitBounds(ARMENIA_BOUNDS, { padding: buildArmeniaReturnPadding(selectedSiteId !== null) });
  }, [selectedSiteId]);

  return (
    <div className="map-canvas-wrapper">
      <div ref={containerRef} className="map-canvas" role="region" aria-label="Monitoring sites map" />

      {status === "loaded" && (
        <button type="button" className="map-return-armenia" onClick={handleReturnToArmenia}>
          {RETURN_TO_ARMENIA_LABEL}
        </button>
      )}

      {status === "loading" && (
        <div className="map-overlay map-overlay-loading" role="status">
          <div className="map-spinner" aria-hidden="true" />
          <p>Loading basemap{usingFallback ? " (fallback provider)" : ""}…</p>
        </div>
      )}

      {status === "failed" && (
        <div className="map-overlay map-overlay-error" role="alert">
          <p className="map-overlay-title">Basemap failed to load</p>
          {errorDetail && <p className="map-overlay-detail">{errorDetail}</p>}
          <button type="button" className="map-overlay-retry" onClick={handleRetry}>
            Retry
          </button>
        </div>
      )}
    </div>
  );
}
