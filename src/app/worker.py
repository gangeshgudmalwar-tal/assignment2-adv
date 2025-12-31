from celery import Celery
import os

broker = os.getenv('RABBITMQ_URL', 'amqp://guest:guest@rabbitmq:5672/')
backend = os.getenv('CELERY_RESULT_BACKEND', None)

celery_app = Celery('swifteats', broker=broker, backend=backend)

# Example configuration (tweak in production)
celery_app.conf.update(
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_serializer='json',
    accept_content=['json'],
)

@celery_app.task(bind=True)
def add(self, x, y):
    """Example task"""
    return x + y
