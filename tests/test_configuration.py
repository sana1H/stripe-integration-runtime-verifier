from pathlib import Path
from app.external_verifier import load_json, validate_adapter, validate_scenario
ROOT=Path(__file__).resolve().parents[1]

def test_adapters_validate():
    for p in (ROOT/'adapters').glob('*.json'):
        validate_adapter(load_json(p))

def test_scenarios_validate():
    for p in (ROOT/'scenarios').glob('*.json'):
        validate_scenario(load_json(p), str(p))
