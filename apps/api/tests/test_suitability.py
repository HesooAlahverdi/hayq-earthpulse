from app.services.quality.suitability import SuitabilityThresholds, is_candidate_suitable

_DEFAULTS = SuitabilityThresholds()


def _suitable(**overrides) -> bool:
    kwargs = dict(
        unambiguous_match=True,
        crs_valid=True,
        valid_pixel_fraction=1.0,
        combined_obstructed_fraction=0.0,
        no_data_fraction=0.0,
    )
    kwargs.update(overrides)
    return is_candidate_suitable(**kwargs)


def test_ideal_candidate_is_suitable():
    assert _suitable() is True


def test_ambiguous_match_is_never_suitable_regardless_of_stats():
    assert _suitable(unambiguous_match=False) is False


def test_invalid_crs_is_never_suitable():
    assert _suitable(crs_valid=False) is False


def test_combined_obstructed_fraction_at_threshold_passes():
    threshold = _DEFAULTS.max_combined_obstructed_fraction
    assert _suitable(combined_obstructed_fraction=threshold) is True


def test_combined_obstructed_fraction_just_above_threshold_fails():
    assert (
        _suitable(combined_obstructed_fraction=_DEFAULTS.max_combined_obstructed_fraction + 0.001)
        is False
    )


def test_no_data_fraction_at_threshold_passes():
    assert _suitable(no_data_fraction=_DEFAULTS.max_no_data_fraction) is True


def test_no_data_fraction_just_above_threshold_fails():
    assert _suitable(no_data_fraction=_DEFAULTS.max_no_data_fraction + 0.001) is False


def test_valid_pixel_fraction_at_threshold_passes():
    assert _suitable(valid_pixel_fraction=_DEFAULTS.min_valid_pixel_fraction) is True


def test_valid_pixel_fraction_just_below_threshold_fails():
    assert _suitable(valid_pixel_fraction=_DEFAULTS.min_valid_pixel_fraction - 0.001) is False


def test_custom_thresholds_are_respected():
    strict = SuitabilityThresholds(
        max_combined_obstructed_fraction=0.0, max_no_data_fraction=0.0, min_valid_pixel_fraction=1.0
    )
    assert (
        is_candidate_suitable(
            unambiguous_match=True,
            crs_valid=True,
            valid_pixel_fraction=1.0,
            combined_obstructed_fraction=0.0,
            no_data_fraction=0.0,
            thresholds=strict,
        )
        is True
    )
    assert (
        is_candidate_suitable(
            unambiguous_match=True,
            crs_valid=True,
            valid_pixel_fraction=0.99,
            combined_obstructed_fraction=0.0,
            no_data_fraction=0.0,
            thresholds=strict,
        )
        is False
    )
