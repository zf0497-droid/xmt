"""RQ worker startup script."""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from redis import Redis
from rq import Worker, Queue
from app.config import settings

redis_conn = Redis(
    host=settings.REDIS_HOST,
    port=settings.REDIS_PORT,
    db=settings.REDIS_DB
)

if __name__ == '__main__':
    queue_name = sys.argv[1] if len(sys.argv) > 1 else 'normal'
    queue = Queue(queue_name, connection=redis_conn)
    worker = Worker([queue], connection=redis_conn)
    worker.work()
