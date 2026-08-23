"""API-level serialization checks for the real Artsvanik site (Milestone
4B-2). These call import_artsvanik() first (idempotent, safe to call any
number of times) so the tests are self-sufficient regardless of whether
the one-time CLI import has already been run against this database.
"""

from app.services.artsvanik_import import import_artsvanik


def test_get_site_returns_artsvanik_with_expected_properties(client, db_session):
    result = import_artsvanik(db_session)

    response = client.get(f"/v1/sites/{result.site_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "Feature"
    assert body["id"] == result.site_id
    assert body["geometry"] == {"type": "Point", "coordinates": [46.460532, 39.212288]}

    props = body["properties"]
    assert props["name"] == "Artsvanik Tailings Storage Facility"
    assert props["slug"] == "artsvanik-tailings-storage-facility"
    assert props["site_type"] == "tailings_facility"
    assert props["operational_status"] == "active"
    assert props["marz"] == "Syunik"
    assert props["data_quality"] == "provisional"
    assert props["supporting_source_count"] == 2
    assert props["last_verified_at"] is None
    assert props["is_demo"] is False
    assert props["boundary"] is None


def test_get_sites_list_includes_artsvanik(client, db_session):
    result = import_artsvanik(db_session)

    response = client.get("/v1/sites")

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "FeatureCollection"
    matching = [f for f in body["features"] if f["id"] == result.site_id]
    assert len(matching) == 1
    assert matching[0]["properties"]["data_quality"] == "provisional"


def test_get_site_sources_returns_both_registered_sources(client, db_session):
    result = import_artsvanik(db_session)

    response = client.get(f"/v1/sites/{result.site_id}/sources")

    assert response.status_code == 200
    body = response.json()
    assert body["monitoring_site_id"] == result.site_id
    assert len(body["sources"]) == 2

    organizations = {s["data_source"]["organization"] for s in body["sources"]}
    assert organizations == {
        "The World Bank",
        "Zangezur Copper Molybdenum Combine CJSC",
    }
    # Never verified, per the task -- no source link has a verification
    # timestamp.
    assert all(s["verified_at"] is None for s in body["sources"])
    assert all(s["data_source"]["license_name"] is None for s in body["sources"])


def test_get_sources_includes_both_artsvanik_sources(client, db_session):
    result = import_artsvanik(db_session)

    response = client.get("/v1/sources")

    assert response.status_code == 200
    ids = {s["id"] for s in response.json()["sources"]}
    assert result.world_bank_source_id in ids
    assert result.zcmc_source_id in ids
