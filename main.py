import sys


from loguru import logger


from pypr3.core import App


@logger.catch
def main() -> None:
    app = App()
    app.run()
    sys.exit(0)


if __name__ == "__main__":
    main()

    input("Press Enter to exit...")
    sys.exit(1)
