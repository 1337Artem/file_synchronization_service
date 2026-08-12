from datetime import datetime
from os import PathLike
from typing import BinaryIO

import requests


class YandexDiskError(Exception):
    """Ошибка взаимодействия с Яндекс Диском."""


class YandexDisk:
    base_url = (
        "https://cloud-api.yandex.net/v1/disk"
    )

    def __init__(
        self,
        token: str,
        remote_folder: str,
        timeout: int = 30,
    ) -> None:
        self.remote_folder = remote_folder.strip("/")
        self.timeout = timeout

        self.headers = {
            "Authorization": f"OAuth {token}",
        }

        self._check_remote_folder()

    def _check_response(
        self,
        response: requests.Response,
    ) -> None:
        try:
            response.raise_for_status()
        except requests.HTTPError as error:
            try:
                details = response.json()
            except ValueError:
                details = response.text

            raise YandexDiskError(
                f"Ошибка Яндекс Диска: {details}"
            ) from error

    def _check_remote_folder(self) -> None:
        response = requests.get(
            f"{self.base_url}/resources",
            headers=self.headers,
            params={
                "path": self.remote_folder,
            },
            timeout=self.timeout,
        )

        self._check_response(response)

    def _remote_file_path(
        self,
        filename: str,
    ) -> str:
        return (
            f"{self.remote_folder}/{filename}"
        )

    @staticmethod
    def _parse_modified_date(
        value: str,
    ) -> float:
        normalized_value = value.replace(
            "Z",
            "+00:00",
        )

        modified_date = datetime.fromisoformat(
            normalized_value,
        )

        return modified_date.timestamp()

    def get_info(self) -> dict[str, float]:
        response = requests.get(
            f"{self.base_url}/resources",
            headers=self.headers,
            params={
                "path": self.remote_folder,
                "limit": 1000,
            },
            timeout=self.timeout,
        )

        self._check_response(response)

        data = response.json()
        items = data.get("_embedded", {}).get(
            "items",
            [],
        )

        result: dict[str, float] = {}

        for item in items:
            if item.get("type") != "file":
                continue

            name = item.get("name")
            modified = item.get("modified")

            if not name or not modified:
                continue

            result[name] = self._parse_modified_date(
                modified,
            )

        return result

    def _get_upload_url(
        self,
        filename: str,
        overwrite: bool,
    ) -> str:
        response = requests.get(
            f"{self.base_url}/resources/upload",
            headers=self.headers,
            params={
                "path": self._remote_file_path(filename),
                "overwrite": str(overwrite).lower(),
            },
            timeout=self.timeout,
        )

        self._check_response(response)

        upload_url = response.json().get("href")

        if not upload_url:
            raise YandexDiskError(
                "Яндекс Диск не вернул URL загрузки."
            )

        return upload_url

    def _upload(
        self,
        path: str | PathLike[str],
        overwrite: bool,
    ) -> None:
        filename = str(path).replace("\\", "/").split("/")[-1]

        upload_url = self._get_upload_url(
            filename=filename,
            overwrite=overwrite,
        )

        with open(path, "rb") as file:
            response = requests.put(
                upload_url,
                data=file,
                timeout=self.timeout,
            )

        self._check_response(response)

    def load(
        self,
        path: str | PathLike[str],
    ) -> None:
        self._upload(
            path=path,
            overwrite=False,
        )

    def reload(
        self,
        path: str | PathLike[str],
    ) -> None:
        self._upload(
            path=path,
            overwrite=True,
        )

    def delete(
        self,
        filename: str,
    ) -> None:
        response = requests.delete(
            f"{self.base_url}/resources",
            headers=self.headers,
            params={
                "path": self._remote_file_path(filename),
                "permanently": "true",
            },
            timeout=self.timeout,
        )

        self._check_response(response)