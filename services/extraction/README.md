# Python extraction worker

APP-03 adds the worker that connects queued jobs to OCR and LayoutLMv3 through the versioned extraction contracts. The worker will return terminal processing status, original fields, line-item rows, and source coordinates to the NestJS API.

The evaluated Python packages currently live under `research/`. APP-01 adds the React and NestJS services. Keeping the evaluated code at its existing paths preserves the EVAL-01 source fingerprints.
