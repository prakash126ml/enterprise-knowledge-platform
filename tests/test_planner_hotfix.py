from types import SimpleNamespace
from knowledge_platform.assistant.agent import Agent, Investigation, planner_schema
from knowledge_platform.assistant.provider import OpenAIProvider
from knowledge_platform.contract import RELATIONS

D = 'project:banking:table:ledger-db:public:daily_balances'


def test_strict_schema(bank):
    schema = planner_schema(Investigation(bank).kinds)
    assert schema['additionalProperties'] is False
    assert set(schema['required']) == set(schema['properties'])
    assert set(schema['properties']['relation']['anyOf'][0]['enum']) == RELATIONS


def test_planner_repairs_invalid_direction(bank):
    class Fake:
        def __init__(self): self.calls = 0
        def plan_json(self, system, data, schema):
            self.calls += 1
            if self.calls == 1: return {'op':'neighbors','direction':'incoming'}
            assert data['validation_error'] == 'Invalid direction'
            return {'op':'neighbors','entity':D,'relation':'READS_FROM','edge_direction':'incoming','kind':'View'}
    ag = Agent(Investigation(bank, Fake()))
    state = {'question':'Which view reads daily balances?'}
    state.update(ag.planning(state))
    assert state['status'] == 'planned' and state['trace'] == ['plan','plan_retry']
    state.update(ag.execute(state))
    assert state['status'] == 'evidence' and state['facts'][0]['citations']


def test_planner_rejects_invalid_twice(bank):
    class Fake:
        def plan_json(self, *args): return {'op':'delete'}
    result = Agent(Investigation(bank, Fake())).planning({'question':'q'})
    assert result['status'] == 'invalid_plan' and result['trace'] == ['plan','plan_retry']
    assert result['plan'] == {}


def test_provider_uses_strict_format():
    calls = []
    def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(usage=None, choices=[SimpleNamespace(finish_reason='stop', message=SimpleNamespace(content='{"op":"search"}',refusal=None))])
    provider = OpenAIProvider.__new__(OpenAIProvider)
    provider.model = 'gpt-4.1-mini'; provider.usage = []
    provider.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    schema = planner_schema(['Table'])
    assert provider.plan_json('planner', {}, schema) == {'op':'search'}
    assert calls[0]['response_format']['json_schema']['strict'] is True
    assert calls[0]['response_format']['json_schema']['schema'] == schema
    provider.json('select', {})
    assert calls[1]['response_format'] == {'type':'json_object'}
