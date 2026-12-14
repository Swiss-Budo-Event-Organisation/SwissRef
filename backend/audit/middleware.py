import uuid

from audit import context


class AuditMiddleware:
    """
    Remembers the request for the audit log: the user is read when an entry
    is written, because the API authenticates inside the view.
    """

    def __init__(self, get_response):
        """Set up the middleware.

        Args:
            get_response: The next handler.
        """
        self.get_response = get_response

    def __call__(self, request):
        """Put each request into a scope of its own, with a batch of its own.

        Args:
            request: The request.

        Returns:
            The response.
        """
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
