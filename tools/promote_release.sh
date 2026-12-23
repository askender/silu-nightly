#!/bin/sh
# Promote CI-built binaries, never an untested local compiler build.
# Usage: tools/promote_release.sh v1.16.1 <release-run-id>
set -eu
TAG=${1:?tag required}
RUN_ID=${2:?successful release run id required}
DEST=$(mktemp -d)
trap 'rm -rf "$DEST"' EXIT

actual=$(gh run view "$RUN_ID" --repo askender/silu-nightly \
    --json name,status,conclusion,headBranch \
    --jq '[.name,.status,.conclusion,.headBranch]|join(" ")')
[ "$actual" = "release completed success $TAG" ] || {
    echo "not a successful release run for $TAG: $actual"
    exit 1
}

# And the run must be the one that built the commit the tag points at
# NOW. The check above matches the tag's NAME - it is the run's branch:
# a tag moved after a green run would publish the old commit's binaries
# under the new name (2026-12-24).
run_sha=$(gh run view "$RUN_ID" --repo askender/silu-nightly \
    --json headSha --jq .headSha)
tag_sha=$(git rev-parse --verify --quiet "$TAG^{commit}") || {
    echo "tag $TAG is not in this repository"
    exit 1
}
[ "$run_sha" = "$tag_sha" ] || {
    echo "run $RUN_ID built $run_sha, but tag $TAG points at $tag_sha"
    exit 1
}

gh run download "$RUN_ID" --repo askender/silu-nightly --dir "$DEST"
set -- "$DEST"/*/*.tar.gz "$DEST"/*/*.tar.gz.sha256
[ "$#" -eq 8 ] || { echo "expected four archives and four checksums"; exit 1; }
for checksum in "$DEST"/*/*.tar.gz.sha256; do
    archive=${checksum%.sha256}
    expected=$(cut -d' ' -f1 < "$checksum")
    actual=$(shasum -a 256 "$archive" | cut -d' ' -f1)
    [ "$expected" = "$actual" ] || { echo "checksum failed: $archive"; exit 1; }
done

gh release create "$TAG" "$@" --repo askender/silu-lang \
    --title "Silu $TAG" \
    --notes "Self-hosted native compiler for macOS and Linux. Keep siluc and siluc1 together; clang is required. Language subset, semantics and prover scope: https://silu.askender.xyz/"
