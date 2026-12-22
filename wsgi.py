from rescue.web import build_app, start_worker

application = build_app()
worker_stop = start_worker(application)
