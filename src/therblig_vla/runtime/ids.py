from uuid import NAMESPACE_OID, uuid4, uuid5


class IdSource:
    def __init__(self, seed: str | int | None = None):
        self.seed = seed

    def execution(self, invocation_id: str) -> str:
        value = uuid4() if self.seed is None else uuid5(NAMESPACE_OID, f"{self.seed}/{invocation_id}")
        return f"exec.{value}"
