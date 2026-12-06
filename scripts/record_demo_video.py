"""Record a clean, silent (no-voice) H.264 walkthrough demo MP4 of SpecRipple."""

from __future__ import annotations

import argparse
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
    parser = argparse.ArgumentParser(description="Record silent SpecRipple walkthrough video.")
    parser.add_argument(
        "--two-min",
        action="store_true",
        help="Use slower ~2-minute pacing and output submission/SpecRipple_Final_Demo_2min.mp4",
    )
    args = parser.parse_args()
    scale = 2.05 if args.two_min else 1.0

    def wait(page, ms: int) -> None:
        page.wait_for_timeout(int(round(ms * scale)))

    root = Path(__file__).resolve().parents[1]
    sub_dir = root / "submission"
    work_dir = sub_dir / "_tmp_silent_video"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}"

    vid_dir = work_dir / "raw"
    vid_dir.mkdir(parents=True, exist_ok=True)
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.1)
        assert server.started, "FastAPI server failed to start."

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 1280, "height": 720},
                record_video_dir=str(vid_dir),
                record_video_size={"width": 1280, "height": 720},
            )
            page = context.new_page()

            # 1. Landing Page Hero + Problem Value + ECMR Methodology
            page.goto(url, wait_until="networkidle")
            page.wait_for_selector("h1:has-text('One specification changes.')", timeout=15000)
            wait(page, 3200)
            page.evaluate("window.scrollTo({top: 520, behavior: 'smooth'})")
            wait(page, 2800)
            page.evaluate("window.scrollTo({top: 0, behavior: 'smooth'})")
            wait(page, 1200)

            # 2. Launch Project Meridian Workspace & Filter Compliance Matrix
            page.locator("button:has-text('Launch Live Demo')").click()
            page.wait_for_selector("text=Commitment Compliance Matrix", timeout=15000)
            wait(page, 3000)
            page.locator("button:has-text('Action Needed')").click()
            wait(page, 2400)
            page.locator("button:has-text('All (')").click()
            wait(page, 1200)

            # 3. Evidence Verification Drawer (SHA-256)
            page.locator("button:has-text('View verified evidence')").first.click()
            page.wait_for_selector("text=Source Evidence Inspector", timeout=5000)
            wait(page, 2800)
            page.locator("button:has-text('Close')").click()
            wait(page, 700)

            # 4. Revision Intelligence (All -> Material)
            page.locator("button.nav-btn:has-text('Revision Intelligence')").click()
            page.wait_for_selector("text=Side-by-Side Clause Alignment", timeout=8000)
            wait(page, 2600)
            page.locator("select[aria-label='Filter Change Categories']").select_option("MATERIAL")
            wait(page, 2200)

            # 5. Ripple Graph (Focused 10 of 27 -> Full 27 of 27 -> Back to Focused)
            page.locator("button.nav-btn:has-text('Ripple Graph')").click()
            page.wait_for_selector("text=Focused causal trace:", timeout=8000)
            wait(page, 3200)
            page.locator("button:has-text('Full Graph')").click()
            page.wait_for_selector("text=Complete dependency graph:", timeout=8000)
            wait(page, 3000)
            page.locator("button:has-text('Focused Path')").click()
            wait(page, 1200)

            # 6. Recovery Intelligence (Compare Pareto plans)
            page.locator("button.nav-btn:has-text('Recovery Intelligence')").click()
            page.wait_for_selector("text=Cost vs. Delay Pareto Frontier", timeout=8000)
            wait(page, 3200)
            page.locator("tr:has-text('PLAN-02')").click()
            wait(page, 2000)
            page.locator("tr:has-text('PLAN-01')").click()
            wait(page, 1400)

            # 7. Schedule Intelligence
            page.locator("button.nav-btn:has-text('Schedule Intelligence')").click()
            page.wait_for_selector("text=Schedule Intelligence", timeout=8000)
            wait(page, 2600)

            # 8. Counterfactual Simulator
            page.locator("button.nav-btn:has-text('Counterfactual Sim')").click()
            page.wait_for_selector("text=Hypothetical Counterfactual Simulator", timeout=8000)
            wait(page, 1500)
            page.locator("button:has-text('Re-Run Recovery Optimizer')").click()
            page.wait_for_selector("text=HYPOTHETICAL SCENARIO", timeout=10000)
            wait(page, 2400)

            # 9. Evidence Vault
            page.locator("button.nav-btn:has-text('Evidence Vault')").click()
            page.wait_for_selector("text=Project Document Library", timeout=8000)
            wait(page, 2400)

            # 10. Human Review & RFIs
            page.locator("button.nav-btn:has-text('Human Review & RFIs')").click()
            page.wait_for_selector("text=Targeted RFI Drafts", timeout=8000)
            wait(page, 2600)

            # 11. Agent & MCP Console
            page.locator("button.nav-btn:has-text('Agent & MCP Console')").click()
            page.wait_for_selector("text=export_decision_certificate", timeout=8000)
            wait(page, 2600)

            # 12. Benchmark Lab
            page.locator("button.nav-btn:has-text('Benchmark Lab')").click()
            page.wait_for_selector("text=Test A Change F1", timeout=8000)
            wait(page, 3000)

            context.close()
            browser.close()

        webm_files = list(vid_dir.glob("*.webm"))
        assert webm_files, "Playwright video recording missing."
        out_name = "SpecRipple_Final_Demo_2min.mp4" if args.two_min else "SpecRipple_Final_Demo.mp4"
        mp4_out = sub_dir / out_name
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run(
            [
                ffmpeg_exe,
                "-y",
                "-i",
                str(webm_files[0]),
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "22",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(mp4_out),
            ],
            check=True,
        )
        print(f"Generated silent demo MP4: {mp4_out} ({mp4_out.stat().st_size} bytes)")
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        if work_dir.exists():
            shutil.rmtree(work_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
