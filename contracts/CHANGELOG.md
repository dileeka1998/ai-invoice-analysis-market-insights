# Contract changes

## 0.1.0 unreleased review fixes — 27 November 2026

- Avoided page-count allocations and handled integral numeric page indexes consistently.
- Tightened whole-string patterns for structured values, including currency codes.
- Limited accepted timestamp precision to microseconds to preserve audit chronology.
- Shared prediction and issue schema definitions across their containers.
- Added focused regressions and isolated the unknown-source-reference test.
- Changes remain local pending review of the proposed commit messages.

## 0.1.0 review draft — 26 November 2026

- Added original extraction and separate auditable review records.
- Defined source coordinates, line-item grouping, scores and explicit processing states.
- Added typed normalised values and correction/verification/reopening events.
- Added local schema/semantic validation and a raw-only DocILE-format adapter.
- Added eleven fictional payloads and tests. No real invoice contents or model results used.
- User review is pending. This version does not freeze the final experimental protocol.
