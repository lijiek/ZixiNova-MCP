"""Entry point: `zixinova-mcp` (stdio) / `zixinova-mcp --http` (streamable http).

Mode flags: --public (anonymous read-only whitelist), --oauth (OAuth 2.1 +
PKCE account tools; composable with --public and --http).
"""

from .server import main

if __name__ == "__main__":
    main()
