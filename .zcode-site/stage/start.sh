#!/bin/bash
# Start script for ZCode Sites deployment
# Serves static HTML on port 3000

cd "$(dirname "$0")"

# Use Python's built-in HTTP server
exec python3 -m http.server 3000 --bind 0.0.0.0