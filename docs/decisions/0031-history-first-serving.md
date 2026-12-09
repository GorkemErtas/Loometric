# ADR 0031: History-first serving with an explicit RF Physics fallback

Status: accepted for deployment simplification, 2026-12-09. No research milestone,
model fit, operational promotion or external deployment is introduced.

## Context and dependency inspection

The previous UI exposes five live models although a portfolio visitor primarily
needs one conditional estimate and honest historical evidence. The worker eagerly
deserializes both v1 estimators and constructs the grouped baseline even when only
History Boost or RF Physics is requested.

Inspection through the existing trusted loaders confirmed that the v3 artifact
contains a complete 150-tree RF foundation pipeline and a histogram residual
pipeline. RF Physics also contains 150 trees. Their preprocessing and tree arrays
match, but the complete serialized estimator states have different fingerprints.
Keep the independently pinned standalone v2 fallback; do not infer artifact
identity from equal sample predictions. History Boost still needs its embedded RF
and histogram implementations, pandas/numpy/scipy/sklearn, the frozen feature/code
identities and configuration. Do not prune these dependencies or modify v3 bytes.

The standalone v1 forests/histogram model and grouped baseline are not dependencies
of either selected prediction path. Their original metadata remains necessary for
RF Physics support/training provenance and response contracts. Historical comparison
metrics come from the pinned v3 metadata, not new estimator execution.

## Decision

Add `/api/v1/predictions/automatic`, using the existing synthetic schema version 3
inputs/context and optional mature history, without a client model selector.
Select History Boost when at least two uncensored reports and a report age of at
most 72 hours satisfy the existing history contract. Otherwise select RF Physics.
Exactly one top-level estimator path executes. History Boost internally runs its
frozen foundation and residual pipelines; this is intrinsic to that estimator.

Invalid history remains a validation error. Unsupported physical inputs preserve
abstention. Artifact or environment verification failure remains an error, never a
reason to switch models. Missing/stale history is the only automatic fallback
condition. Neither policy changes target definitions, training, feature timing,
physical heads, support thresholds or NO_ML_PROMOTION.

Selective v1 loading verifies the original independently pinned manifest and its
closed file map, then hashes metadata and every requested executable before
deserializing those exact buffers. Metadata-only access does not unpickle other
models. Default full-bundle verification remains available. Legacy v1/v2/v3 API
selection and full local research artifacts are preserved.

Return selected-model identity/reason explicitly, alongside the full archived
five-model matched comparison metrics with their original v3 manifest provenance.
Those metrics describe already inspected historical synthetic evaluations and do
not imply that all models just executed on the entered inputs.

## Delivery and validation

Commit groups: (1) selective trusted loading, automatic API and parity/guard tests;
(2) simplified bilingual UI and browser regressions; (3) minimal runtime artifact
projection, Docker verification, before/after measurements and resource guidance.
All other models, frozen research code/configuration and historical benchmark
records remain in the repository/workspace. Runtime packaging alone may exclude
unused executables once dependency/absence tests and parity pass.

Use the same pinned base/dependency versions, one numerical thread, ten-second
inference watchdog, 768 MiB child address-space guard, bounded admission, demo
rate limits and shutdown ownership. No startup training or retained fitted-model
cache is introduced. Before/after measurements use matched 1 vCPU/1 GiB local
containers, identical input values, three sequential samples per inference case
and a concurrent admitted planning/job/inference workload. Report kernel cgroup
peak separately from sampled anonymous RSS and idle Docker working set; include
sampling overhead and host-load limitations. Resource guidance follows these
observations rather than adding per-process virtual-address-space ceilings.
