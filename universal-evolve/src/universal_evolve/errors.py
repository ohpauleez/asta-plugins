class EvolveError(Exception):
    def __init__(self, reason: str, code: int = 3):
        super().__init__(reason)
        self.reason = reason
        self.code = code


class FenceLost(EvolveError):
    def __init__(self):
        super().__init__("fence_lost", 9)
