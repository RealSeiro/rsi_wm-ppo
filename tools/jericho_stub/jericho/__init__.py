"""Stub of jericho (Z-machine backend of TextWorld). ALFWorld runs tw-pddl games only; any use raises."""
class FrotzEnv:
    def __init__(self, *a, **k):
        raise RuntimeError("jericho stub: Z-machine games are not supported in this environment")
def load_bindings(*a, **k):
    raise RuntimeError("jericho stub")
