#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -eu
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
umask 077
if [[ "$(uname -s)-$(uname -m)" != Linux-x86_64 ]]; then echo "Start Portal Lab on your Steam Deck in Desktop Mode."; exit 1;fi
if [[ "$EUID" == 0 ]];then echo "Start as your normal SteamOS user.";exit 1;fi
if [[ ! -x /usr/bin/python3 ]];then echo "SteamOS Python 3 is missing.";exit 1;fi
exec /usr/bin/python3 -I -B PortalLab/main.py "$@"
