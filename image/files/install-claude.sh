#!/bin/sh
# Installs Claude Code from Anthropic's own signed package source. The shared image leaves it out,
# so each robot fetches it once, on its first start. If Wi-Fi or the clock isn't ready yet this
# fails, and the service tries again 20 seconds later.
set -e
[ -x /usr/bin/claude ] && exit 0
export DEBIAN_FRONTEND=noninteractive
LIST=/etc/apt/sources.list.d/claude-code.list
TESTED=2.1.352-1    # the version this image was tested with
get() {
  apt-get -q -y -o DPkg::Lock::Timeout=300 -o Acquire::Retries=3 -o APT::Get::List-Cleanup=0 \
    -o Dir::Etc::SourceList="$LIST" -o Dir::Etc::SourceParts=/dev/null "$@"
}
get update
get install --no-install-recommends claude-code="$TESTED" || get install --no-install-recommends claude-code
