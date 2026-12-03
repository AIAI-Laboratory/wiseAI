
def test_check_proxy_lists_models() -> None:
    request_path: str | None = None

    def handle_request(request: httpx.Request) -> httpx.Response:
        nonlocal request_path
        request_path = request.url.path
        return httpx.Response(200, json={"object": "list", "data": []})

    async def run() -> None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handle_request)
        ) as http_client:
            async with AsyncOpenAI(
                api_key="test-only",
                base_url="http://proxy.test/v1",
                http_client=http_client,
            ) as openai_client:
                await LiteLLMProxyClient(openai_client).check_proxy()

    asyncio.run(run())
    assert request_path == "/v1/models"
