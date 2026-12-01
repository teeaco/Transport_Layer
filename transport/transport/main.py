import asyncio
import json
import logging
import os
import random
from contextlib import asynccontextmanager, suppress
from pathlib import Path

import httpx
from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from fastapi import Depends, FastAPI, HTTPException

from common.http import api_key, internal_key, post_retry
from common.models import DescriptionMessage, ErrorResponse, Manifest, Segment, StatusResponse
from common.openapi import install_openapi
from transport.assembly import Assembly

logging.basicConfig(level=logging.INFO)
log = logging.getLogger('abzac.transport')
BROKER = os.getenv('KAFKA_BOOTSTRAP_SERVERS', 'localhost:9092')
TOPIC = os.getenv('KAFKA_TOPIC', 'abzac.segments.v1')
AGENT = os.getenv('AGENT_URL', 'http://localhost:8000').rstrip('/')
APPLICATION = os.getenv('APPLICATION_URL', 'http://localhost:8001').rstrip('/')
LOSS = float(os.getenv('LOSS_RATE', '0.05'))
INTERVAL = float(os.getenv('ASSEMBLY_INTERVAL', '2'))
CYCLES = int(os.getenv('IDLE_CYCLES', '3'))


async def consume(app):
    while True:
        try:
            batches = await app.state.consumer.getmany(timeout_ms=500, max_records=100)
            app.state.consumer_ok = True
            for records in batches.values():
                for record in records:
                    event = json.loads(record.value)
                    if event['kind'] == 'manifest':
                        app.state.assembly.accept_manifest(Manifest.model_validate(event['data']))
                    else:
                        app.state.assembly.accept_segment(Segment.model_validate(event['data']))
            if batches:
                # SQLite has committed before advancing Kafka offsets.
                await app.state.consumer.commit()
        except asyncio.CancelledError:
            raise
        except Exception:
            app.state.consumer_ok = False
            log.exception('consumer_failed; offsets not committed; stopping to avoid skipping a record')
            return


async def assemble(app):
    while True:
        await asyncio.sleep(INTERVAL)
        app.state.assembly.tick()
        app.state.assembly.cleanup()


async def deliver(app):
    async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
        while True:
            for key, result in app.state.assembly.pending():
                try:
                    await post_retry(client, f'{APPLICATION}/receive', result, attempts=2)
                    app.state.assembly.delivered(key)
                    log.info('review_delivered key=%s error=%s', key, result['error'])
                except (httpx.HTTPError, RuntimeError):
                    log.warning('callback_retry key=%s', key)
            await asyncio.sleep(1)


@asynccontextmanager
async def lifespan(app):
    api_key()
    if not 0 <= LOSS <= 1 or INTERVAL <= 0 or not 1 <= CYCLES <= 3:
        raise RuntimeError('Неверные параметры потерь/сборки')
    path = os.getenv('STATE_DB', 'data/transport.sqlite')
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    app.state.assembly = Assembly(path, CYCLES)
    app.state.producer = AIOKafkaProducer(bootstrap_servers=BROKER, acks='all', enable_idempotence=True)
    app.state.consumer = AIOKafkaConsumer(TOPIC, bootstrap_servers=BROKER,
        group_id=os.getenv('KAFKA_GROUP_ID','abzac-assembly-v1'), enable_auto_commit=False, auto_offset_reset='earliest')
    app.state.consumer_ok = False
    await app.state.producer.start()
    await app.state.consumer.start()
    tasks = [asyncio.create_task(fn(app)) for fn in (consume, assemble, deliver)]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await app.state.consumer.stop()
        await app.state.producer.stop()
        app.state.assembly.close()


app = FastAPI(title='Абзац — транспортный уровень', version='1.0.0', lifespan=lifespan,
              description='Kafka, потеря 5% до очереди, сборка через 2 секунды, ошибка через 3 пустых цикла.')
auth = [Depends(internal_key)]


@app.post('/send', response_model=StatusResponse, status_code=202, dependencies=auth,
          summary='Передать описание агенту', responses={502: {'model': ErrorResponse}})
async def send(msg: DescriptionMessage):
    try:
        async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
            await post_retry(client, f'{AGENT}/analyze', msg.model_dump(mode='json'), attempts=2)
    except httpx.HTTPError:
        raise HTTPException(502, 'Агент не принял описание')
    return {'status': 'accepted'}


async def enqueue(kind, data):
    try:
        await app.state.producer.send_and_wait(TOPIC, json.dumps({'kind': kind, 'data': data.model_dump(mode='json')},
            ensure_ascii=False).encode(), key=f'{data.request_id}:{data.paragraph_number}'.encode())
    except Exception:
        log.exception('kafka_write_failed')
        raise HTTPException(503, 'Kafka недоступна')


@app.post('/manifest', response_model=StatusResponse, dependencies=auth,
          summary='Зарегистрировать комментарий до передачи сегментов', responses={503: {'model': ErrorResponse}})
async def manifest(msg: Manifest):
    await enqueue('manifest', msg)
    return {'status': 'ok'}


@app.post('/transfer', response_model=StatusResponse, dependencies=auth,
          summary='Принять сегмент с вероятностью потери 5%', responses={503: {'model': ErrorResponse}})
async def transfer(msg: Segment):
    if random.random() >= LOSS:
        await enqueue('segment', msg)
    else:
        log.info('segment_dropped request_id=%s paragraph=%s segment=%s', msg.request_id, msg.paragraph_number, msg.segment_number)
    return {'status': 'ok'}


@app.get('/health', summary='Готовность Kafka producer и consumer')
async def health():
    if not app.state.consumer_ok:
        raise HTTPException(503, 'Kafka consumer остановлен или ещё не готов')
    try:
        await asyncio.wait_for(app.state.producer.partitions_for(TOPIC), timeout=5)
    except Exception:
        raise HTTPException(503, 'Kafka недоступна')
    return {'status': 'ok', 'loss_rate': LOSS, 'interval_seconds': INTERVAL, 'idle_cycles': CYCLES}


install_openapi(app, 'transport')
