class Problem(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message


def missing(message="没有找到该资源。"):
    return Problem(404, "not_found", message)


def forbidden(message="当前身份无权执行此操作。"):
    return Problem(403, "forbidden", message)
