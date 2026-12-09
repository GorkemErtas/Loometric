"""Automatic serving uses the same authenticated, bounded HTTP process boundary."""

import anyio
import httpx

from loometric.api.app import create_app


def test_automatic_route_auth_byte_limit_and_fixed_worker_mode(api_settings):
    app = create_app(api_settings)
    calls = []

    async def execute(body, api_version=1):
        calls.append((body, api_version))
        return {"promotion_decision": "NO_ML_PROMOTION"}

    app.state.predictions.execute = execute

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)),
            base_url="http://127.0.0.1",
        ) as client:
            path = "/api/v1/predictions/automatic"
            assert (await client.post(path, json={})).status_code == 401
            client.headers["Authorization"] = "Bearer " + api_settings.token.get_secret_value()
            assert (
                await client.post(
                    path, content=" " * 8193, headers={"Content-Type": "application/json"}
                )
            ).status_code == 413
            response = await client.post(path, json={})
            assert response.status_code == 200
            assert response.headers["cache-control"] == "no-store"
            assert calls == [("{}", "automatic")]

    anyio.run(run)
