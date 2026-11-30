"""Registra la promoción y verifica que la API sirve el commit y modelo esperados."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from time import monotonic, sleep

import httpx

from .rebuild_model import ROOT, sha, write_json
from .smoke import run as smoke

RENDER_API = 'https://api.render.com/v1'
ACTIVE = {'created', 'queued', 'build_in_progress', 'pre_deploy_in_progress', 'update_in_progress'}


def confirm_ready(client, revision, metadata):
    response = client.get('/ready')
    response.raise_for_status()
    ready = response.json()
    expected = {'status': 'ready', 'revision': revision,
                'model_version': metadata['model_version'], 'model_sha256': metadata['model_sha256']}
    for key, value in expected.items():
        if ready.get(key) != value:
            raise ValueError(f'/ready no coincide con el manifiesto: {key}')
    return expected


def deploy_render(client, service_id, revision, record, save, *, timeout=720, delay=5):
    path = f'/services/{service_id}/deploys'
    response = client.post(path, json={'commitId': revision})
    response.raise_for_status()
    deployment_id = response.json()['id']
    record['deployment_id'] = deployment_id
    save()
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        response = client.get(f'{path}/{deployment_id}')
        response.raise_for_status()
        deployment = response.json()
        record['deployment_status'] = deployment['status']
        record['render_revision'] = (deployment.get('commit') or {}).get('id')
        save()
        if deployment['status'] == 'live':
            if record['render_revision'] != revision:
                raise ValueError('Render activó un commit distinto del aprobado')
            return
        if deployment['status'] not in ACTIVE:
            raise RuntimeError(f"Render terminó en {deployment['status']}")
        sleep(delay)
    raise TimeoutError('Render no confirmó el despliegue dentro del tiempo permitido')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', choices=['local', 'render'])
    parser.add_argument('--url', required=True)
    parser.add_argument('--revision', required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r'[0-9a-f]{40}', args.revision):
        parser.error('La revisión debe ser un SHA de Git completo')
    url = httpx.URL(args.url)
    if args.target == 'render' and (url.scheme != 'https' or not url.host or url.userinfo):
        parser.error('Render requiere una URL HTTPS sin credenciales')
    metadata = json.loads((ROOT / 'models/metadata.json').read_text())
    if sha(ROOT / 'models/financial_nb.joblib') != metadata['model_sha256']:
        raise ValueError('La huella local no coincide con el manifiesto')

    record = {
        'executed_at_utc': datetime.now(timezone.utc).isoformat(),
        'target': args.target, 'revision': args.revision,
        'model_version': metadata['model_version'], 'model_sha256': metadata['model_sha256'],
        'status': 'started', 'github_run_id': os.environ.get('GITHUB_RUN_ID'),
    }

    def save():
        write_json(args.output, record)

    save()
    try:
        if args.target == 'render':
            token = os.environ.get('RENDER_API_KEY')
            service = os.environ.get('RENDER_SERVICE_ID', '')
            if not token or not re.fullmatch(r'srv-[A-Za-z0-9]+', service):
                raise ValueError('Configura RENDER_API_KEY y un RENDER_SERVICE_ID válido')
            with httpx.Client(base_url=RENDER_API, headers={'Authorization': f'Bearer {token}'},
                              timeout=20, trust_env=False) as render:
                deploy_render(render, service, args.revision, record, save)
        result = smoke(str(url))
        with httpx.Client(base_url=url, timeout=15, trust_env=False) as api:
            record['ready'] = confirm_ready(api, args.revision, metadata)
        record['http'] = result
        record['status'] = 'verified'
    except Exception as error:
        record.update(status='failed', error_type=type(error).__name__)
        raise
    finally:
        save()


if __name__ == '__main__':
    main()
