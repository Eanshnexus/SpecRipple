"""Amber Integration Simulator (Independent MCP Client).

IMPORTANT DISCLOSURE: This script simulates Kaya's Amber orchestrator calling
SpecRipple's specialist agents via the official Model Context Protocol (MCP)
stdio transport. It does NOT claim integration with Kaya's private production
infrastructure.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run_amber_simulation(project_id: str = "project-meridian") -> dict[str, Any]:
    root = Path(__file__).resolve().parents[1]
    server_params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "specripple.mcp_server"],
        cwd=str(root),
    )

    print("=== KAYA AMBER INTEGRATION SIMULATOR (MCP stdio client) ===")
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools_resp = await session.list_tools()
            tool_names = [t.name for t in tools_resp.tools]
            print(f"[1/5] Discovered MCP Tools ({len(tool_names)}): {', '.join(tool_names)}")

            print(f"[2/5] Invoking ingest_project('{project_id}')...")
            ingest_res = await session.call_tool("ingest_project", {"project_id_or_path": project_id})
            ingest_data = json.loads(ingest_res.content[0].text)
            print(
                f"      Ingested: {ingest_data['project_name']} | "
                f"Docs={ingest_data['document_count']}, POs={ingest_data['purchase_order_count']}"
            )

            print("[3/5] Invoking Specialist 1: Delta Intelligence (diff_specification)...")
            delta_res = await session.call_tool("diff_specification", {"project_id_or_path": project_id})
            delta_data = json.loads(delta_res.content[0].text)
            print(f"      Delta Summary: {delta_data['summary']}")

            print("[4/5] Passing Delta output -> Specialist 2: Impact Intelligence (assess_impact)...")
            impact_res = await session.call_tool(
                "assess_impact",
                {"project_id_or_path": project_id, "delta_output": delta_data},
            )
            impact_data = json.loads(impact_res.content[0].text)
            print(f"      Impact Summary: {impact_data['summary']}")
            for rfi in impact_data.get("rfi_drafts", []):
                print(f"      -> Escalated RFI [{rfi['rfi_id']}]: {rfi['subject']}")

            print("[5/5] Passing Impact output -> Specialist 3: Recovery Intelligence (plan_recovery)...")
            rec_res = await session.call_tool(
                "plan_recovery",
                {"project_id_or_path": project_id, "impact_output": impact_data},
            )
            rec_data = json.loads(rec_res.content[0].text)
            print(
                f"      Recovery Status: {rec_data['status']} (Optimal={rec_data['optimality_proven']}, "
                f"Frontier Plans={len(rec_data['pareto_frontier'])})"
            )
            for plan in rec_data.get("pareto_frontier", []):
                tag = " [RECOMMENDED]" if plan["is_recommended"] else ""
                cost_usd = (plan["direct_cost_cents"] + plan["disruption_cost_cents"]) / 100.0
                print(
                    f"      - {plan['plan_id']}{tag}: Cost=${cost_usd:,.2f}, "
                    f"Delay={plan['delay_days']}d (Finish Day {plan['project_completion_day']}), "
                    f"Actions={plan['selected_action_ids']}"
                )

            return {
                "discovered_tools": tool_names,
                "ingest": ingest_data,
                "delta": delta_data,
                "impact": impact_data,
                "recovery": rec_data,
            }


def main() -> None:
    project_id = sys.argv[1] if len(sys.argv) > 1 else "project-meridian"
    asyncio.run(run_amber_simulation(project_id))


if __name__ == "__main__":
    main()
