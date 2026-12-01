from copy import deepcopy
from itertools import count

from policy_harness.context import Measurement
from policy_harness.model import stamp


class CupScene:
    """A01 simulation. Only a chunk accepted by S0 moves the hand or a cup."""

    def __init__(self, invocation):
        (red,) = invocation["targets"]
        self.entities = {e["entity_id"]: deepcopy(e) for e in [red, *invocation["forbidden_targets"]]}
        shelf = deepcopy(red)
        shelf.update(entity_id="shelf", attributes={"class": "shelf"})
        # Test-scene geometry, in the same table frame as the public red-cup observation.
        shelf["grounding"] = {"pose_3d": {**red["grounding"]["pose_3d"], "xyz": [0.4, 0.2, 0.25]}}
        self.entities["shelf"] = shelf
        self.locations = dict.fromkeys((e for e in self.entities if e != "shelf"), "table")
        self.held = None
        self.pose = "home"
        self.observations = count(1)

    def on_chunk(self, eid, capability_id, params, chunk):
        target = params["target_id"]
        match capability_id.rsplit(".", 1)[-1]:
            case "move_unloaded":
                self.pose = "withdrawn" if self.locations[target] == "shelf" else "pregrasp"
            case "acquire_object":
                self.held = target
            case "move_payload":
                self.locations[target] = "near_shelf"
                shelf_pose = self.entities[params["destination_id"]]["grounding"]["pose_3d"]
                x, y, z = shelf_pose["xyz"]
                self.entities[target]["grounding"] = {"pose_3d": {**shelf_pose, "xyz": [x, y, z + 0.05]}}
            case "stage_for_next_use":
                self.pose = "aligned"
            case "release_to_support":
                self.locations[target] = params["destination_id"]
                self.entities[target]["grounding"] = deepcopy(
                    self.entities[params["destination_id"]]["grounding"]
                )
                self.held = None
            case _:
                raise AssertionError(f"unexpected accepted chunk from {capability_id} ({eid})")

    def measured_hold(self, resource_id):
        return resource_id == "RH" and self.held is not None

    def entity_refs(self, now):
        return {key: {**deepcopy(entity), "observed_at": stamp(now)} for key, entity in self.entities.items()}

    def measurement(self, predicate, params, now):
        target = params.get("target_id")
        observed = {"simulation/empty_hand@1": self.held is None}
        if target in self.entities:
            observed["generic/retention_valid@1"] = self.held == target
            color = self.entities[target].get("attributes", {}).get("color")
            location = self.locations.get(target)
            if color is not None:
                identified = color == "red"
                observed["generic/identified@1"] = identified
                observed["core/intent_matches@1"] = identified and self.held in (None, target)
                observed["sim/held@1"] = identified and self.held == target
                if location is not None:
                    observed["sim/located@1"] = identified
            if location is not None:
                supported = location == "shelf" and self.held is None
                carried = self.held == target and location == "near_shelf"
                observed.update(
                    {
                        "generic/reachable@1": location == "table",
                        "sim/pregrasp@1": self.pose == "pregrasp"
                        and self.held is None
                        and location == "table",
                        "sim/carried@1": carried,
                        "sim/staged@1": carried and self.pose == "aligned",
                        "sim/supported@1": supported,
                        "sim/withdrawn@1": self.pose == "withdrawn" and supported,
                    }
                )
        truth = {True: "TRUE", False: "FALSE", None: "UNKNOWN"}[observed.get(predicate)]
        return Measurement(f"obs.{next(self.observations)}", "camera.scene", now, "table", "boolean", truth)
