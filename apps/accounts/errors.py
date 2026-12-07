from django.shortcuts import render


def bad_request_view(request, exception=None):
    """Render custom 400 Bad Request page."""
    return render(request, "400.html", status=400)


def permission_denied_view(request, exception=None):
    """Render custom 403 Forbidden page."""
    return render(request, "403.html", status=403)


def csrf_failure_view(request, reason=""):
    """Render custom 403 CSRF verification failed page."""
    return render(request, "403_csrf.html", {"reason": reason}, status=403)


def page_not_found_view(request, exception=None):
    """Render custom 404 Not Found page."""
    return render(request, "404.html", status=404)


def server_error_view(request):
    """Render self-contained 500 Server Error page without DB/session lookups."""
    return render(request, "500.html", status=500)
