import httpx

from app.config import Settings
from app.main import create_app


async def test_health_reports_the_database_reachable(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "database": "ok",
        "connections": [],
        "listeners": [],
        "master_channels": [],
    }


async def test_health_reports_an_unreachable_database(settings: Settings) -> None:
    unreachable = settings.model_copy(
        update={"database_url": "postgresql://app:app@127.0.0.1:1/app"}
    )
    app = create_app(unreachable)

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://app.test") as client:
            response = await client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unreachable"}
