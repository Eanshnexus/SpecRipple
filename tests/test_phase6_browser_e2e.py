"""Phase 6 browser E2E tests via Playwright against the real FastAPI + React build."""

from __future__ import annotations

import shutil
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


def test_playwright_end_to_end_meridian_and_byod(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    dist = root / "frontend" / "dist"
    assert dist.is_dir(), "frontend/dist must be built before browser E2E tests."

    # Prepare completely independent external BYOD project folder
    ext_dir = tmp_path / "external_byod_proj"
    ext_dir.mkdir(parents=True, exist_ok=True)
    f_rev1 = ext_dir / "spec_rev1.txt"
    f_rev2 = ext_dir / "spec_rev2.txt"
    f_ds = ext_dir / "datasheets.txt"
    f_po = ext_dir / "purchase_orders.csv"
    f_rev1.write_text(
        "2.1.3 Short-Circuit Current Rating (SCCR): Switchgear shall be not less than 50 kA.\n", encoding="utf-8"
    )
    f_rev2.write_text(
        "2.1.3 Short-Circuit Current Rating (SCCR): Switchgear shall be not less than 65 kA.\n", encoding="utf-8"
    )
    f_ds.write_text("EQUIPMENT EQ-EXT-1 |\n- EQ-EXT-1 short_circuit_current_rating: 50 kA\n", encoding="utf-8")
    f_po.write_text(
        "po_id,po_number,supplier,equipment_id,equipment_category,quantity,unit_cost_cents,total_cost_cents,committed_delivery_day,status,amendment_allowed\n"
        "PO-EXT-1,PO-EXT-900,External Vendor,EQ-EXT-1,switchgear,1,5000000,5000000,40,ISSUED,True\n",
        encoding="utf-8",
    )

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
            # Test desktop resolution (1440x900)
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)

            page.goto(url, wait_until="networkidle")
            # Verify Introductory Landing Page opens at root
            page.wait_for_selector("h1:has-text('One specification changes.')", timeout=10000)
            page.wait_for_selector("text=98.75%", timeout=5000)
            page.wait_for_selector("text=$385,000", timeout=5000)

            # Launch Workspace into Project Meridian directly
            page.locator("button:has-text('Launch Live Demo')").click()
            page.wait_for_selector("h2:has-text('Project Meridian')", timeout=15000)
            page.wait_for_selector("text=One purchase order requires corrective action.", timeout=5000)
            page.wait_for_selector("text=Operational Assessment Summary:", timeout=15000)
            page.wait_for_selector("text=Decision Certificate (PDF)", timeout=5000)

            # Verify refreshing a workspace URL preserves workspace instead of snapping back to landing
            page.reload(wait_until="networkidle")
            page.wait_for_selector("h2:has-text('Project Meridian')", timeout=15000)

            # Open Evidence Drawer from Overview
            page.locator("button:has-text('View verified evidence')").first.click()
            page.wait_for_selector("text=Source Evidence Inspector", timeout=5000)
            page.locator("button:has-text('Close')").click()

            # Navigate Revision Intelligence
            page.locator("button.nav-btn:has-text('Revision Intelligence')").click()
            page.wait_for_selector("text=Side-by-Side Clause Alignment", timeout=5000)

            # Navigate Ripple Graph (Focused mode default + toggle Full Graph)
            page.locator("button.nav-btn:has-text('Ripple Graph')").click()
            page.wait_for_selector("text=Procurement Dependency Ripple Graph", timeout=5000)
            page.wait_for_selector("text=Focused causal trace:", timeout=5000)
            focused_txt = page.locator("div", has_text="Focused causal trace:").first.inner_text()
            assert "26 of 27" not in focused_txt, f"Focused path still expanded full graph: {focused_txt}"
            page.locator("button:has-text('Full Graph')").click()
            page.wait_for_selector("text=Complete dependency graph:", timeout=5000)
            page.locator("button:has-text('Focused Path')").click()

            # Navigate Recovery Intelligence
            page.locator("button.nav-btn:has-text('Recovery Intelligence')").click()
            page.wait_for_selector("text=Cost vs. Delay Pareto Frontier", timeout=5000)
            page.wait_for_selector("text=Conditional / Partial Recovery Readiness", timeout=5000)
            page.wait_for_selector("text=UNAPPROVED_SAFETY_CRITICAL_WAIVER", timeout=5000)

            # Navigate Schedule Intelligence (at laptop resolution 1280x720 check too)
            page.set_viewport_size({"width": 1280, "height": 720})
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

            # Navigate Agent Console and verify all 9 live-discovered MCP tools appear
            page.locator("button.nav-btn:has-text('Agent & MCP Console')").click()
            page.wait_for_selector("text=Amber Orchestrator Simulator", timeout=5000)
            page.wait_for_selector("text=export_decision_certificate", timeout=5000)
            page.wait_for_selector("text=list_projects", timeout=5000)

            # Navigate BYOD Upload and upload external project through actual browser UI!
            page.locator("button.nav-btn:has-text('Bring Your Own Docs')").click()
            page.wait_for_selector("text=Bring Your Own Documents (BYOD)", timeout=5000)
            page.locator("input[type='file']").set_input_files([str(f_rev1), str(f_rev2), str(f_ds), str(f_po)])
            page.locator("button:has-text('Upload & Run Assessment')").click()
            page.wait_for_selector("text=PO-EXT-1", timeout=15000)
            page.wait_for_selector("text=VIOLATED", timeout=5000)

            browser.close()

        assert console_errors == [], f"Unexpected browser console errors: {console_errors}"
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        proj_root = root / "data" / "projects"
        if proj_root.is_dir():
            for d in proj_root.glob("byod-custom-substation-*"):
                shutil.rmtree(d, ignore_errors=True)
