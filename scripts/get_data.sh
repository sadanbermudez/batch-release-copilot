#!/usr/bin/env bash
set -euo pipefail
mkdir -p data/raw/shootout
curl -sSL -o data/raw/shootout/nir_shootout_2002.mat http://eigenvector.com/data/tablets/nir_shootout_2002.mat
