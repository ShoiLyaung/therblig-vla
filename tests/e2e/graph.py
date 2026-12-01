from policy_harness.plan import PlanGraph, PlanNode

EFFECTS = {
    "find": "sim/located@1",
    "approach": "sim/pregrasp@1",
    "acquire": "sim/held@1",
    "carry": "sim/carried@1",
    "stage": "sim/staged@1",
    "release": "sim/supported@1",
    "withdraw": "sim/withdrawn@1",
}


def a01_graph(case, selections, cards, namespace, *, full):
    phases = {row["id"]: row["capability"] for row in case["phases"]}
    values = {"target_id": "cup.red", "destination_id": "shelf"}
    nodes, predecessors = [], {}
    for row in case["dag"]["nodes"]:
        node, phase = row["id"], row["phase"]
        template = phases[phase]
        assert selections[phase]["template"] == template
        depends = tuple(parent for dep in row["depends_on"] for parent in predecessors[dep])
        if not full and phase in ("approach", "withdraw"):
            assert template == "move_unloaded"
            predecessors[node] = depends
            continue
        card = cards[f"{namespace}.{template}"]
        params = {name: values[name] for name in card["parameter_schema"]["required"]}
        nodes.append(PlanNode(node, card["capability_id"], params, EFFECTS[phase], depends))
        predecessors[node] = (node,)
    terminal = case["verification_boundaries"]["terminal_success"] if full else "release"
    return PlanGraph(tuple(nodes), terminal)
