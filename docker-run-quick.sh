#!/bin/bash
set -e

echo "Running quick sync in Docker..."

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

# Run quick sync script
# Exit code 1 means "new stories", so it must not trip set -e
EXIT_CODE=0
python3 quick_sync.py || EXIT_CODE=$?

# Check if new stories were added and rebuild website if needed
if [ $EXIT_CODE -eq 1 ]; then
    echo 'New stories added.'
    (cd website && hugo --minify)
    echo 'Website rebuilt successfully'
elif [ $EXIT_CODE -eq 0 ]; then
    echo 'No new stories, skipping website rebuild'
else
    echo "Error in quick sync (exit code: $EXIT_CODE)"
    exit $EXIT_CODE
fi
