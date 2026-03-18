"""Browser-based login service for automatic cookie acquisition."""

import asyncio
import logging
from typing import Optional, Dict
from playwright.async_api import async_playwright, Browser, BrowserContext, Page

logger = logging.getLogger(__name__)

_LOGIN_URL = "https://www.douyin.com/"
_LOGIN_TIMEOUT = 300000  # 5 minutes


async def launch_browser_login() -> Optional[Dict[str, str]]:
    """Launch browser for user login and extract cookie.

    Returns:
        {"cookie": "...", "phone": "...", "success": True} or error dict
    """
    browser: Optional[Browser] = None
    context: Optional[BrowserContext] = None

    try:
        playwright = await async_playwright().start()
        browser = await playwright.chromium.launch(headless=False)
        context = await browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )

        page = await context.new_page()
        await page.goto(_LOGIN_URL)

        logger.info("[BrowserLogin] Browser opened, waiting for user login...")

        # Wait for login completion (check for user info or specific cookie)
        login_success = False
        for _ in range(60):  # Check every 5s for 5 minutes
            await asyncio.sleep(5)
            cookies = await context.cookies()
            cookie_dict = {c["name"]: c["value"] for c in cookies}

            # Check if essential cookies exist (indicates login success)
            if "s_v_web_id" in cookie_dict and "ttwid" in cookie_dict:
                login_success = True
                break

        if not login_success:
            return {"success": False, "error": "登录超时，请在5分钟内完成登录"}

        # Extract full cookie string
        cookies = await context.cookies()
        cookie_str = "; ".join([f"{c['name']}={c['value']}" for c in cookies])

        logger.info(f"[BrowserLogin] Login successful, cookie length: {len(cookie_str)}")

        return {
            "success": True,
            "cookie": cookie_str,
            "phone": "",  # Can't auto-detect phone, user needs to input
        }

    except Exception as e:
        logger.error(f"[BrowserLogin] Failed: {e}")
        return {"success": False, "error": str(e)}

    finally:
        if context:
            await context.close()
        if browser:
            await browser.close()
