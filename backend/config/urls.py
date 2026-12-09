from django.conf import settings
from django.http import FileResponse, HttpRequest, HttpResponse, HttpResponseNotFound
from django.urls import include, path, re_path


def spa_index(request: HttpRequest) -> HttpResponse:
    """Serve the built React app; WhiteNoise serves its assets."""
    index = settings.FRONTEND_DIST / "index.html"
    if not index.exists():
        return HttpResponseNotFound("Frontend not built. Run `npm run build` in frontend/.")
    return FileResponse(index.open("rb"), content_type="text/html")


urlpatterns = [
    path("api/", include("routing.api.urls")),
    re_path(r"^(?!api/).*$", spa_index),
]
