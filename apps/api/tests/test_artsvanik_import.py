"""Tests for the one-time, authorized Artsvanik import (Milestone 4B-2).

Unlike the other importer tests, these deliberately do NOT delete the site
or sources they touch: this import creates real, permanent production
data, not disposable test fixtures. Idempotency is instead proven by
calling import_artsvanik() twice within the same test and asserting the
second call creates nothing new -- which is true whether this is the very
first time it has ever run, or the hundredth.
"""

import uuid

from sqlalchemy import select

from app.models.monitoring_site import DataQuality, MonitoringSite
from app.models.provenance import MonitoringSiteSource
from app.services.artsvanik_import import ARTSVANIK_SLUG, import_artsvanik


def test_import_artsvanik_is_idempotent(db_session):
    first = import_artsvanik(db_session)
    second = import_artsvanik(db_session)

    assert first.site_id is not None
    assert second.site_id == first.site_id
    assert second.world_bank_source_id == first.world_bank_source_id
    assert second.zcmc_source_id == first.zcmc_source_id

    # The second call must not create anything new, regardless of what the
    # first call did.
    assert second.world_bank_source_created is False
    assert second.zcmc_source_created is False
    assert second.site_created is False
    assert second.import_batch_created is False
    assert second.link_a_created is False
    assert second.link_b_created is False


def test_import_artsvanik_creates_exactly_one_site(db_session):
    import_artsvanik(db_session)
    import_artsvanik(db_session)  # run twice to prove no duplication

    sites = db_session.scalars(
        select(MonitoringSite).where(MonitoringSite.slug == ARTSVANIK_SLUG)
    ).all()

    assert len(sites) == 1


def test_import_artsvanik_creates_exactly_two_source_associations(db_session):
    result = import_artsvanik(db_session)
    import_artsvanik(db_session)  # run twice to prove no duplication

    site_id = uuid.UUID(result.site_id)
    links = db_session.scalars(
        select(MonitoringSiteSource).where(MonitoringSiteSource.monitoring_site_id == site_id)
    ).all()

    assert len(links) == 2
    linked_source_ids = {str(link.data_source_id) for link in links}
    assert linked_source_ids == {result.world_bank_source_id, result.zcmc_source_id}


def test_import_artsvanik_preserves_provisional_status_and_never_verifies(db_session):
    result = import_artsvanik(db_session)

    site = db_session.get(MonitoringSite, uuid.UUID(result.site_id))
    assert site is not None
    assert site.data_quality == DataQuality.PROVISIONAL
    assert site.is_demo is False

    links = db_session.scalars(
        select(MonitoringSiteSource).where(
            MonitoringSiteSource.monitoring_site_id == uuid.UUID(result.site_id)
        )
    ).all()
    assert len(links) == 2
    assert all(link.verified_at is None for link in links)


def test_import_artsvanik_coordinates_and_no_boundary(db_session):
    from geoalchemy2.shape import to_shape

    result = import_artsvanik(db_session)
    site = db_session.get(MonitoringSite, uuid.UUID(result.site_id))

    assert site is not None
    point = to_shape(site.location)
    assert point.x == 46.460532
    assert point.y == 39.212288
    assert site.boundary is None
