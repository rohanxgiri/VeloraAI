# M5B interactive tax preparation workspace

## Implementation plan

1. Reuse the M5A shell, controls and scoped query cache. Add typed reads for the existing workflows and keep the browser dependent on server decisions.
2. Build document collection, PDF page preview and versioned evidence review. Add the focused source and history reads needed to review an individual document or conflict.
3. Build reconciliation, statutory declarations, computation review, and internal return preparation and review. Use the backend declaration schemas for editable inputs and preserve the financial values and statuses supplied by the server.
4. Run the live ITR-1, 44AD and 44ADA browser journeys and failure scenarios. Inspect the major workflows with synthetic evidence at multiple viewport sizes.

The practice overview keeps its bounded recent case counts. Computing exact counts from the detailed case reads would make every dashboard refresh depend on the entire practice. M5B leaves export routes and statutory arithmetic on their existing backend contracts. The official export worktree remains separate.
