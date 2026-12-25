"""Synthetic LabPilot OOM demo. Dry-run by default; --apply writes to configured test CLS and local Alertmanager."""
import argparse
import json
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen
from uuid import uuid4


def build_fixture():
    now = datetime.now(timezone.utc) - timedelta(seconds=5)
    run = 'demo-train-' + uuid4().hex[:12]
    base = {'service': 'pytorch-training', 'host': 'gpu-node-demo-01',
            'environment': 'test', 'fixture': 'labpilot-synthetic',
            'request_id': run, 'incident_id': run, 'trace_id': run,
            'alertname': 'TrainingJobFailed', 'sop': 'labpilot-cuda-oom-sop'}
    rows = []
    for i, (level, event, message, exception) in enumerate([
        ('INFO', 'training_started', 'Synthetic training job started; model=ResNet50; batch_size=128; GPU=RTX 3090.', 'none'),
        ('ERROR', 'cuda_oom', 'torch.OutOfMemoryError: CUDA out of memory. Tried to allocate 512 MiB; batch_size=128.', 'torch.OutOfMemoryError'),
        ('ERROR', 'training_exit', 'Training process exited with code 1 after CUDA out of memory.', 'torch.OutOfMemoryError'),
    ]):
        ts = now + timedelta(seconds=i)
        rows.append((ts, dict(base, timestamp=ts.isoformat(), level=level, event=event, message=message, exception=exception)))
    alerts = [{'labels': {'alertname': 'TrainingJobFailed', 'service': base['service'], 'severity': 'warning', 'environment': 'test', 'fixture': base['fixture'], 'incident_id': run},
               'annotations': {'summary': 'Synthetic PyTorch training job exited unexpectedly', 'description': 'Training process exited with code 1. Please inspect logs and relevant SOP; this is a synthetic test.', 'trace_id': run, 'sop': base['sop']},
               'startsAt': now.isoformat(), 'endsAt': (now + timedelta(hours=2)).isoformat()}]
    return rows, alerts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Upload only synthetic logs to configured CLS and publish alert to localhost.')
    args = parser.parse_args()
    rows, alerts = build_fixture()
    if not args.apply:
        print(json.dumps({'logs': [fields for _, fields in rows], 'alerts': alerts}, ensure_ascii=False, indent=2))
        print('Dry run: no external writes. Use --apply only with a dedicated test CLS topic.')
        return
    from super_ai.project_config import project_config_section, required_str
    from tencentcloud.log.cls_pb2 import LogGroupList
    from tencentcloud.log.logclient import LogClient
    target = project_config_section('clsLogUpload')
    creds = project_config_section('clsMcpServer')
    groups = LogGroupList()
    group = groups.logGroupList.add()
    group.filename = 'labpilot-synthetic-training.log'
    group.source = '127.0.0.1'
    for ts, fields in rows:
        log = group.logs.add()
        log.time = int(ts.timestamp() * 1_000_000)
        for key, value in dict(fields, region=required_str(target, 'region')).items():
            content = log.contents.add()
            content.key = key
            content.value = value
    client = LogClient(required_str(target, 'endpoint'), required_str(creds, 'secretId'), required_str(creds, 'secretKey'))
    client.put_log_raw(required_str(target, 'topicId'), groups)
    print('Uploaded 3 synthetic logs to configured CLS topic.')
    request = Request('http://127.0.0.1:9093/api/v2/alerts', data=json.dumps(alerts).encode('utf-8'), headers={'Content-Type': 'application/json'}, method='POST')
    with urlopen(request, timeout=10) as response:
        if response.status not in (200, 201, 202, 204):
            raise RuntimeError(f'Alertmanager status: {response.status}')
    print('Published local alert: TrainingJobFailed; incident_id=' + alerts[0]['labels']['incident_id'])


if __name__ == '__main__':
    main()
