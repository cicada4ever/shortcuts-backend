import asgi
from workers import WorkerEntrypoint
from shortcut_studio.web import app

class Default(WorkerEntrypoint):
    async def fetch(self, request):
        return await asgi.fetch(app, request, self.env)
