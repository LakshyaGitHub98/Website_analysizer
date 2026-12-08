"""Single-process production entry point with the same API as the local server."""
from email.message import Message
from http import HTTPStatus
from io import BytesIO
import os
import threading

import server


class Request(server.Handler):
    def __init__(self, environ):
        self.command = environ["REQUEST_METHOD"]
        self.path = environ["PATH_INFO"]
        self.headers = Message()
        for key,value in environ.items():
            if key.startswith("HTTP_"):
                self.headers[key[5:].replace("_","-")] = value
        for key in ("CONTENT_TYPE","CONTENT_LENGTH"):
            if environ.get(key):
                self.headers[key.replace("_","-")] = environ[key]
        self.client_address = (environ["REMOTE_ADDR"],0)
        self.rfile = environ["wsgi.input"]
        self.wfile = BytesIO()
        self.response_headers = []

    def send_response(self, status):
        self.status = f"{status} {HTTPStatus(status).phrase}"

    def send_header(self, name, value):
        self.response_headers.append((name,str(value)))

    def end_headers(self):
        pass


def application(environ,start_response):
    request=Request(environ)
    if request.command in ("GET","HEAD"):
        request.do_GET()
    elif request.command=="POST":
        request.do_POST()
    else:
        request.reply(405,{"error":"Unsupported method."})
    start_response(request.status,request.response_headers)
    return [b"" if request.command=="HEAD" else request.wfile.getvalue()]


if __name__=="__main__":
    from waitress import serve
    server.init()
    threading.Thread(target=server.scheduler,daemon=True).start()
    proxy={}
    if os.getenv("TRUSTED_PROXY"):
        import ipaddress
        proxy={"trusted_proxy":str(ipaddress.ip_address(os.environ["TRUSTED_PROXY"])), "trusted_proxy_headers":{"x-forwarded-for"}}
    serve(application,host=os.getenv("HOST","127.0.0.1"),port=int(os.getenv("PORT","8000")),threads=12,connection_limit=150,max_request_body_size=262144,channel_timeout=30,**proxy)
