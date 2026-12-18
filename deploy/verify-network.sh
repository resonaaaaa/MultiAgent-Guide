#!/usr/bin/env bash
set -euo pipefail
echo "host=$(hostname)"
ip -br -4 addr
ip route get "${COORDINATOR_HOST:-192.168.56.10}"
systemctl is-active ssh
python3 --version
