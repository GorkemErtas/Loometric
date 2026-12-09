"""Opt-in container entrypoint; one worker, graceful signals and no automatic training."""

import sys


def main() -> int:
    from loometric.runtime.gateway import create_gateway

    try:
        gateway = create_gateway()
    except (ValueError, OSError):
        print("Portfolio startup configuration/artifact verification failed.", file=sys.stderr)
        return 2
    import uvicorn
    from starlette.middleware.gzip import GZipMiddleware

    uvicorn.run(
        GZipMiddleware(gateway, minimum_size=1024, compresslevel=6),
        host="0.0.0.0",
        port=gateway.settings.port,
        workers=1,
        reload=False,
        proxy_headers=False,
        access_log=False,
        server_header=False,
        limit_concurrency=32,
        backlog=32,
        timeout_keep_alive=3,
        timeout_graceful_shutdown=20,
        h11_max_incomplete_event_size=16384,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
