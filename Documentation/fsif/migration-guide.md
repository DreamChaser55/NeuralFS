# FSIF Migration Guide

Existing missions with `fsif_version: "1.0"` need no changes. Quote the version so YAML reads it as a string.

To use [FSIF 1.1 features](authoring-guide.md#optional-fsif-11-features), change the version to `fsif_version: "1.1"`. You can then define [reusable Boolean conditions](specification.md#reusable-boolean-conditions-in-fsif-11) or [acknowledge intentional advisories](specification.md#fsif-11-advisory-acknowledgements).

To return to 1.0, inline every condition reference, remove `conditions` and `validation`, and restore `fsif_version: "1.0"`. Validate either change with `fsif-convert PATH.fsif --validate-only`. Campaign files remain at FCIF 1.0.
