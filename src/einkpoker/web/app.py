"""Web app entry point: `uvicorn einkpoker.web.app:app`."""
from starlette.applications import Starlette
from starlette.responses import HTMLResponse, PlainTextResponse
from starlette.routing import Route


async def home(request):
    return HTMLResponse(
        "<!doctype html><html><head><meta name=viewport content='width=device-width'><title>Einkpoker</title></head>"
        "<body><h1>Einkpoker</h1><p>Coming soon: free play-money hold'em for e-readers.</p></body></html>"
    )


async def healthz(request):
    return PlainTextResponse("ok")


app = Starlette(routes=[Route("/", home), Route("/healthz", healthz)])
