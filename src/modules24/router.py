"""Strict registration and dispatch for SEA 2.4 modules."""
import logging

class _Registration(dict):
    def __setitem__(self, key, value):
        if key in self:
            raise ValueError(f"duplicate registration in module: {key}")
        super().__setitem__(key, value)


class Router:
    def __init__(self, modules=(), helpers=None):
        self.registry = {}
        self.helpers = dict(helpers or {})
        for module in modules:
            self.register(module)

    def register(self, module):
        commands = module.HANDLED_CMDS
        if not isinstance(module.MODULE_NAME, str) or not module.MODULE_NAME.strip() or not isinstance(commands, tuple):
            raise ValueError("module contract requires MODULE_NAME and a command tuple")
        if any(type(cmd) is not int or cmd <= 0 for cmd in commands) or len(set(commands)) != len(commands):
            raise ValueError("invalid or duplicate command declaration")
        overlap = set(commands) & self.registry.keys()
        if overlap:
            raise ValueError(f"duplicate registered commands: {sorted(overlap)}")
        staging = _Registration()
        module.register(staging, self.helpers)
        if set(staging) != set(commands) or any(not callable(h) for h in staging.values()):
            raise ValueError(f"{module.MODULE_NAME}: registrations differ from declaration")
        self.registry.update(staging)

    def dispatch(self, cmd_id, state, req_bytes, ctx=None):
        handler = self.registry.get(cmd_id)
        if handler is None:
            logging.warning("OPEN unregistered command %s", cmd_id)
            return None
        result = handler(state, req_bytes, {} if ctx is None else ctx)
        if not isinstance(result, list) or any(not isinstance(row, tuple) or len(row) != 2 or
                (type(row[0]) is not int or row[0] <= 0) or not isinstance(row[1], bytes) for row in result):
            raise TypeError("handler must return a list of (command, bytes) tuples")
        return result


def default_helpers():
    """Expose existing serializers, with no invented protocol semantics."""
    import proto24
    return {"encode": proto24.encode, "decode": proto24.decode,
            "iter_fields": proto24.iter_fields, "varint": proto24.varint}
