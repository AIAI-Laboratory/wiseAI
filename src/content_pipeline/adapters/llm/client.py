    async def check_proxy(self) -> None:
        await self._client.models.list()
