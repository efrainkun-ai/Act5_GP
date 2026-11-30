import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import ROOT, create_app
from scripts.release import confirm_ready, deploy_render


def test_correlates_revision_and_trace_without_ticket(monkeypatch, tmp_path):
    revision = 'b' * 40
    monkeypatch.setenv('APP_REVISION', revision)
    monkeypatch.delenv('RENDER_GIT_COMMIT', raising=False)
    log = tmp_path / 'api.jsonl'
    monkeypatch.setenv('SUPPORTASSIST_TELEMETRY', str(log))
    metadata = json.loads((ROOT / 'models/metadata.json').read_text())
    text = 'Where is my refund?'
    with TestClient(create_app()) as client:
        assert confirm_ready(client, revision, metadata)['model_sha256'] == metadata['model_sha256']
        with pytest.raises(ValueError, match='revision'):
            confirm_ready(client, 'c' * 40, metadata)
        response = client.post('/api/v1/predict', json={'text': text, 'language': 'en'})
    assert response.status_code == 200
    raw = log.read_text()
    assert text not in raw
    trace = response.headers['X-Request-ID']
    records = [record for line in raw.splitlines() if (record := json.loads(line)).get('trace_id') == trace]
    assert len(records) == 3
    parent = next(row for row in records if row['event'] == 'span' and row['parent_id'] is None)
    assert parent['revision'] == revision
    assert any(row.get('parent_id') == parent['span_id'] for row in records)


@pytest.mark.parametrize('commit,status,error', [
    ('a' * 40, 'live', None),
    ('b' * 40, 'live', ValueError),
    ('a' * 40, 'build_failed', RuntimeError),
])
def test_deploy_checks_render_result(commit, status, error):
    revision = 'a' * 40
    seen = []

    def render(request):
        seen.append(request.method)
        if request.method == 'POST':
            assert json.loads(request.content) == {'commitId': revision}
            return httpx.Response(201, json={'id': 'dep-demo'})
        return httpx.Response(200, json={'status': status, 'commit': {'id': commit}})

    result = {}
    with httpx.Client(transport=httpx.MockTransport(render), base_url='https://api.render.com/v1') as client:
        if error is None:
            deploy_render(client, 'srv-demo', revision, result, lambda: None)
        else:
            with pytest.raises(error):
                deploy_render(client, 'srv-demo', revision, result, lambda: None)
    assert result['deployment_id'] == 'dep-demo'
    assert result['deployment_status'] == status
    assert seen == ['POST', 'GET']
