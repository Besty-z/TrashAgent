import asyncio
import signal

from .adapters.observability.logging import configure_logging
from .app import Application
from .config.settings import Settings


async def main() -> None:
    settings = Settings()
    configure_logging(settings.log_level)
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    for signal_number in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(signal_number, stop_event.set)
        except (NotImplementedError, RuntimeError):
            # Windows 的事件循环可能不支持 add_signal_handler，由 KeyboardInterrupt 兜底。
            pass

    application = Application(settings)
    try:
        await application.run(stop_event)
    finally:
        await application.stop()


def cli() -> None:
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    cli()
