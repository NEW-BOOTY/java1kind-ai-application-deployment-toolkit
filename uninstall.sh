#!/usr/bin/env bash
# Copyright © Devin B. Royal. All Rights Reserved.
DATA_DIR="${HOME}/.java1kind/adt"
read -r -p "Remove all AI Application Deployment Toolkit data and virtual environment? [y/N] " confirm
if [[ "$confirm" =~ ^[Yy]$ ]]; then
  ./stop.sh 2>/dev/null || true
  rm -rf "$DATA_DIR"
  echo "AI Application Deployment Toolkit uninstalled."
fi
# Copyright © Devin B. Royal. All Rights Reserved.
