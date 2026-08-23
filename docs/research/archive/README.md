# Research source archive

This directory holds locally-archived copies of third-party source
documents used in [`../artsvanik-source-review.md`](../artsvanik-source-review.md).

## What is, and is not, tracked in version control

**Not tracked** (excluded via `.gitignore`, kept only on this machine/disk):

- `strategic-mineral-sustainability-assessment.pdf`
- `zcmc-sustainability-report-2024.pdf`
- `zcmc-tailings-facility-page.html`
- `eiti-helpful-materials-page.html`
- `strategic-assessment-p115-artsvanik-location-image.png` (a page rendered
  directly from the PDF above; inherits the same licensing uncertainty as
  its source)

**Redistribution licensing for these five files is unconfirmed.** None of
the source pages reviewed displayed an explicit open-content license (see
the source review, §7). They are kept on local disk purely as working
copies for citation, checksum-based duplicate-import detection, and
internal review — **do not commit, publish, email, or otherwise
redistribute these files** until each publisher's actual terms have been
checked.

**This README is tracked**, specifically so the citation metadata below
survives even though the underlying files do not get committed.

## Citation metadata (kept, regardless of the files themselves)

| Title | Publisher | URL | Retrieved | SHA-256 |
|---|---|---|---|---|
| Armenia: Strategic Mineral Sector Sustainability Assessment (April 2016) | The World Bank | https://www.eiti.am/file_manager/Useful%20materials/StrategicEng.pdf | 2026-08-22 | `1efacfea84fa28eb121fe5abde31ba9325a3bde8d1a101be913c67367cb6e680` |
| Sustainability Report 2024 | Zangezur Copper Molybdenum Combine CJSC | https://www.zcmc.am/upload/iblock/4fd/egp4n70vh2z522dgh1qc4zp6vpx5qga0/Sustainability_report_2024_eng.pdf | 2026-08-22 | `22fad3a5e411552b451aaf8a6d0304967004bf43616142619e60b200fa084d13` |
| Tailings facility (gallery page) | Zangezur Copper Molybdenum Combine CJSC | https://www.zcmc.am/en/gallery/tailings-facility | 2026-08-22 | `1094dd8769d080e5034f9ca3cde6ecb677667750ee5f66c89dd0230fa144e999` |
| Helpful materials (index page) | EITI Armenia | https://www.eiti.am/en/helpful-materials | 2026-08-22 | `9f91b516ff396c8d49fe9f3e3f3470299df29246c3bc2e24b2d522b7061f143f` |

Full page-level citations for every extracted claim are in
[`../artsvanik-source-review.md`](../artsvanik-source-review.md) §2 and §6,
which **is** tracked in version control and does not depend on these files
being present.

## Reproducing the archive locally

Anyone who needs to re-verify a checksum or re-read a source can re-fetch
it from the URLs above and confirm the SHA-256 matches this table. If a
checksum no longer matches, the publisher has changed the document since
2026-08-22 and the source review's page citations should be re-checked
against the new version before being relied upon.
