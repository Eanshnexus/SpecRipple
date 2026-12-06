"""Capture 15 high-resolution screenshots of the live SpecRipple UI into screenshots/."""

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
    out_dir = root / "screenshots"
    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in out_dir.glob("*.png"):
        stale.unlink()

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

            # 1. Landing Hero
            page.goto(url, wait_until="networkidle")
            page.wait_for_selector("h1:has-text('One specification changes.')", timeout=15000)
            page.wait_for_timeout(400)
            page.screenshot(path=str(out_dir / "01_landing_hero.png"))

            # 2. Landing Problem Value & ECMR Methodology
            page.evaluate("window.scrollTo(0, 520)")
            page.wait_for_timeout(350)
            page.screenshot(path=str(out_dir / "02_landing_value_and_ecmr.png"))

            # 3. Project Overview Dashboard
            page.locator("button:has-text('Launch Live Demo')").click()
            page.wait_for_selector("text=Commitment Compliance Matrix", timeout=15000)
            page.wait_for_timeout(500)
            page.screenshot(path=str(out_dir / "03_overview_dashboard.png"))

            # 4. Overview Compliance Matrix Filtered (Action Needed)
            page.locator("button:has-text('Action Needed')").click()
            page.wait_for_timeout(300)
            page.screenshot(path=str(out_dir / "04_overview_action_filtered.png"))
            page.locator("button:has-text('All (')").click()
            page.wait_for_timeout(200)

            # 5. Evidence Verification Drawer
            page.locator("button:has-text('View verified evidence')").first.click()
            page.wait_for_selector("text=Source Evidence Inspector", timeout=5000)
            page.wait_for_timeout(350)
            page.screenshot(path=str(out_dir / "05_evidence_verification_drawer.png"))
            page.locator("button:has-text('Close')").click()

            # 6. Revision Intelligence
            page.locator("button.nav-btn:has-text('Revision Intelligence')").click()
            page.wait_for_selector("text=Side-by-Side Clause Alignment", timeout=10000)
            page.wait_for_timeout(450)
            page.screenshot(path=str(out_dir / "06_revisions_all_changes.png"))

            # 7. Ripple Graph — Focused Trace (10 of 27)
            page.locator("button.nav-btn:has-text('Ripple Graph')").click()
            page.wait_for_selector("text=Focused causal trace:", timeout=10000)
            page.wait_for_timeout(550)
            page.screenshot(path=str(out_dir / "07_ripple_graph_focused.png"))

            # 8. Ripple Graph — Full Graph (27 of 27)
            page.locator("button:has-text('Full Graph')").click()
            page.wait_for_selector("text=Complete dependency graph:", timeout=10000)
            page.wait_for_timeout(550)
            page.screenshot(path=str(out_dir / "08_ripple_graph_full.png"))

            # 9. Recovery Intelligence — Pareto Frontier
            page.locator("button.nav-btn:has-text('Recovery Intelligence')").click()
            page.wait_for_selector("text=Cost vs. Delay Pareto Frontier", timeout=10000)
            page.wait_for_timeout(500)
            page.screenshot(path=str(out_dir / "09_recovery_pareto.png"))

            # 10. Schedule Intelligence — CPM Gantt
            page.locator("button.nav-btn:has-text('Schedule Intelligence')").click()
            page.wait_for_selector("text=Schedule Intelligence", timeout=10000)
            page.wait_for_timeout(450)
            page.screenshot(path=str(out_dir / "10_schedule_gantt.png"))

            # 11. Counterfactual Simulator (run hypothetical optimization)
            page.locator("button.nav-btn:has-text('Counterfactual Sim')").click()
            page.wait_for_selector("text=Hypothetical Counterfactual Simulator", timeout=10000)
            page.locator("button:has-text('Re-Run Recovery Optimizer')").click()
            page.wait_for_selector("text=HYPOTHETICAL SCENARIO", timeout=10000)
            page.wait_for_timeout(450)
            page.screenshot(path=str(out_dir / "11_counterfactual_sim.png"))

            # 12. Evidence Vault
            page.locator("button.nav-btn:has-text('Evidence Vault')").click()
            page.wait_for_selector("text=Project Document Library", timeout=10000)
            page.wait_for_timeout(450)
            page.screenshot(path=str(out_dir / "12_evidence_vault.png"))

            # 13. Human Review & RFIs
            page.locator("button.nav-btn:has-text('Human Review & RFIs')").click()
            page.wait_for_selector("text=Targeted RFI Drafts", timeout=10000)
            page.wait_for_timeout(450)
            page.screenshot(path=str(out_dir / "13_human_review_rfis.png"))

            # 14. Agent & MCP Console
            page.locator("button.nav-btn:has-text('Agent & MCP Console')").click()
            page.wait_for_selector("text=export_decision_certificate", timeout=10000)
            page.wait_for_timeout(450)
            page.screenshot(path=str(out_dir / "14_agent_mcp_console.png"))

            # 15. Benchmark Lab
            page.locator("button.nav-btn:has-text('Benchmark Lab')").click()
            page.wait_for_selector("text=Test A Change F1", timeout=10000)
            page.wait_for_timeout(450)
            page.screenshot(path=str(out_dir / "15_benchmark_lab.png"))

            browser.close()
        print(f"Saved 15 screenshots to {out_dir}")
    finally:
        server.should_exit = True
        thread.join(timeout=5)


if __name__ == "__main__":
    main()
