#!/bin/sh
# Build the local Docker image with Vivado 2023.2 used by the FPGA pipeline (issue #64).
# Run it by hand on the build machine (heymman), as a user that can run Docker:
#
#   scripts/vivado/build-image.sh ~/FPGAs_AdaptiveSoCs_Unified_2023.2_1013_2256_Lin64.bin
#
# Download the "Linux Self Extracting Web Installer" for 2023.2 from AMD first (it needs
# an AMD account). The script asks twice for input:
#   1. your AMD account e-mail and password, to create the download token;
#   2. the product and edition: choose "Vivado", then "Vivado ML Standard".
# It then installs Vivado with Zynq-7000 support only, inside the image.
#
# The token lives in a private temporary folder, reaches Docker only as a build secret
# and is deleted at the end. The image stays on this machine: never push it, the AMD
# EULA does not allow redistribution.
set -eu

VERSION=2023.2
IMAGE=${E200_VIVADO_IMAGE:-e200-vivado:$VERSION}
KEEP='Zynq-7000'                 # device families to install; everything else is off
MIN_FREE_GB=100

installer=${1:?usage: build-image.sh WEB_INSTALLER.bin}
here=$(cd -- "$(dirname -- "$0")" && pwd)
[ -f "$installer" ] || { echo "Installer not found: $installer" >&2; exit 1; }
case $(basename "$installer") in
    *_${VERSION}_*_Lin64.bin) ;;
    *) echo "Expected the $VERSION Linux web installer, got $(basename "$installer")" >&2; exit 1 ;;
esac
docker buildx version >/dev/null 2>&1 || { echo 'Docker with buildx (BuildKit) is required' >&2; exit 1; }
root=$(docker info -f '{{.DockerRootDir}}')
free=$(df -Pk "$root" 2>/dev/null | awk 'NR==2 {print int($4 / 1048576)}')
if [ -n "$free" ] && [ "$free" -lt "$MIN_FREE_GB" ]; then
    echo "Only ${free} GB free under $root; about ${MIN_FREE_GB} GB are needed" >&2; exit 1
fi

work=$(mktemp -d "${TMPDIR:-/tmp}/e200-vivado.XXXXXX")
OWNER="$(id -u):$(id -g)"
chmod 700 "$work"
trap 'rm -rf "$work"' EXIT INT TERM
mkdir -p "$work/installer" "$work/home/.Xilinx"

echo "== Extracting the web installer"
sh "$installer" --noexec --target "$work/installer" >/dev/null
[ -x "$work/installer/xsetup" ] || { echo 'xsetup not found in the installer' >&2; exit 1; }

echo "== Building the base image"
docker buildx build --load --target base -t e200-vivado-base:$VERSION "$here"

# xsetup is Java: it takes the home folder from /etc/passwd, not from $HOME, so it runs as root
# (whose home is in the image) and gives the files back to this user afterwards.
run_xsetup() {
    docker run --rm -it -e OWNER="$OWNER" -v "$work/installer:/installer:ro" -v "$work/home:/root" \
        e200-vivado-base:$VERSION sh -c '/installer/xsetup "$@"; rc=$?; chown -R "$OWNER" /root; exit $rc' \
        xsetup "$@"
}

echo "== 1/2 AMD login: enter your AMD account e-mail and password"
run_xsetup -b AuthTokenGen
[ -s "$work/home/.Xilinx/wi_authentication_key" ] || { echo 'No token was created' >&2; exit 1; }

echo "== 2/2 Install configuration: choose Vivado, then Vivado ML Standard"
run_xsetup -b ConfigGen
[ -s "$work/home/.Xilinx/install_config.txt" ] || { echo 'No install configuration was created' >&2; exit 1; }

# Keep only the wanted device families, install under /tools/Xilinx, no desktop extras.
python3 - "$work/home/.Xilinx/install_config.txt" "$work/install_config.txt" "$KEEP" <<'EOF'
import sys
src, dst, keep = sys.argv[1], sys.argv[2], set(sys.argv[3].split(','))
out, seen = [], set()
for line in open(src):
    key, sep, value = line.rstrip('\n').partition('=')
    if key == 'Modules':
        mods = [m.rsplit(':', 1) for m in value.split(',') if ':' in m]
        names = {n for n, _ in mods}
        missing = keep - names
        if missing:
            sys.exit(f'Not offered by this edition: {", ".join(sorted(missing))}. Offered: {", ".join(sorted(names))}')
        value = ','.join(f'{n}:{1 if n in keep else 0}' for n, _ in mods)
    elif key == 'Destination':
        value = '/tools/Xilinx'
    elif key in ('CreateProgramGroupShortcuts', 'CreateShortcutsForAllUsers', 'CreateDesktopShortcuts',
                 'CreateFileAssociation', 'InstallCableDrivers'):
        value = '0'
    elif key == 'EnableDiskUsageOptimization':
        value = '1'
    seen.add(key)
    out.append(f'{key}{sep}{value}')
if 'Modules' not in seen:
    sys.exit('No Modules line in the install configuration')
open(dst, 'w').write('\n'.join(out) + '\n')
print('Edition:', next((l.split('=', 1)[1] for l in out if l.startswith('Edition=')), '?'))
print('Modules:', next(l for l in out if l.startswith('Modules=')))
EOF
grep -q '^Edition=Vivado ML Standard' "$work/install_config.txt" \
    || { echo 'Choose the Vivado ML Standard edition (free for the 7z020)' >&2; exit 1; }

# Build context: Dockerfile, the extracted installer and the configuration.
cp "$here/Dockerfile" "$work/Dockerfile"
config_sha=$(cat "$here/Dockerfile" "$work/install_config.txt" | sha256sum | cut -c1-16)

echo "== Installing Vivado $VERSION in the image (downloads several GB; this takes a while)"
docker buildx build --load --target vivado \
    --secret id=xilinx_token,src="$work/home/.Xilinx/wi_authentication_key" \
    --label org.e200.vivado.version=$VERSION \
    --label org.e200.vivado.config-sha256="$config_sha" \
    -t "$IMAGE" "$work"

echo "== Check"
docker run --rm "$IMAGE" vivado -version | head -1
docker image ls "$IMAGE"
cat <<EOF

Done: $IMAGE (configuration $config_sha). The FPGA pipeline uses this image.
Keep it on this machine; do not push it to a registry.
EOF
