# Public copy

Keep this repository free of owner data and local machine configuration. Use synthetic fixtures, environment variables for optional credentials, and the exclusions in `.gitignore`. Preserve a local workflow with no required paid service.

## Gotchas

- `identify.main()` uses speech and artwork fingerprints; the OCR and Gemini helpers are not called by that pipeline.
- Tests must create their own scan files and mock pricing. Do not introduce a private database, transcript, video, or mailbox dependency.
- Never add automation that commits the inventory database.

## Verification milestone

Public-copy preparation: synthetic regression coverage and local secret scans are recorded in `WORKS.md`. The private performance result is user supplied; no benchmark data is included.
