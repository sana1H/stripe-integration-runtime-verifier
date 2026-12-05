import json
from pathlib import Path
from fastapi.testclient import TestClient
from app.application import create_app, WEBHOOK_SECRET
from app.signatures import sign_payload

ROOT = Path(__file__).resolve().parents[1]

def post_event(client, event):
    raw = json.dumps(event, separators=(",", ":"), sort_keys=True).encode()
    return client.post('/webhook', content=raw, headers={
        'Content-Type': 'application/json',
        'X-Prototype-Signature': sign_payload(raw, WEBHOOK_SECRET),
    })

def fresh_client(tmp_path, mode='fixed'):
    app = create_app(mode=mode, db_path=str(tmp_path/'target.db'), enable_test_endpoints=True)
    return TestClient(app)

def event(eid, typ, obj):
    return {'id':eid,'type':typ,'data':{'object':obj}}

def test_same_event_id_only_fulfils_once(tmp_path):
    with fresh_client(tmp_path) as c:
        e=event('evt_1','payment_intent.succeeded',{'id':'pi_123'})
        assert post_event(c,e).status_code == 200
        assert post_event(c,e).json()['duplicate'] is True
        state=c.get('/orders/order_123').json()
        assert state['fulfillment_count']==1
        assert state['fulfillment_actions']==1

def test_distinct_event_ids_still_only_fulfil_once(tmp_path):
    with fresh_client(tmp_path) as c:
        for eid in ('evt_1','evt_2'):
            assert post_event(c,event(eid,'payment_intent.succeeded',{'id':'pi_123'})).status_code==200
        state=c.get('/orders/order_123').json()
        assert state['status']=='paid' and state['fulfillment_count']==1

def test_late_success_does_not_resurrect_full_refund(tmp_path):
    with fresh_client(tmp_path) as c:
        refund=event('evt_r','charge.refunded',{'id':'ch_1','payment_intent':'pi_123','amount_refunded':10000})
        success=event('evt_s','payment_intent.succeeded',{'id':'pi_123'})
        assert post_event(c,refund).status_code==200
        assert post_event(c,success).status_code==200
        state=c.get('/orders/order_123').json()
        assert state['status']=='refunded' and state['fulfillment_count']==0

def test_partial_refund_amounts_are_consistent(tmp_path):
    with fresh_client(tmp_path) as c:
        post_event(c,event('evt_s','payment_intent.succeeded',{'id':'pi_123'}))
        post_event(c,event('evt_r','charge.refunded',{'id':'ch_1','payment_intent':'pi_123','amount_refunded':2500}))
        state=c.get('/orders/order_123').json()
        assert (state['status'],state['amount_refunded'],state['amount_remaining'])==('partially_refunded',2500,7500)

def test_invalid_signature_is_rejected(tmp_path):
    with fresh_client(tmp_path) as c:
        r=c.post('/webhook',json=event('evt','payment_intent.succeeded',{'id':'pi_123'}),headers={'X-Prototype-Signature':'bad'})
        assert r.status_code==400

def test_faulty_mode_exposes_duplicate_fulfilment(tmp_path):
    with fresh_client(tmp_path,mode='faulty') as c:
        for eid in ('evt_1','evt_2'):
            post_event(c,event(eid,'payment_intent.succeeded',{'id':'pi_123'}))
        state=c.get('/orders/order_123').json()
        assert state['fulfillment_count']==2

def test_all_scenario_json_files_are_valid():
    from app.external_verifier import load_json, validate_scenario
    for path in (ROOT/'scenarios').glob('*.json'):
        validate_scenario(load_json(path), str(path))

def test_retry_exhaustion_is_representable_as_failed_scenario():
    from app.external_verifier import failed_scenario_result
    import httpx
    request = httpx.Request('POST', 'http://localhost/webhook')
    response = httpx.Response(500, request=request)
    error = httpx.HTTPStatusError('server error', request=request, response=response)
    result = failed_scenario_result('http://localhost', {'name': 'test'}, {'name': 'retry_exhaustion'}, error)
    assert result['passed'] is False
    assert result['scenario'] == 'retry_exhaustion'
    assert result['checks']['execution']['passed'] is False
    assert 'HTTP 500' in result['error']

def test_failed_scenario_report_contains_execution_error(tmp_path):
    from app.external_verifier import failed_scenario_result, write_report
    import httpx
    request = httpx.Request('POST', 'http://localhost/webhook')
    response = httpx.Response(503, request=request)
    error = httpx.HTTPStatusError('unavailable', request=request, response=response)
    result = failed_scenario_result('http://localhost', {'name': 'test'}, {'name': 'persistent_503'}, error)
    json_path, md_path = write_report([result], tmp_path)
    report = json.loads(json_path.read_text())
    assert report['failed_count'] == 1 and report['passed'] is False
    assert 'persistent_503' in md_path.read_text()
    assert 'HTTP 503' in md_path.read_text()
