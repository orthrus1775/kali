#!/usr/bin/env bash
# Regenerates this host's SSH host keys so clones of this VM don't all share
# the same identity. Run once after cloning, before the clone is exposed to
# a network anyone else can reach.
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Run as root (sudo)." >&2
  exit 1
fi

echo "Removing existing SSH host keys"
rm -f /etc/ssh/ssh_host_*

echo "Generating new SSH host keys"
ssh-keygen -A

echo "Restarting ssh"
systemctl restart ssh

echo "Done. New host key fingerprints:"
for pub in /etc/ssh/ssh_host_*.pub; do
  ssh-keygen -lf "$pub"
done
