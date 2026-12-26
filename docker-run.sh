#!/bin/bash
set -e

echo "Running sync in Docker..."

# Configure git for automated commits
git config user.name 'Victoria Shayner'
git config user.email 'victoria.shayner@gmail.com'

# Set up git remote with token for pushing
# (the trap removes the token again however this script exits)
trap 'git remote set-url origin https://github.com/niobedev/grometsparser.git' EXIT
git remote set-url origin https://${GITHUB_TOKEN}@github.com/niobedev/grometsparser.git

# Fetch latest changes
git fetch
git pull

# Run full sync script
python3 sync.py
