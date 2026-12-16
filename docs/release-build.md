# Build the selected public candidate

Status: native-libiio-1 migration; full ARM build and hardware qualification pending. The public workflow
creates a new artifact; the historical laboratory image is not a substitute.

Host regression checks run on standard GitHub-hosted runners. The manual
candidate build (`candidate-build.yml`) runs by default on a GitHub-hosted
`ubuntu-24.04` runner: a full build took about 67 minutes with 14.8 GiB peak
disk growth and produced the same SD image as the self-hosted runner. It can
still select the self-hosted Linux x86-64 runner labeled `e200-build` (Docker,
at least 8 GiB RAM and 70 GiB free disk). No full build runs automatically on
pushes.
`.github/workflows/hosted-build-probe.yml` measures whether a standard
GitHub-hosted runner is enough instead: CPU, RAM, free disk after removing
preinstalled tools, per-stage build time and peak disk use. It uploads only
logs and measurements, never firmware binaries.

Building the five builder images reinstalls every package from the dated
Ubuntu snapshot, which can take hours from GitHub-hosted runners.
`.github/workflows/builder-images.yml` publishes them to GHCR, tagged with the
Git tree hash of `containers/`. Set `E200_BUILDER_REGISTRY=ghcr.io/<owner>` to
pull those instead of building them (after `docker login ghcr.io` if the
packages are private). The pulled digests are recorded in
`evidence/builder-images.txt`. Without the variable, the images are built
locally as before.

Run `./build.sh` on Linux x86-64. It detects Docker access, uses two jobs by
default, preserves a build log and verifies the packaged checksums.
The default output is
`build/image.raw`, copied from the verified package, with `build/image.raw.sha256`.
Set `E200_RELEASE_WORK` to an absolute, new work directory to isolate a build.
No prior laboratory artifact, proprietary tool installation or SSH access is
required. The pinned ADI HDL source is fetched and checked against
`configs/fpga.lock.json`; no downloaded boot binaries are in Git. The release
package stage needs the project FPGA bitstream at `work/own-fpga/system_top.bit`
(build it with `scripts/fpga/fpga-build.sh` using a Vivado image, or take
`e200-system_top.bit` from a release bundle and pass `E200_FPGA_BIT=/path`).
The release-draft workflow downloads the pinned `e200-system_top.bit` release
asset recorded under `bitstream` in `configs/fpga.lock.json` and verifies its
SHA256 before building.

The stages are also individually available:

```sh
E200_DOCKER_SUDO=1 bash scripts/build/release.sh images
E200_DOCKER_SUDO=1 bash scripts/build/release.sh fetch
E200_DOCKER_SUDO=1 bash scripts/build/release.sh kernel
E200_DOCKER_SUDO=1 bash scripts/build/release.sh userspace
E200_DOCKER_SUDO=1 bash scripts/build/release.sh iiod
E200_DOCKER_SUDO=1 bash scripts/build/release.sh test
E200_DOCKER_SUDO=1 bash scripts/build/release.sh package
```

Run stages in order. Userspace preparation and packaging deliberately refuse
existing outputs. Resume a failed stage only after checking its log; use a new
work directory for an independent rebuild. Source revision mismatches never
trigger an automatic reset of an existing checkout.

The kernel source combines the pinned ADI commit, individually hashed stable
updates, reviewed conflict resolutions, E200 board patches and cached RX.
The baseline Buildroot stage supplies the SDK14 radio stack; the separate Bash
stage builds Buildroot 2026.11 userspace. Both use the recipes under
`profiles/native-iio/recipes`: native libiio/iiod 1.1.0 from upstream `main`
`019b292e` with the E200 iiod patches, and the pinned upstream libad9361 port
to the v1 API. The historical v0 RX patch is no longer selected. The
known v0-only Buildroot Python patch is removed after verifying its identity;
unknown or modified package patches stop preparation.

The final CPIO contains the patched iiod and native libraries in `/usr`, with
no private library directory, v0 ABI shim or retained 0.26 daemon. The Buildroot
outputs and final CPIO are checked for legacy files, broken required symlinks
and ELF dependencies on `libiio.so.0`. A fresh hash manifest is mandatory for
packaging; no historical mixed-runtime hashes qualify the new image.
See [migration and validation status](libiio-migration.md).

Kernel compilation, the userspace build after source download, candidate iiod
compilation, native checks and final packaging run with Docker networking off.
Source preparation and initial dependency fetches require Internet access.
Docker image IDs, source fingerprints and output hashes identify the result.
Pinned source and package versions alone do not prove byte reproducibility;
a separate clean replay must verify that property for each release.

## Outputs

The default command publishes `build/image.raw` in the repository root after
checking package hashes. It does not write any block device; see the README
for the separate `dd` command. Intermediate paths below are under `work/release/`.

- `package/sd/e200-sd.img`: complete 129 MiB microSD image.
- `package/sd/SHA256SUMS` and `manifest.json`: structural checks and identities.
- `package/build-manifest.json`: source fingerprints and component locks.
- `package/rootfs/`: consolidated native-v1 CPIO and overlay/ABI-check manifest.
- `bash/edge-userspace-output/legal-info/`: Buildroot licensing collection.
- `evidence/`: container identities; capture command logs when invoking the build.

The shared historical packager also creates QSPI payload files. They are
experimental byproducts, outside this release scope; do not flash them.

`BOOT.bin` is the U-Boot SPL built by the `uboot` stage; it and `u-boot.img`
must match the SHA256 in `configs/u-boot.lock.json`. Images before this change
used MicroPhase's official v0.39 BOOT.BIN; that vendor input is no longer used.
The public build's hash checks do not make it the same hardware-qualified image.

## Distribution

No binary upload is automatic. Before distributing images, complete exact-image
qualification and collect corresponding component sources, patches, build
configuration and license notices. Buildroot legal-info does not include all
external kernel/boot/FPGA inputs. See [licensing](licensing.md).

To collect the corresponding software sources after a successful build, use
`E200_DOCKER_SUDO=1 bash scripts/build/release.sh sources` from a clean Git
checkout and the same `E200_RELEASE_WORK`. This is an explicit distribution
preparation step, separate from SD generation. It verifies and includes Arm's
297 MiB corresponding-source archive; allow additional disk space for sources.
See [licensing](licensing.md) for the HDL audit and good-faith license statement.
