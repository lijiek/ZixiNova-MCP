#!/bin/sh
# Captures the URL the MCP server hands to webbrowser.open (so the driver can
# complete the consent machine-side) and simulates the browser navigation by
# GETting it. The response body is discarded (never stored).
printf '%s\n' "$1" >> "${ZX_BROWSER_CAPTURE:?}"
curl -s -m 10 "$1" -o /dev/null
