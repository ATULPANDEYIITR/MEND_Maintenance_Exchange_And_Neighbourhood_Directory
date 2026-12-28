"""Development and single-process WSGI entry point."""

from __future__ import annotations

import logging
import os
from wsgiref.simple_server import make_server

from .http import create_app


def main() -> None:
    logging.basicConfig(
        level=os.environ.get("MEND_LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    host = os.environ.get("MEND_HOST", "127.0.0.1")
    port = int(os.environ.get("MEND_PORT", "8000"))
    application = create_app()
    with make_server(host, port, application) as server:
        logging.getLogger("mend.server").info("MEND API listening on %s:%s", host, port)
        try:
            server.serve_forever()
        finally:
            application.database.close()


if __name__ == "__main__":
    main()
