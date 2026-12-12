# Security Overrides

Core Bot applies these changes to each new OpenMausBot checkout. `Prepare.py` calls `Apply_Security_Overrides.py` after it stages the source.

## Changes

1. Pin direct dependencies: `tar` 8.1.7 and `ws` 8.23.2.
2. Add pnpm overrides from `Security_Overrides.json`: cross-spawn 7.1.2, undici 7.30.5 and 6.29.2, sharp 0.35.6, brace-expansion 1.1.22, 2.1.8 and 5.1.4, js-yaml 4.3.3, dompurify 3.5.1, ws 8.23.2, zod 4.6.7, vitest and @vitest/mocker 4.1.12, terser 5.51.4, next 16.5.1.
3. Apply `Tar_8_Migration.patch`. In tar 8, `create()` without a file returns a web stream. The workspace backup now wraps it with `Readable.fromWeb`. Tar 8 has no `brotli: false` or `zstd: false` read option, so the backup reader sets `maxDecompressionRatio: 1`. A backup is a plain tar, so any compressed content that expands now stops the read. Two tests move to `createSync` and `entries()`.
4. Write `.npmrc` for drives without links (exFAT): hoisted node_modules, copied files, store inside the project.
5. Copy `pnpm-lock.secured.yaml` over `pnpm-lock.yaml` so that the frozen install is exact.

## Audit result

Before: 1 critical, 46 high, 32 moderate, 5 low.
After: 0 critical, 22 high, 6 moderate, 1 low.

## Accepted risk

All remaining high advisories are in `tar` 7 inside `electron-builder > app-builder-lib`. The latest app-builder-lib still requires tar 7. Tar 8 has a new API, so an override breaks the packager. Electron Builder runs only in the `package:*` scripts. The Core Bot build and tests do not run it. The risk applies only if you package a desktop installer and the packager extracts a hostile archive. Then a crafted archive could write files outside the target folder. Do not package installers until upstream moves to tar 8.

The moderate advisories are minimatch and glob inside the same packager, and the low advisory is katex. A katex 0.18 upgrade changes the math renderer, so it is left for a separate change.
