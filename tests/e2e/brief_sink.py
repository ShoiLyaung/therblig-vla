from therblig_vla.protocol import parse_wire_json


class RecordingBriefSink:
    def __init__(self, contracts):
        self.contracts = contracts
        self.messages = []

    def push(self, message: bytes):
        doc = parse_wire_json(message)
        schema = "brief-control" if "operation" in doc else "monitoring-brief"
        self.contracts.validate(f"./schemas/{schema}.schema.json", doc)
        self.messages.append(doc)
