"use client";

import { useEffect, useState } from "react";

import { fetchSiteSources } from "@/lib/api";
import {
  formatPublicationDate,
  formatSourceType,
  formatVerificationStatus,
} from "@/lib/provenance";
import type { MonitoringSiteFeature, MonitoringSiteSourceRead } from "@/lib/types";

type EvidenceTabProps = {
  siteId: string;
  site: MonitoringSiteFeature;
};

export default function EvidenceTab({ siteId, site }: EvidenceTabProps) {
  const [sources, setSources] = useState<MonitoringSiteSourceRead[] | null>(null);

  useEffect(() => {
    let cancelled = false;
    setSources(null);

    fetchSiteSources(siteId).then((result) => {
      if (!cancelled) setSources(result?.sources ?? []);
    });

    return () => {
      cancelled = true;
    };
  }, [siteId]);

  const isProvisional = site.properties.data_quality !== "verified";

  return (
    <div className="evidence-tab">
      {isProvisional && (
        <p className="evidence-provisional-notice">
          This site's location and status remain <strong>provisional</strong> — not yet
          confirmed by a human reviewer against a trusted source.
        </p>
      )}

      {sources === null ? (
        <p className="hint">Loading supporting evidence…</p>
      ) : sources.length === 0 ? (
        <p className="empty-state">No supporting sources recorded for this site.</p>
      ) : (
        <ul className="evidence-card-list">
          {sources.map((source) => (
            <li key={source.data_source.id} className="evidence-card">
              <h3>{source.data_source.name}</h3>
              <dl className="evidence-card-facts">
                <div>
                  <dt>Organization</dt>
                  <dd>{source.data_source.organization}</dd>
                </div>
                <div>
                  <dt>Published</dt>
                  <dd>{formatPublicationDate(source.data_source.publication_date)}</dd>
                </div>
                <div>
                  <dt>Source type</dt>
                  <dd>{formatSourceType(source.data_source.source_type)}</dd>
                </div>
                {source.source_record_id && (
                  <div>
                    <dt>Cited pages</dt>
                    <dd>{source.source_record_id}</dd>
                  </div>
                )}
                <div>
                  <dt>Verification status</dt>
                  <dd>
                    <span
                      className={
                        source.verified_at
                          ? "badge badge-verified"
                          : "badge badge-unverified"
                      }
                    >
                      {formatVerificationStatus(source.verified_at)}
                    </span>
                  </dd>
                </div>
              </dl>
              <a
                href={source.data_source.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="evidence-card-link"
              >
                View source document
              </a>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
