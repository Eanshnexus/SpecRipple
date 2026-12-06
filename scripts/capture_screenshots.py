"""Capture high-resolution screenshots of the live SpecRipple UI for docs and pitch deck."""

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


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    out_dir = root / "reports" / "screenshots"
    out_dir.mkdir(parents=True, exist_ok=True)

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
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(url, wait_until="networkidle")
            page.wait_for_selector("h1:has-text('One specification changes.')", timeout=10000)
            page.wait_for_timeout(400)
            page.screenshot(path=str(out_dir / "00_landing.png"), full_page=False)

            page.locator("button:has-text('Launch Live Demo')").click()
            page.wait_for_selector("text=Commitment Compliance Matrix", timeout=15000)
            page.wait_for_timeout(500)
            page.screenshot(path=str(out_dir / "01_overview.png"), full_page=False)

            tabs = [
                ("Revision Intelligence", "02_revisions.png", "Side-by-Side Clause Alignment"),
                ("Ripple Graph", "03_ripple_graph.png", "Procurement Dependency Ripple Graph"),
                ("Recovery Intelligence", "04_recovery_pareto.png", "Cost vs. Delay Pareto Frontier"),
                ("Schedule Intelligence", "05_schedule_gantt.png", "Schedule Intelligence"),
                ("Counterfactual Sim", "06_simulator.png", "Hypothetical Counterfactual Simulator"),
                ("Evidence Vault", "07_evidence_vault.png", "Project Document Library"),
                ("Human Review & RFIs", "08_human_review.png", "Targeted RFI Drafts"),
                ("Agent & MCP Console", "09_agent_console.png", "export_decision_certificate"),
                ("Benchmark Lab", "10_benchmark_lab.png", "Test A Change F1"),
            ]
            for btn_text, fname, wait_text in tabs:
                page.locator(f"button.nav-btn:has-text('{btn_text}')").click()
                page.wait_for_selector(f"text={wait_text}", timeout=10000)
                page.wait_for_timeout(550)
                page.screenshot(path=str(out_dir / fname), full_page=False)

            browser.close()
        print(f"Saved 11 screenshots to {out_dir}")
    finally:
        server.should_exit = True
        thread.join(timeout=5)


if __name__ == "__main__":
    main()
