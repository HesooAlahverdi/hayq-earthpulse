from app.services.quality.url_redaction import strip_query


def test_strips_sas_token_query_string():
    signed = (
        "https://sentinel2l2a01.blob.core.windows.net/sentinel2-l2/38/S/PJ/2026/08/20/"
        "S2C_MSIL2A_20260820T073611_N0512_R092_T38SPJ_20260820T111113.SAFE/GRANULE/"
        "L2A_T38SPJ_A010215_20260820T074739/IMG_DATA/R20m/T38SPJ_20260820T073611_SCL_20m.tif"
        "?st=2026-08-21T17%3A26%3A35Z&se=2026-08-22T18%3A11%3A35Z&sp=rl&sv=2025-07-05"
        "&sr=c&skoid=9c8ff44a-6a2c-4dfb-b298-1c9212f64d9a&sktid=72f988bf-86f1-41af-91ab-2d7cd011db47"
        "&skt=2026-08-22T17%3A26%3A19Z&ske=2026-08-29T17%3A26%3A19Z&sks=b&skv=2025-07-05"
        "&sig=61GHEvG5q5zQ%2BdkV9AeSdt0ENGrLodvV9kQcuz1BvAY%3D"
    )

    stable = strip_query(signed)

    assert "?" not in stable
    assert "sig=" not in stable
    assert "st=" not in stable
    assert "se=" not in stable
    assert stable == (
        "https://sentinel2l2a01.blob.core.windows.net/sentinel2-l2/38/S/PJ/2026/08/20/"
        "S2C_MSIL2A_20260820T073611_N0512_R092_T38SPJ_20260820T111113.SAFE/GRANULE/"
        "L2A_T38SPJ_A010215_20260820T074739/IMG_DATA/R20m/T38SPJ_20260820T073611_SCL_20m.tif"
    )


def test_url_with_no_query_is_unchanged():
    url = "https://example.test/path/to/asset.tif"
    assert strip_query(url) == url


def test_fragment_is_also_stripped():
    assert strip_query("https://example.test/asset.tif?sig=abc#frag") == "https://example.test/asset.tif"
