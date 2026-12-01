import logging
import os

from selenium import webdriver
from selenium.webdriver.remote.webdriver import WebDriver

logger = logging.getLogger(__name__)


def create_webdriver(*, headless: bool = False) -> WebDriver:
    options = webdriver.ChromeOptions()
    options.add_argument("--window-size=1280,900")

    if headless:
        options.add_argument("--headless")

    remote_url = os.getenv("SELENIUM_REMOTE_URL", "").strip()

    if remote_url:
        logger.info("WebDriver mode: remote")

        return webdriver.Remote(
            command_executor=remote_url,
            options=options,
        )

    logger.info("WebDriver mode: local")

    return webdriver.Chrome(options=options)