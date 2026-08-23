"""One-time, explicitly authorized import of the Artsvanik Tailings Storage
Facility -- the first real (non-synthetic) monitoring site in this project.

This module is deliberately narrow: it imports exactly one reviewed
candidate and registers exactly the two data sources documented in
docs/research/artsvanik-source-review.md. It is not a generic "import any
candidate" tool -- see that document, and
data/candidates/artsvanik.validation.json, for the research and
verification this import relies on.

Every step is idempotent: re-running this against a database that already
has the site/sources/links/batch makes no additional writes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.monitoring_site import MonitoringSite
from app.models.provenance import DataSource, MonitoringSiteSource, SourceType
from app.services.site_import import run_import

CANDIDATE_FILE = (
    Path(__file__).resolve().parents[4] / "data" / "candidates" / "artsvanik.candidate.geojson"
)

_WORLD_BANK_SOURCE_URL = "https://www.eiti.am/file_manager/Useful%20materials/StrategicEng.pdf"
_ZCMC_SOURCE_URL = (
    "https://www.zcmc.am/upload/iblock/4fd/egp4n70vh2z522dgh1qc4zp6vpx5qga0/"
    "Sustainability_report_2024_eng.pdf"
)

_WORLD_BANK_NOTES = (
    "Prepared by Swedish Geological AB with SLR Consultants Ltd., AVAG Solutions Ltd., "
    "AUA Center for Responsible Mining, and AUA Turpanjian Center for Policy Analysis, "
    "for The World Bank (Energy & Extractives), in the context of Armenia's extractive-sector "
    "governance work associated with EITI Armenia, which distributes it publicly. "
    "ISBN 978-9939-831-95-4. No explicit open-content license was found on the pages reviewed; "
    "license fields are left null rather than assumed -- see "
    "docs/research/artsvanik-source-review.md section 7 and docs/research/archive/README.md. "
    "Publication date recorded as 2016-04-01; the source states only 'April, 2016', not an "
    "exact day."
)
_ZCMC_NOTES = (
    "Corporate sustainability report, published by the operator itself (ZCMC). No explicit "
    "open-content license was found on the pages reviewed; license fields are left null rather "
    "than assumed -- see docs/research/artsvanik-source-review.md section 7 and "
    "docs/research/archive/README.md. Publication date recorded as 2024-01-01; the source "
    "identifies only the reporting year 2024, not an exact publication day."
)

_SITE_A_VERIFICATION_NOTES = (
    "Coordinate source. Original text (p.115): 'Dam toe (approximate) 626094.00 m E, "
    "4341351.00 m N, (UTM Zone 38S)'. This point represents the dam toe only -- not the "
    "facility centroid or boundary. 'UTM Zone 38S' was interpreted as UTM zone 38 with the "
    "MGRS latitude-band letter S (32N-40N, which covers Armenia), not a southern-hemisphere "
    "flag; converted via EPSG:32638 (WGS84 / UTM zone 38N) to 46.460532 E, 39.212288 N. A "
    "literal southern-hemisphere reading (EPSG:32738) was computed and rejected -- it lands in "
    "the Southern Ocean. Cross-checked against independent OpenStreetMap reference points "
    "(Kajaran: 27.23 km, matching the source's own 'roughly 27 km'; Syunik village: 0.97 km, "
    "matching 'lies directly above the village of Syunik') and against the source's own embedded "
    "Google Earth image on the same page. Facility profile: pp.114-119. Full methodology: "
    "docs/research/artsvanik-source-review.md section 3. Not verified by a human reviewer -- "
    "data_quality remains provisional."
)
_SITE_B_VERIFICATION_NOTES = (
    "Corroborating operational detail, independent of the coordinate source. Confirms operator "
    "(ZCMC), commissioning year ('this facility has been in operation since 1977'), and location "
    "description ('about 5 kilometers northeast of Kapan, in the lower gorge of the Artsvanik "
    "River'). The 'roughly 27 kilometers straight-line' distance from the Kajaran processing "
    "plant was used as an independent cross-check for the coordinate registered against the "
    "other source. Does not itself provide facility coordinates. See pp.12-13 and pp.120-121. "
    "Full citation detail: docs/research/artsvanik-source-review.md. Not verified by a human "
    "reviewer -- data_quality remains provisional."
)

ARTSVANIK_SLUG = "artsvanik-tailings-storage-facility"


@dataclass
class ArtsvanikImportResult:
    world_bank_source_id: str
    world_bank_source_created: bool
    zcmc_source_id: str
    zcmc_source_created: bool
    site_id: str | None
    site_created: bool
    import_batch_id: str | None
    import_batch_created: bool
    link_a_created: bool
    link_b_created: bool


def _get_or_create_source(
    session: Session,
    *,
    source_url: str,
    name: str,
    organization: str,
    retrieved_at: datetime,
    publication_date: date,
    source_type: SourceType,
    geographic_scope: str,
    notes: str,
    checksum: str,
) -> tuple[DataSource, bool]:
    existing = session.scalar(select(DataSource).where(DataSource.source_url == source_url))
    if existing is not None:
        return existing, False

    source = DataSource(
        name=name,
        organization=organization,
        source_url=source_url,
        license_name=None,
        license_url=None,
        retrieved_at=retrieved_at,
        publication_date=publication_date,
        source_type=source_type,
        geographic_scope=geographic_scope,
        notes=notes,
        checksum=checksum,
    )
    session.add(source)
    session.flush()
    return source, True


def _get_or_upsert_link(
    session: Session,
    *,
    site_id,
    data_source_id,
    source_record_id: str,
    evidence_url: str,
    verification_notes: str,
) -> bool:
    """Returns True if a new row was created, False if an existing row was
    found (and its descriptive fields refreshed to the current text --
    verified_at is never touched here, so a human verification is never
    silently overwritten).
    """
    existing = session.get(MonitoringSiteSource, (site_id, data_source_id))
    if existing is not None:
        existing.source_record_id = source_record_id
        existing.evidence_url = evidence_url
        existing.verification_notes = verification_notes
        return False

    link = MonitoringSiteSource(
        monitoring_site_id=site_id,
        data_source_id=data_source_id,
        source_record_id=source_record_id,
        evidence_url=evidence_url,
        verification_notes=verification_notes,
        verified_at=None,
    )
    session.add(link)
    return True


def import_artsvanik(session: Session) -> ArtsvanikImportResult:
    retrieved_at = datetime(2026, 8, 22, tzinfo=UTC)

    world_bank_source, wb_created = _get_or_create_source(
        session,
        source_url=_WORLD_BANK_SOURCE_URL,
        name="Armenia: Strategic Mineral Sector Sustainability Assessment",
        organization="The World Bank",
        retrieved_at=retrieved_at,
        publication_date=date(2016, 4, 1),
        source_type=SourceType.INTERNATIONAL_ORGANIZATION,
        geographic_scope="Armenia (national)",
        notes=_WORLD_BANK_NOTES,
        checksum="1efacfea84fa28eb121fe5abde31ba9325a3bde8d1a101be913c67367cb6e680",
    )
    zcmc_source, zcmc_created = _get_or_create_source(
        session,
        source_url=_ZCMC_SOURCE_URL,
        name="Sustainability Report 2024",
        organization="Zangezur Copper Molybdenum Combine CJSC",
        retrieved_at=retrieved_at,
        publication_date=date(2024, 1, 1),
        source_type=SourceType.COMPANY_DISCLOSURE,
        geographic_scope="Armenia (Syunik marz -- ZCMC operations)",
        notes=_ZCMC_NOTES,
        checksum="22fad3a5e411552b451aaf8a6d0304967004bf43616142619e60b200fa084d13",
    )
    session.commit()

    import_batch_id: str | None = None
    import_batch_created = False

    existing_site = session.scalar(
        select(MonitoringSite).where(MonitoringSite.slug == ARTSVANIK_SLUG)
    )
    site_created = existing_site is None

    if existing_site is None:
        report = run_import(
            session,
            file_path=CANDIDATE_FILE,
            source_id=world_bank_source.id,
            dry_run=False,
        )
        if report.batch_status == "imported":
            import_batch_id = report.import_batch_id
            import_batch_created = True
        # A "rejected" result here (e.g. duplicate checksum from a
        # concurrent run) is not re-raised: the idempotent lookups below
        # will find whatever the other run created.

    site = session.scalar(select(MonitoringSite).where(MonitoringSite.slug == ARTSVANIK_SLUG))

    link_a_created = False
    link_b_created = False
    if site is not None:
        link_a_created = _get_or_upsert_link(
            session,
            site_id=site.id,
            data_source_id=world_bank_source.id,
            source_record_id="pp. 114-119 (ARTSVANIK TSF profile)",
            evidence_url=_WORLD_BANK_SOURCE_URL,
            verification_notes=_SITE_A_VERIFICATION_NOTES,
        )
        link_b_created = _get_or_upsert_link(
            session,
            site_id=site.id,
            data_source_id=zcmc_source.id,
            source_record_id="pp. 12-13, 120-121",
            evidence_url=_ZCMC_SOURCE_URL,
            verification_notes=_SITE_B_VERIFICATION_NOTES,
        )
        session.commit()

    return ArtsvanikImportResult(
        world_bank_source_id=str(world_bank_source.id),
        world_bank_source_created=wb_created,
        zcmc_source_id=str(zcmc_source.id),
        zcmc_source_created=zcmc_created,
        site_id=str(site.id) if site is not None else None,
        site_created=site_created,
        import_batch_id=import_batch_id,
        import_batch_created=import_batch_created,
        link_a_created=link_a_created,
        link_b_created=link_b_created,
    )
