"""Capture a normal successful Training Camp request into Windows DPAPI storage.

The user operates the dedicated Edge profile manually. The successful request's
allowlisted headers and Huawei browser cookies are encrypted and saved locally.
"""

from __future__ import annotations

import argparse
import asyncio

from playwright.async_api import async_playwright

from src.huawei_health_mcp.auth.browser_session import (
    TRAINING_CAMP_URL,
    capture_from_context,
    profile_path,
)
from src.huawei_health_mcp.auth.credential_store import CredentialStore

_PHASE = "initialization"


async def run(round_number: int) -> int:
    global _PHASE
    _PHASE = "prepare profile"
    profile = profile_path()
    profile.mkdir(parents=True, exist_ok=True)
    captured = None

    async with async_playwright() as playwright:
        _PHASE = "launch dedicated Chromium profile"
        context = await playwright.chromium.launch_persistent_context(
            user_data_dir=str(profile),
            headless=False,
            # This machine's bundled Chromium cannot start because its Windows
            # side-by-side runtime is unavailable. Use installed Edge with this
            # dedicated data directory, never the user's normal Edge profile.
            channel="msedge",
        )
        try:
            _PHASE = "wait for the user to open exercise records"
            print(f"第 {round_number} 轮。请在专用 Edge 窗口完成华为帐号验证并打开「运动记录」。")
            print("列表加载后回到此窗口按 Enter，登录凭据和 Cookie 将加密保存到本机。")
            capture_task = asyncio.create_task(
                capture_from_context(context, timeout_seconds=180, start_url=TRAINING_CAMP_URL)
            )
            try:
                await asyncio.to_thread(input)
                captured = await asyncio.wait_for(capture_task, timeout=3)
            except asyncio.TimeoutError:
                pass
            finally:
                capture_task.cancel()
                await asyncio.gather(capture_task, return_exceptions=True)
        finally:
            await context.close()

    if captured:
        _PHASE = "save encrypted credentials"
        CredentialStore().save(captured)
        print(f"已保存加密登录凭据和 {len(captured.browser_cookies)} 项华为浏览器 Cookie。")
        return 0
    print("本轮未通过：未观察到符合条件的目标请求；没有保存认证信息。")
    return 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--round", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    try:
        return asyncio.run(run(args.round))
    except Exception as exc:
        # Browser exceptions may include credential-bearing request details.
        print(f"浏览器登录在“{_PHASE}”阶段失败（{type(exc).__name__}）。")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
