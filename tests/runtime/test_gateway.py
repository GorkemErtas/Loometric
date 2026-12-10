"""Public-demo boundaries preserve the existing loopback/Bearer API internally."""

import json
from contextlib import asynccontextmanager
from secrets import token_urlsafe

import httpx
import pytest
from pydantic import SecretStr

from loometric.api.app import create_app
from loometric.api.settings import Settings
from loometric.runtime import gateway as g


@pytest.fixture
def anyio_backend():
    return "asyncio"


@asynccontextmanager
async def client_for(gateway):
    async with gateway.app.router.lifespan_context(gateway.app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=gateway, client=("203.0.113.1", 1234)),
            base_url="https://demo.example",
        ) as client:
            yield client


@pytest.fixture
def gateway(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text('<html lang="tr-TR"><head></head><body></body></html>')
    (tmp_path / "assets/app.js").write_text("console.log('public')")
    settings = Settings(token=SecretStr(token_urlsafe(32)), public_origin="https://demo.example")
    return g.PortfolioGateway(create_app(settings), settings, tmp_path)


@pytest.mark.anyio
async def test_no_browser_secret_and_healthcheck_host_is_path_scoped(gateway):
    async with client_for(gateway) as client:
        page = await client.get("/")
        assert page.status_code == 200 and 'lang="tr-TR"' in page.text
        assert 'name="loometric-demo" content="public"' in page.text
        assert gateway.settings.token.get_secret_value() not in page.text
        assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
        for path in ("/healthz", "/api/v1/capabilities", "/assets/app.js"):
            response = await client.get(path)
            assert response.status_code == 200
            assert "access-control-allow-origin" not in response.headers
            assert gateway.settings.token.get_secret_value() not in response.text
        assert (
            await client.get("/healthz", headers={"Host": "healthcheck.railway.app"})
        ).status_code == 200
        for path in ("/", "/api/v1/capabilities", "/assets/app.js"):
            assert (
                await client.get(path, headers={"Host": "healthcheck.railway.app"})
            ).status_code == 403
        for path in (
            "/.env",
            "/data/processed/experimental_ml/v1/metadata.json",
            "/src/x.py",
            "/api/unknown",
            "/assets/missing.js",
            "/assets/../index.html",
        ):
            assert (await client.get(path)).status_code == 404


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://evil.example"},
        {"Origin": "http://demo.example"},
        {"Host": "evil.example", "X-Forwarded-Host": "demo.example"},
        {"Sec-Fetch-Site": "cross-site"},
        [("Origin", "https://demo.example"), ("Origin", "https://demo.example")],
        [("Host", "demo.example"), ("Host", "demo.example")],
        [("Sec-Fetch-Site", "same-origin"), ("Sec-Fetch-Site", "cross-site")],
    ],
)
@pytest.mark.anyio
async def test_cross_origin_and_spoofed_headers_cannot_reach_api(gateway, headers):
    async with client_for(gateway) as client:
        assert (await client.get("/api/v1/capabilities", headers=headers)).status_code == 403


@pytest.mark.parametrize("site", ["same-site", "cross-site"])
@pytest.mark.parametrize("method", ["GET", "HEAD"])
@pytest.mark.anyio
async def test_top_level_navigation_can_open_the_public_document(gateway, site, method):
    async with client_for(gateway) as client:
        response = await client.request(
            method,
            "/",
            headers={
                "Sec-Fetch-Site": site,
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-Dest": "document",
                "Referer": "https://gorkemertas.com/",
            },
        )
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
        assert "access-control-allow-origin" not in response.headers
        assert gateway.settings.token.get_secret_value() not in response.text
        if method == "GET":
            assert 'name="loometric-demo" content="public"' in response.text


@pytest.mark.parametrize("site", ["same-site", "cross-site"])
@pytest.mark.parametrize("method", ["GET", "HEAD", "POST", "DELETE"])
@pytest.mark.parametrize("path", ["/api", "/api/v1/capabilities", "/api/v1/predictions/automatic"])
@pytest.mark.anyio
async def test_document_navigation_metadata_never_authorizes_api(gateway, site, method, path):
    async with client_for(gateway) as client:
        response = await client.request(
            method,
            path,
            headers={
                "Sec-Fetch-Site": site,
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-Dest": "document",
            },
        )
        assert response.status_code == 403
        if method == "HEAD":
            assert not response.content
        else:
            assert response.json()["error"]["code"] == "ORIGIN_REJECTED"
        assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize(
    "method,path,extra_headers",
    [
        ("GET", "/", {"Sec-Fetch-Mode": "cors"}),
        ("GET", "/", {"Sec-Fetch-Mode": "no-cors"}),
        ("GET", "/", {"Sec-Fetch-Dest": "iframe"}),
        ("GET", "/", {"Sec-Fetch-Dest": "image"}),
        ("GET", "/assets/app.js", {}),
        ("POST", "/", {}),
        ("DELETE", "/", {}),
        ("GET", "/", {"Origin": "https://gorkemertas.com"}),
        ("GET", "/", {"Origin": "null"}),
        ("GET", "/", {"Host": "evil.example"}),
    ],
)
@pytest.mark.anyio
async def test_public_navigation_exception_is_narrow(gateway, method, path, extra_headers):
    headers = {
        "Sec-Fetch-Site": "cross-site",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Dest": "document",
        **extra_headers,
    }
    async with client_for(gateway) as client:
        assert (await client.request(method, path, headers=headers)).status_code == 403


@pytest.mark.parametrize("header", ["Origin", "Sec-Fetch-Site", "Sec-Fetch-Mode", "Sec-Fetch-Dest"])
@pytest.mark.anyio
async def test_duplicate_navigation_headers_fail_closed(gateway, header):
    headers = [
        ("Sec-Fetch-Site", "cross-site"),
        ("Sec-Fetch-Mode", "navigate"),
        ("Sec-Fetch-Dest", "document"),
        ("Origin", "https://demo.example"),
    ]
    value = next(value for key, value in headers if key == header)
    headers.append((header, value))
    async with client_for(gateway) as client:
        assert (await client.get("/", headers=headers)).status_code == 403


@pytest.mark.anyio
async def test_rate_budget_is_global_and_secrets_do_not_bypass_it(gateway):
    gateway.reads = g.Bucket(2)
    async with client_for(gateway) as client:
        for address in ("1.1.1.1", "2.2.2.2"):
            assert (
                await client.get(
                    "/api/v1/capabilities",
                    headers={
                        "X-Forwarded-For": address,
                        "Authorization": "Bearer attacker",
                    },
                )
            ).status_code == 200
        exhausted = await client.get(
            "/api/v1/capabilities",
            headers={
                "Authorization": "Bearer " + gateway.settings.token.get_secret_value(),
            },
        )
        assert exhausted.status_code == 429
        assert exhausted.json()["error"]["code"] == "DEMO_RATE_LIMITED"
        assert 1 <= int(exhausted.headers["retry-after"]) <= 30
        assert (await client.get("/healthz")).status_code == 200


@pytest.mark.anyio
async def test_write_prediction_and_body_budgets_are_independent(gateway):
    gateway.predictions = g.Bucket(1)
    async with client_for(gateway) as client:
        path = "/api/v1/predictions/synthetic/v3"
        assert (await client.post(path, json={})).status_code == 422
        assert (await client.post(path, json={})).status_code == 429
        assert (await client.get("/api/v1/capabilities")).status_code == 200
        assert (
            await client.post("/api/v1/planning/capacity", content=" " * 262145)
        ).status_code == 413
        assert (
            await client.post(
                "/api/v1/planning/capacity",
                content=json.dumps({}),
                headers={
                    "Content-Type": "text/plain",
                },
            )
        ).status_code == 415


def test_token_bucket_refills_without_timers_or_unbounded_client_storage():
    bucket = g.Bucket(2)
    assert bucket.retry_after(100) == bucket.retry_after(100) == 0
    assert bucket.retry_after(100) == 30
    assert bucket.retry_after(130) == 0
    assert bucket.retry_after(130) == 30
    assert bucket.retry_after(1000) == 0


def test_startup_requires_verified_inventory_and_canonical_origin(monkeypatch, tmp_path):
    monkeypatch.setenv("LOOMETRIC_PUBLIC_ORIGIN", "https://demo.example")
    monkeypatch.setattr(g, "verify_inventory", lambda root: (_ for _ in ()).throw(ValueError()))
    with pytest.raises(ValueError):
        g.create_gateway(tmp_path)
    monkeypatch.setattr(g, "verify_inventory", lambda root: None)
    monkeypatch.delenv("LOOMETRIC_PUBLIC_ORIGIN")
    with pytest.raises(ValueError):
        g.create_gateway(tmp_path)
    monkeypatch.setenv("LOOMETRIC_PUBLIC_ORIGIN", "https://demo.example/")
    with pytest.raises(ValueError):
        g.create_gateway(tmp_path)


@pytest.mark.parametrize("value", ["0", "241", "oops"])
def test_rate_configuration_fails_closed(monkeypatch, value):
    monkeypatch.setenv("LOOMETRIC_DEMO_READS_PER_MINUTE", value)
    with pytest.raises(ValueError):
        g.configured_rate("LOOMETRIC_DEMO_READS_PER_MINUTE", 120, 240)
