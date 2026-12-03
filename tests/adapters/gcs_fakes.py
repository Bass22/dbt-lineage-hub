from typing import Any


class FakeError(Exception):
    def __init__(self, code: int | None) -> None:
        super().__init__("boom")
        self.code = code


class FakeBlob:
    def __init__(self, client: "FakeClient", bucket: str, name: str) -> None:
        self._client, self._bucket, self._name = client, bucket, name

    def download_as_bytes(self) -> bytes:
        self._client.requests.append((self._bucket, self._name))
        if isinstance(self._client.outcome, Exception):
            raise self._client.outcome
        return self._client.outcome

    def upload_from_string(self, data: bytes, content_type: str) -> None:
        if isinstance(self._client.outcome, Exception):
            raise self._client.outcome
        self._client.uploads.append((self._bucket, self._name, data, content_type))


class FakeClient:
    """Serves `outcome` on download; on upload, only raises it when it is an exception."""

    def __init__(self, outcome: bytes | Exception = b"") -> None:
        self.outcome = outcome
        self.requests: list[tuple[str, str]] = []
        self.uploads: list[tuple[str, str, bytes, str]] = []

    def bucket(self, name: str) -> Any:
        client = self

        class Bucket:
            def blob(self, obj: str) -> FakeBlob:
                return FakeBlob(client, name, obj)

        return Bucket()
