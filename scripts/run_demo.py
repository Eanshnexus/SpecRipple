"""Quick CLI demonstration runner for Project Meridian."""

from __future__ import annotations

import json

from specripple.pipeline import SpecRippleService


def main() -> None:
    svc = SpecRippleService()
    job = svc.analyze_change("project-meridian")
    print(f"Job ID: {job.job_id} | Status: {job.status}")
    print("Delta summary:", json.dumps(job.delta_result["summary"], indent=2))
    print("Impact summary:", json.dumps(job.impact_result["summary"], indent=2))
    print("Recovery status:", job.recovery_result["status"])
    for plan in job.recovery_result["pareto_frontier"]:
        print(
            f"  {plan['plan_id']} (rec={plan['is_recommended']}): "
            f"${(plan['direct_cost_cents'] + plan['disruption_cost_cents']) / 100:,.2f}, "
            f"delay={plan['delay_days']}d, actions={plan['selected_action_ids']}"
        )


if __name__ == "__main__":
    main()
