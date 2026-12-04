class AppError(Exception):
    def __init__(self, detail: str, status_code: int = 400):
        self.detail = detail
        self.status_code = status_code
        super().__init__(detail)


class ImageRejected(AppError):
    def __init__(self, detail: str, status_code: int = 400):
        super().__init__(detail, status_code)
