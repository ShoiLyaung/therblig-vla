from .base import BasePolicy


class PolicyRegistry:
    def __init__(self):
        self._policies: dict[str, BasePolicy] = {}

    def register(self, policy: BasePolicy) -> None:
        conflict = policy.templates.intersection(self._policies)
        if conflict:
            raise ValueError(f"policy already registered for {sorted(conflict)}")
        self._policies.update(dict.fromkeys(policy.templates, policy))

    def for_template(self, template: str) -> BasePolicy:
        return self._policies[template]

    def templates(self) -> frozenset[str]:
        return frozenset(self._policies)
