import uuid

from audit import context


class AuditMiddleware:
    """
    Remembers the request for the audit log: the user is read when an entry
    is written, because the API authenticates inside the view.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        var = context._var()
        token = var.set(
            context.Context(
                request=request,
                batch_id=uuid.uuid4(),
            )
        )
        try:
            return self.get_response(request)
        finally:
            var.reset(token)
