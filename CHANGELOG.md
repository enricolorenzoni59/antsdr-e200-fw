# Changelog

## Unreleased

## v0.1.0-dev.2

- Move to ADI Linux 6.12.120, Buildroot 2026.08.2 and the Arm GNU 15.2.rel1 toolchain (#25).
- Build libiio, iiod and the board tools from upstream libiio `main` e6064c81
  (1.1.0). The E200 iiod patches apply unchanged (#33).
- Transmit queued TX blocks before the output DMA is aborted. The wait is
  bounded by `industrialio_buffer_dmaengine.tx_drain_timeout_ms` (default
  2000 ms). Short TX sessions and the end of bursts are no longer lost (#29, #32).
- Keep a running legacy stream when a libiio 1.x client refreshes channel
  formats. This removes RF gaps and `EINVAL` on legacy TX (#30, #31).
- Hardware validation of this image: [validation record](docs/validation-2026-12-02.md).

### Earlier unreleased changes

- Migrate all firmware libraries and local tools to native libiio 1.0.0, with
  the pinned upstream libad9361 v1 API port. Keep legacy network clients working.
- Remove the old libiio ABI shim, retained 0.26 daemon and private runtime path.
  Reject legacy artifacts and ELF dependencies during userspace/image checks.
- Compile the patched native IIO stack in Linux CI. Full ARM build and fresh
  E200 hardware qualification remain pending for the migrated image.
- Default to `./build.sh` and publish the verified microSD image as `build/image.raw`.
- Remove laboratory archives, alternate build entry points and unrelated experiments.

- License original project code and documentation under GPL-3.0-or-later.
  Preserve third-party licenses and permissions already granted for earlier
  MIT versions; document the scope in `LICENSING.md`.

## v0.1.0-dev.1 — public developer preview

- Publish the standalone E200 firmware source tree with component pins and provenance.
- Add a public-source SD build pipeline, structural packaging checks and manifests.
- Use the verified official v0.39 BOOT.BIN in the public build; historical lab
  BOOT.BIN qualification is not inherited.
- Run Python regressions, native transport/lifetime sanitizers, RX layout guards
  and zero-copy pipeline checks in GitHub Actions.
- Provide separately installed, unpatched libiio 0.26 and 1.0 host clients.
- Preserve selected historical reports and an index of omitted raw evidence.
- Keep six focused MicroPhase PRs separate from this distribution.

No qualified binary release is included. Exact-image SD cold boot, recovery,
long-run reception and binary licensing materials remain tracked in
[release status](docs/release-status.md).
