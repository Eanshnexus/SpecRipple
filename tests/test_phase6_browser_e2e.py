"""Phase 6 browser E2E tests via Playwright against the real FastAPI + React build."""

from __future__ import annotations

import socket
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright

from specripple.api.app import app


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_playwright_end_to_end_meridian_workflow() -> None:
    root = Path(__file__).resolve().parents[1]
    dist = root / "frontend" / "dist"
    assert dist.is_dir(), "frontend/dist must be built before browser E2E tests."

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
        assert server.started, "FastAPI server failed to start in time."

        console_errors: list[str] = []
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)

            page.goto(url, wait_until="networkidle")
            page.wait_for_selector("h2:has-text('Project Meridian')", timeout=15000)
            page.wait_for_selector("text=Commitment Compliance Matrix", timeout=15000)

            # Open Evidence Drawer from Overview
            page.locator("button:has-text('Verify')").first.click()
            page.wait_for_selector("text=Source Evidence Inspector", timeout=5000)
            page.locator("button:has-text('Close')").click()

            # Navigate Revision Intelligence
            page.locator("button.nav-btn:has-text('Revision Intelligence')").click()
            page.wait_for_selector("text=Side-by-Side Clause Alignment", timeout=5000)

            # Navigate Ripple Graph
            page.locator("button.nav-btn:has-text('Ripple Graph')").click()
            page.wait_for_selector("text=Procurement Dependency Ripple Graph", timeout=5000)

            # Navigate Recovery Intelligence
            page.locator("button.nav-btn:has-text('Recovery Intelligence')").click()
            page.wait_for_selector("text=Cost vs. Delay Pareto Frontier", timeout=5000)
            page.wait_for_selector("text=UNAPPROVED_SAFETY_CRITICAL_WAIVER", timeout=5000)

            # Navigate Schedule Intelligence
            page.locator("button.nav-btn:has-text('Schedule Intelligence')").click()
            page.wait_for_selector("text=Schedule Intelligence & Critical-Path Comparison", timeout=5000)

            # Navigate Counterfactual Simulator and re-run optimizer
            page.locator("button.nav-btn:has-text('Counterfactual Sim')").click()
            page.wait_for_selector("text=Hypothetical Counterfactual Simulator", timeout=5000)
            page.locator("button:has-text('Re-Run Recovery Optimizer')").click()
            page.wait_for_selector("text=HYPOTHETICAL SCENARIO", timeout=10000)

            # Navigate Human Review & RFIs
            page.locator("button.nav-btn:has-text('Human Review & RFIs')").click()
            page.wait_for_selector("text=Targeted RFI Drafts", timeout=5000)

            # Navigate Agent Console
            page.locator("button.nav-btn:has-text('Agent & MCP Console')").click()
            page.wait_for_selector("text=Amber Orchestrator Simulator", timeout=5000)

            # Navigate Benchmark Lab
            page.locator("button.nav-btn:has-text('Benchmark Lab')").click()
            page.wait_for_selector("text=Test A Change F1", timeout=5000)

            browser.close()

        assert console_errors == [], f"Unexpected browser console errors: {console_errors}"
    finally:
        server.should_exit = True
        thread.join(timeout=5)
