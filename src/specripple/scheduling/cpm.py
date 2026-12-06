"""Deterministic Critical Path Method (CPM) scheduler over Finish-to-Start DAGs."""

from __future__ import annotations

from collections import deque

from specripple.schemas.procurement import ScheduleActivity
from specripple.schemas.recovery import ScheduleActivityResult


def compute_cpm_schedule(
    activities: list[ScheduleActivity],
    delivery_overrides: dict[str, int] | None = None,
    duration_deltas: dict[str, int] | None = None,
) -> tuple[int, list[ScheduleActivityResult]]:
    """Compute forward and backward CPM passes on a Finish-to-Start schedule DAG.

    - Raises ValueError if a cycle or missing predecessor is detected.
    - Supports PO delivery day overrides (takes max of predecessor finish+duration vs delivery day)
      and per-activity duration deltas (e.g. rescheduling / double-shift).
    """
    if not activities:
        return 0, []

    deliv_ov = delivery_overrides or {}
    dur_deltas = duration_deltas or {}

    by_id: dict[str, ScheduleActivity] = {a.activity_id: a for a in activities}
    succs: dict[str, list[str]] = {a.activity_id: [] for a in activities}
    in_deg: dict[str, int] = {a.activity_id: 0 for a in activities}

    for act in activities:
        for pred in act.predecessors:
            if pred not in by_id:
                raise ValueError(f"Missing predecessor '{pred}' referenced by activity '{act.activity_id}'.")
            succs[pred].append(act.activity_id)
            in_deg[act.activity_id] += 1

    # Kahn topological sort for cycle detection
    q: deque[str] = deque([aid for aid, deg in in_deg.items() if deg == 0])
    topo: list[str] = []
    while q:
        cur = q.popleft()
        topo.append(cur)
        for nxt in succs[cur]:
            in_deg[nxt] -= 1
            if in_deg[nxt] == 0:
                q.append(nxt)

    if len(topo) != len(activities):
        raise ValueError("Cyclic dependency detected in schedule activity graph.")

    # Forward pass
    es: dict[str, int] = {}
    ef: dict[str, int] = {}
    eff_dur: dict[str, int] = {}
    for aid in topo:
        act = by_id[aid]
        start = max((ef[p] for p in act.predecessors), default=0)
        d = max(0, act.duration_days + dur_deltas.get(aid, 0))
        finish = start + d
        if act.activity_type == "DELIVERY" and act.linked_po_id and act.linked_po_id in deliv_ov:
            finish = max(finish, deliv_ov[act.linked_po_id])
            d = max(0, finish - start)
        es[aid] = start
        ef[aid] = finish
        eff_dur[aid] = d

    project_finish = max(ef.values(), default=0)

    # Backward pass
    ls: dict[str, int] = {}
    lf: dict[str, int] = {}
    for aid in reversed(topo):
        if not succs[aid]:
            lf[aid] = project_finish
        else:
            lf[aid] = min(ls[s] for s in succs[aid])
        ls[aid] = lf[aid] - eff_dur[aid]

    results: list[ScheduleActivityResult] = []
    for aid in topo:
        act = by_id[aid]
        total_float = ls[aid] - es[aid]
        results.append(
            ScheduleActivityResult(
                activity_id=aid,
                name=act.name,
                activity_type=act.activity_type,
                duration_days=eff_dur[aid],
                early_start=es[aid],
                early_finish=ef[aid],
                late_start=ls[aid],
                late_finish=lf[aid],
                total_float=total_float,
                is_critical=(total_float == 0),
                linked_po_id=act.linked_po_id,
            )
        )

    return project_finish, results
