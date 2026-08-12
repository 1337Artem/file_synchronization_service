import os
import time
from dataclasses import dataclass

from dotenv import dotenv_values
from loguru import logger

from yandex_disk import YandexDisk


@dataclass(frozen=True)
class Config:
    local_folder: str
    remote_folder: str
    yandex_token: str
    sync_interval: int
    log_file: str


class ConfigurationError(Exception):
    """Ошибка конфигурации приложения."""


def load_config(
    env_file: str = ".env",
) -> Config:
    values = dotenv_values(env_file)

    local_folder = values.get("LOCAL_FOLDER")
    remote_folder = values.get("REMOTE_FOLDER")
    yandex_token = values.get("YANDEX_TOKEN")
    sync_interval = values.get("SYNC_INTERVAL")
    log_file = values.get("LOG_FILE")

    required_values = {
        "LOCAL_FOLDER": local_folder,
        "REMOTE_FOLDER": remote_folder,
        "YANDEX_TOKEN": yandex_token,
        "SYNC_INTERVAL": sync_interval,
        "LOG_FILE": log_file,
    }

    missing_values = [
        name
        for name, value in required_values.items()
        if not value
    ]

    if missing_values:
        missing = ", ".join(missing_values)

        raise ConfigurationError(
            f"В .env отсутствуют параметры: {missing}"
        )

    try:
        interval = int(sync_interval)
    except ValueError as error:
        raise ConfigurationError(
            "SYNC_INTERVAL должен быть целым числом."
        ) from error

    if interval <= 0:
        raise ConfigurationError(
            "SYNC_INTERVAL должен быть больше нуля."
        )

    if not os.path.isdir(local_folder):
        raise ConfigurationError(
            (
                "Локальная папка не существует: "
                f"{local_folder}"
            )
        )

    return Config(
        local_folder=local_folder,
        remote_folder=remote_folder,
        yandex_token=yandex_token,
        sync_interval=interval,
        log_file=log_file,
    )


def configure_logger(
    log_file: str,
) -> None:
    logger.remove()

    logger.add(
        log_file,
        level="INFO",
        format=(
            "{time:YYYY-MM-DD HH:mm:ss} | "
            "{level} | {message}"
        ),
        encoding="utf-8",
        rotation="10 MB",
        retention="10 days",
    )

    logger.add(
        lambda message: print(message, end=""),
        level="INFO",
    )


def get_local_files(
    local_folder: str,
) -> dict[str, float]:
    files: dict[str, float] = {}

    for filename in os.listdir(local_folder):
        file_path = os.path.join(
            local_folder,
            filename,
        )

        if not os.path.isfile(file_path):
            continue

        try:
            files[filename] = os.path.getmtime(
                file_path,
            )
        except OSError as error:
            logger.error(
                f"Не удалось получить дату файла "
                f"{filename}: {error}"
            )

    return files


def get_local_file_path(
    local_folder: str,
    filename: str,
) -> str:
    return os.path.join(
        local_folder,
        filename,
    )


def delete_remote_file(
    cloud: YandexDisk,
    filename: str,
) -> None:
    try:
        cloud.delete(filename)
        logger.info(
            f"Файл удалён из облака: {filename}"
        )
    except Exception as error:
        logger.error(
            f"Ошибка удаления файла {filename}: {error}"
        )


def upload_new_file(
    cloud: YandexDisk,
    local_folder: str,
    filename: str,
) -> None:
    file_path = get_local_file_path(
        local_folder,
        filename,
    )

    try:
        cloud.load(file_path)
        logger.info(
            f"Новый файл загружен: {filename}"
        )
    except Exception as error:
        logger.error(
            f"Ошибка загрузки файла {filename}: {error}"
        )


def reload_changed_file(
    cloud: YandexDisk,
    local_folder: str,
    filename: str,
) -> None:
    file_path = get_local_file_path(
        local_folder,
        filename,
    )

    try:
        cloud.reload(file_path)
        logger.info(
            f"Изменённый файл обновлён: {filename}"
        )
    except Exception as error:
        logger.error(
            f"Ошибка обновления файла {filename}: {error}"
        )


def remove_deleted_files(
    cloud: YandexDisk,
    local_files: dict[str, float],
    remote_files: dict[str, float],
) -> None:
    for filename in remote_files:
        if filename in local_files:
            continue

        delete_remote_file(
            cloud,
            filename,
        )


def sync_local_file(
    cloud: YandexDisk,
    local_folder: str,
    filename: str,
    local_modified: float,
    remote_files: dict[str, float],
) -> None:
    remote_modified = remote_files.get(filename)

    if remote_modified is None:
        upload_new_file(
            cloud,
            local_folder,
            filename,
        )
        return

    if local_modified <= remote_modified:
        return

    reload_changed_file(
        cloud,
        local_folder,
        filename,
    )


def synchronize(
    cloud: YandexDisk,
    local_folder: str,
) -> None:
    try:
        remote_files = cloud.get_info()
        local_files = get_local_files(
            local_folder,
        )
    except Exception as error:
        logger.error(
            f"Не удалось получить информацию "
            f"о файлах: {error}"
        )
        return

    remove_deleted_files(
        cloud,
        local_files,
        remote_files,
    )

    for filename, modified in local_files.items():
        sync_local_file(
            cloud=cloud,
            local_folder=local_folder,
            filename=filename,
            local_modified=modified,
            remote_files=remote_files,
        )


def run(config: Config) -> None:
    configure_logger(config.log_file)

    logger.info(
        "Программа синхронизации запущена."
    )
    logger.info(
        f"Синхронизируемая папка: "
        f"{config.local_folder}"
    )
    logger.info(
        f"Облачная папка: "
        f"{config.remote_folder}"
    )

    try:
        cloud = YandexDisk(
            token=config.yandex_token,
            remote_folder=config.remote_folder,
        )
    except Exception as error:
        logger.error(
            f"Не удалось подключиться к Яндекс Диску: "
            f"{error}"
        )
        return

    while True:
        logger.info("Начало синхронизации.")

        synchronize(
            cloud=cloud,
            local_folder=config.local_folder,
        )

        logger.info("Синхронизация завершена.")

        time.sleep(
            config.sync_interval,
        )


def main() -> None:
    try:
        config = load_config()
        run(config)
    except ConfigurationError as error:
        print(f"Ошибка конфигурации: {error}")
    except KeyboardInterrupt:
        print("Программа остановлена пользователем.")
    except Exception as error:
        print(f"Критическая ошибка: {error}")


if __name__ == "__main__":
    main()