"""Exploratory spectral comparison (Milestone 5C-1).

Reads only windowed Sentinel-2 L2A COG data for a fixed same-relative-orbit
before/after pair over a site's *search* AOI, resamples every required band
onto one identical analysis grid, computes standard spectral indices
(NDVI/NDWI/MNDWI/NDMI/NBR), and reports descriptive statistics only.

This package computes no environmental, pollution, stability, leakage, or
safety conclusion. Any before/after difference is reported only as
"observed spectral differences within the exploratory search AOI" -- see
docs/spectral-comparison.md.
"""
