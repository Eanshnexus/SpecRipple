"""Automated Playwright live walkthrough video generator (MP4 <= 5 minutes)."""

from __future__ import annotations

import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import imageio_ffmpeg
import uvicorn
from playwright.sync_api import sync_playwright

from specripple.api.app import app


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    sub_dir = root / "submission"
    tmp_vid = sub_dir / "_tmp_video"
    if tmp_vid.exists():
        shutil.rmtree(tmp_vid)
    tmp_vid.mkdir(parents=True, exist_ok=True)

    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.1)
        assert server.started, "Server failed to start"

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 1280, "height": 720},
                record_video_dir=str(tmp_vid),
                record_video_size={"width": 1280, "height": 720},
            )
            page = context.new_page()

            page.goto(url, wait_until="networkidle")
            page.wait_for_selector("text=Commitment Compliance Matrix", timeout=15000)
            page.wait_for_timeout(2500)

            page.locator("button:has-text('Verify')").first.click()
            page.wait_for_selector("text=Source Evidence Inspector", timeout=5000)
            page.wait_for_timeout(2500)
            page.locator("button:has-text('Close')").click()
            page.wait_for_timeout(700)

            page.locator("button.nav-btn:has-text('Revision Intelligence')").click()
            page.wait_for_selector("text=Side-by-Side Clause Alignment", timeout=5000)
            page.wait_for_timeout(2500)

            page.locator("button.nav-btn:has-text('Ripple Graph')").click()
            page.wait_for_selector("text=Procurement Dependency Ripple Graph", timeout=5000)
            page.wait_for_timeout(2800)

            page.locator("button.nav-btn:has-text('Human Review & RFIs')").click()
            page.wait_for_selector("text=Targeted RFI Drafts", timeout=5000)
            page.wait_for_timeout(2500)

            page.locator("button.nav-btn:has-text('Recovery Intelligence')").click()
            page.wait_for_selector("text=Cost vs. Delay Pareto Frontier", timeout=5000)
            page.wait_for_timeout(2800)

            page.locator("button.nav-btn:has-text('Schedule Intelligence')").click()
            page.wait_for_selector("text=Schedule Intelligence", timeout=5000)
            page.wait_for_timeout(2500)

            page.locator("button.nav-btn:has-text('Counterfactual Sim')").click()
            page.wait_for_selector("text=Hypothetical Counterfactual Simulator", timeout=5000)
            page.wait_for_timeout(1200)
            page.locator("button:has-text('Re-Run Recovery Optimizer')").click()
            page.wait_for_selector("text=HYPOTHETICAL SCENARIO", timeout=10000)
            page.wait_for_timeout(2200)

            page.locator("button.nav-btn:has-text('Agent & MCP Console')").click()
            page.wait_for_selector("text=Amber Orchestrator Simulator", timeout=5000)
            page.wait_for_timeout(2500)

            page.locator("button.nav-btn:has-text('Benchmark Lab')").click()
            page.wait_for_selector("text=Test A Change F1", timeout=5000)
            page.wait_for_timeout(2500)

            context.close()
            browser.close()

        webm_files = list(tmp_vid.glob("*.webm"))
        assert webm_files, "Playwright did not produce a .webm video file."
        mp4_out = sub_dir / "SpecRipple_Demo_Walkthrough.mp4"
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run(
            [
                ffmpeg_exe,
                "-y",
                "-i",
                str(webm_files[0]),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(mp4_out),
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        print(f"Generated demonstration video: {mp4_out}")
    finally:
        shutil.rmtree(tmp_vid, ignore_errors=True)
        server.should_exit = True
        thread.join(timeout=5)


if __name__ == "__main__":
    main()
