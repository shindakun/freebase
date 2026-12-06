"""Config file parser. See the task spec."""


class ParseError(Exception):
    def __init__(self, message, path, lineno):
        super().__init__(f"{path}:{lineno}: {message}")
        self.path = path
        self.lineno = lineno


class CycleError(Exception):
    pass


def load(path):
    raise NotImplementedError
