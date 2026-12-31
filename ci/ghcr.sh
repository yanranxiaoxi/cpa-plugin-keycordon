#!/bin/bash
set -euo pipefail
[[ $CI_PROJECT_PATH == XiaoXi/cpa-plugin-keycordon && $CI_COMMIT_REF_PROTECTED == true ]]
[[ $CI_COMMIT_TAG =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]
version=${CI_COMMIT_TAG#v}
repository=ghcr.io/yanranxiaoxi/cpa-plugin-keycordon
python3 - "$version" <<'PY'
from pathlib import Path
import os, sys
from ci.publish_github import packages
files = packages(os.environ['CI_PROJECT_ID'], 'keycordon', sys.argv[1])
Path('oci').mkdir(exist_ok=True)
for name, data in files.items():
    (Path('oci') / name).write_bytes(data)
PY
cd oci
sha256sum -c checksums.txt
export DOCKER_CONFIG=$(mktemp -d)
printf '%s' "$GITHUB_RELEASE_TOKEN" | oras login ghcr.io -u yanranxiaoxi --password-stdin
trap 'oras logout ghcr.io' EXIT
oras push "$repository:$version" --artifact-type application/vnd.keycordon.cpa.plugin.v1 \
  --annotation "org.opencontainers.image.source=https://github.com/yanranxiaoxi/cpa-plugin-keycordon" \
  --annotation "org.opencontainers.image.revision=$CI_COMMIT_SHA" \
  --annotation "org.opencontainers.image.version=$version" \
  --annotation 'org.opencontainers.image.licenses=Apache-2.0' \
  *.zip checksums.txt
oras resolve "$repository:$version"
