class CatalogError(ValueError):
    """Invalid catalog input or projection request."""


class CatalogYamlError(CatalogError):
    pass


class CatalogSchemaError(CatalogError):
    def __init__(self, json_path: str, message: str) -> None:
        self.json_path = json_path
        super().__init__(f"{json_path}: {message}")


class CatalogInvariantError(CatalogError):
    pass


class UnknownCodeError(CatalogInvariantError):
    pass


class UnknownTemplateError(CatalogInvariantError):
    pass


class TrackConflictError(CatalogInvariantError):
    pass


class SideAsymmetryError(CatalogInvariantError):
    pass


class UnknownFeatureError(CatalogError):
    pass


class FeatureChoiceError(CatalogError):
    pass


class SideRequiredError(CatalogError):
    pass


class CompositionError(CatalogError):
    pass


class BodyProfileMismatchError(CatalogError):
    pass


class StateLeftGapError(CatalogError):
    pass


class StateLeftConflictError(CatalogError):
    pass
