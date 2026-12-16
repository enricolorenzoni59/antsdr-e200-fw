#!/bin/sh
# Build the E200 FPGA bitstream from the sources pinned in configs/fpga.lock.json (issue #64).
# Usage: fpga-build.sh OUTPUT
# Needs git, curl, python3 and Docker with the local Vivado image (scripts/vivado/build-image.sh).
# Vivado runs in the container without network. OUTPUT receives system_top.bit, system_top.xsa,
# bitinfo.json, the timing and utilization reports, the build logs and SHA256SUMS.
# The bitstream contains MicroPhase files without a license: do not publish it.
set -eu
project_dir=$(cd -- "$(dirname -- "$0")/../.." && pwd)
lock=$project_dir/configs/fpga.lock.json
python3 "$project_dir/scripts/fpga/check-provenance.py" "$project_dir"
output=$(mkdir -p "$1" && cd "$1" && pwd)
jobs=${E200_FPGA_JOBS:-2}

get() { python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); exec("print(" + sys.argv[2] + ")")' "$lock" "$1"; }
image=$(get 'd["vivado"]["image"]')
version=$(get 'd["vivado"]["version"]')
hdl_repo=$(get 'd["hdl"]["repo"]')
hdl_commit=$(get 'd["hdl"]["commit"]')
project=$(get 'd["project"]')

docker image inspect "$image" >/dev/null 2>&1 || {
    echo "Docker image $image not found on this machine." >&2
    echo "Build it by hand once: scripts/vivado/build-image.sh WEB_INSTALLER.bin (see the script header)." >&2
    exit 1
}

work=$(mktemp -d "${TMPDIR:-/tmp}/e200-fpga.XXXXXX")
trap 'rm -rf "$work"' EXIT INT TERM

echo "== HDL $hdl_commit"
git init -q "$work/hdl"
git -C "$work/hdl" fetch -q --depth 1 "$hdl_repo" "$hdl_commit"
git -C "$work/hdl" checkout -q FETCH_HEAD
[ "$(git -C "$work/hdl" rev-parse HEAD)" = "$hdl_commit" ] || { echo 'HDL commit mismatch' >&2; exit 1; }
python3 "$project_dir/scripts/fpga/check-provenance.py" "$project_dir" --hdl-tree "$work/hdl"

i=0
for url in $(get '"\n".join(p["url"] for p in d["patches"])'); do
    want=$(get "d['patches'][$i]['sha256']")
    curl -sfL --retry 5 "$url" -o "$work/patch-$i.patch"
    got=$(sha256sum "$work/patch-$i.patch" | cut -d' ' -f1)
    [ "$got" = "$want" ] || { echo "Patch $url: SHA256 $got, expected $want" >&2; exit 1; }
    git -C "$work/hdl" apply --whitespace=nowarn "$work/patch-$i.patch"
    echo "== applied $(basename "$url")"
    i=$((i + 1))
done

# The E200 board project and the local experiments are part of the design
# (issue #78): apply them unconditionally after the lock patches.
for patch in "$project_dir"/patches/fpga/*.patch; do
    [ -f "$patch" ] || continue
    echo "== local $(basename "$patch")"
    git -C "$work/hdl" apply --whitespace=nowarn "$patch"
done

cat > "$work/reports.tcl" <<'EOF'
open_project [lindex $argv 0]
open_run impl_1
report_timing_summary -max_paths 20 -file [lindex $argv 1]/timing_summary.rpt
report_utilization -file [lindex $argv 1]/utilization.rpt
report_clock_interaction -file [lindex $argv 1]/clock_interaction.rpt
report_cdc -file [lindex $argv 1]/cdc.rpt
EOF

echo "== Vivado $version build of projects/$project (no network, $jobs jobs)"
start=$(date +%s)
# Vivado 2023.2 can abort during device enumeration unless the container's
# system libudev is loaded before Vivado's bundled libraries.
docker run --rm --network none --user "$(id -u):$(id -g)" -e HOME=/tmp \
    -e LD_PRELOAD=/lib/x86_64-linux-gnu/libudev.so.1 \
    -e ADI_MAX_OOC_JOBS="$jobs" \
    -v "$work:/work" -w "/work/hdl/projects/$project" "$image" \
    sh -c 'make > /work/make.log 2>&1; echo $? > /work/rc' || true
elapsed=$(( $(date +%s) - start ))
echo "make exit status $(cat "$work/rc" 2>/dev/null || echo '?') after ${elapsed} s"
pdir=$work/hdl/projects/$project
cp "$work/make.log" "$output/make.log"
for f in "$pdir"/*.log; do [ -f "$f" ] && cp "$f" "$output/"; done
bit=$(find "$pdir" -path '*impl_1/system_top.bit' | head -1)
xsa=$(find "$pdir" -name 'system_top.xsa' | head -1)
if [ -z "$bit" ]; then
    echo "No bitstream after ${elapsed} s; last lines of make.log:" >&2
    tail -40 "$output/make.log" >&2
    exit 1
fi
cp "$bit" "$output/system_top.bit"
[ -n "$xsa" ] && cp "$xsa" "$output/system_top.xsa"

echo "== Reports"
docker run --rm --network none --user "$(id -u):$(id -g)" -e HOME=/tmp \
    -e LD_PRELOAD=/lib/x86_64-linux-gnu/libudev.so.1 \
    -v "$work:/work" -v "$output:/out" "$image" \
    vivado -mode batch -nojournal -nolog -source /work/reports.tcl \
    -tclargs "/work/hdl/projects/$project/$project.xpr" /out > "$output/reports.log" 2>&1 \
    || echo 'Report generation failed; see reports.log' >&2

python3 "$project_dir/scripts/fpga/bitinfo.py" "$output/system_top.bit" > "$output/bitinfo.json"
(cd "$output" && if [ -f system_top.xsa ]; then sha256sum system_top.bit system_top.xsa; else sha256sum system_top.bit; fi > SHA256SUMS)
expected=$(get 'd.get("expected", {}).get("official_payload_sha256", "")')
payload=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["payload_sha256"])' "$output/bitinfo.json")
python3 - "$output" "$elapsed" "$payload" "$expected" "$hdl_commit" "$version" <<'EOF'
import json, sys
out, elapsed, payload, expected, hdl, version = sys.argv[1:]
timing = open(out + '/timing_summary.rpt').read() if __import__('os').path.exists(out + '/timing_summary.rpt') else ''
met = 'All user specified timing constraints are met.' in timing
summary = {'elapsed_s': int(elapsed), 'vivado': version, 'hdl_commit': hdl, 'payload_sha256': payload,
           'reproduces_v039': (payload == expected) if expected else None,
           'timing_met': met if timing else None}
json.dump(summary, open(out + '/summary.json', 'w'), indent=1)
print(json.dumps(summary, indent=1))
EOF
echo "Output: $output"
