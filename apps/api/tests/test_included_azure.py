"""Institutional Azure provider: closed by default, one hard budget for the whole period, optional Gemini fallback."""
import asyncio
from datetime import date, datetime, timedelta, timezone
import json

import httpx
import pytest
from fastapi import HTTPException
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from conftest import engine
from educrea_api.config import Settings
from educrea_api.models import AiBudgetAlert, AiUsage
from educrea_api.services.ai import included
from educrea_api.services.ai.providers.base import ProviderError
from educrea_api.services.ai.providers.compatible import CompatibleProvider
from test_included_ai import Stub, account, request_body

KEY = 'institutional-azure-test'
URL = 'https://example.openai.azure.com/openai/v1'


@pytest.fixture
def settings(monkeypatch):
    today = datetime.now(timezone.utc).date()
    s = Settings(_env_file=None, free_ai_enabled=True, free_ai_primary_provider='azure',
                 azure_api_key=SecretStr(KEY), azure_model='educrea-text', azure_base_url=URL,
                 azure_input_cost_per_million='1', azure_output_cost_per_million='2',
                 azure_total_budget_usd='50', azure_budget_start=today - timedelta(days=60),
                 azure_budget_end=today + timedelta(days=30),
                 free_ai_global_daily_budget_usd='10', free_ai_global_monthly_budget_usd='100')
    monkeypatch.setattr(included, 'get_settings', lambda: s)
    return s


def with_gemini(settings, fallback=True):
    settings.gemini_api_key = SecretStr('institutional-gemini-test')
    settings.gemini_model = 'gemini-test'
    settings.free_ai_azure_fallback_to_gemini = fallback


def spend(db, user_id, micro_usd, days_ago=0):
    created = datetime.now(timezone.utc) - timedelta(days=days_ago)
    db.add(AiUsage(user_id=user_id, provider='azure', model='educrea-text', mode='included',
                   period_key=created.strftime('%Y-%m'), reserved_tokens=0, reserved_cost_microusd=micro_usd,
                   actual_cost_microusd=micro_usd, actual_credits=0, status='completed', created_at=created))
    db.commit()


def generate(client, headers, project, task='general'):
    return client.post(f'/api/projects/{project}/ai/proposals', headers=headers, json=request_body(task))


def test_defaults_keep_azure_closed():
    s = Settings(_env_file=None, azure_budget_start='', azure_budget_end='')
    assert s.azure_budget_start is None and s.azure_total_budget_usd == '0'
    assert not s.free_ai_azure_fallback_to_gemini


@pytest.mark.parametrize('field,value', [
    ('azure_enabled', False), ('azure_api_key', None), ('azure_model', ''), ('azure_total_budget_usd', '0'),
    ('azure_input_cost_per_million', '0'), ('azure_output_cost_per_million', '0'),
    ('azure_budget_start', None), ('azure_budget_end', None), ('azure_budget_start', date(2999, 1, 1)),
    ('azure_reasoning_effort', 'extreme'),
    ('azure_base_url', ''), ('azure_base_url', URL.replace('https', 'http')),
    ('azure_base_url', 'https://example.openai.azure.com'), ('azure_base_url', URL + '?api-version=1'),
    ('azure_base_url', 'https://openai.azure.com.attacker.test/openai/v1')])
def test_route_requires_complete_safe_configuration(settings, field, value):
    assert included.route('azure').endpoint == URL + '/chat/completions'
    setattr(settings, field, value)
    with pytest.raises(HTTPException) as error:
        included.route('azure')
    assert error.value.status_code == 503


def test_end_date_is_exclusive(settings):
    settings.azure_budget_end = datetime.now(timezone.utc).date()
    with pytest.raises(HTTPException):
        included.route('azure')


def test_generation_hides_provider_and_records_cost(client, settings, monkeypatch):
    headers, project, _ = account(client)
    monkeypatch.setattr(included, 'adapter', lambda plan: Stub())
    for task in ('general', 'code'):
        response = generate(client, headers, project, task)
        assert response.status_code == 201, response.text
        assert 'azure' not in response.text.lower() and KEY not in response.text
    assert 'azure' not in client.get('/api/ai/included').text.lower()
    with Session(engine) as db:
        rows = list(db.scalars(select(AiUsage)))
        assert [(r.provider, r.actual_cost_microusd) for r in rows] == [('azure', 200)] * 2
        assert included.metrics(db)['azure_total_spent_microusd'] == 400


def test_total_budget_counts_previous_months_and_blocks(client, settings, monkeypatch):
    headers, project, user_id = account(client)
    calls = []
    monkeypatch.setattr(included, 'adapter', lambda plan: calls.append(plan.provider) or Stub())
    with Session(engine) as db:
        spend(db, user_id, 20_000_000, days_ago=90)  # before the period: ignored
        spend(db, user_id, 49_999_999, days_ago=45)  # another calendar month: counts
        assert included.azure_spent(db) == 49_999_999
    assert generate(client, headers, project).status_code == 503
    assert calls == []
    settings.azure_total_budget_usd = '60'
    assert generate(client, headers, project).status_code == 201


def test_exhausted_budget_is_reported_as_unavailable(client, settings):
    _, _, user_id = account(client)
    with Session(engine) as db:
        assert included.summary(db, user_id)['available'] is True
        spend(db, user_id, 50_000_000, days_ago=45)
        assert included.summary(db, user_id)['available'] is False
        with_gemini(settings, fallback=False)
        assert included.summary(db, user_id)['available'] is False
        settings.free_ai_azure_fallback_to_gemini = True
        assert included.summary(db, user_id)['available'] is True


def test_total_budget_alerts_once_per_threshold(client, settings):
    _, _, user_id = account(client)
    key = settings.azure_budget_start.strftime('AZ%y-%m')
    with Session(engine) as db:
        spend(db, user_id, 45_000_000, days_ago=45)
        for _ in range(2):
            included.alert(db, included.now_utc())
            db.commit()
        assert sorted(a.threshold for a in db.scalars(select(AiBudgetAlert).where(
            AiBudgetAlert.period_key == key))) == [50, 75, 90]


@pytest.mark.parametrize('cause', ['budget', 'monthly', 'expired', 'saturated'])
@pytest.mark.parametrize('fallback', [True, False])
def test_gemini_fallback_is_opt_in(client, settings, monkeypatch, cause, fallback):
    headers, project, user_id = account(client)
    with_gemini(settings, fallback)
    # The task role is unavailable, so only the declared fallback can serve the request.
    seen = []

    class Saturated(Stub):
        async def generate(self, *args):
            raise ProviderError('private upstream detail', 429)

    def adapter(plan):
        seen.append(plan.provider)
        return Saturated() if plan.provider == 'azure' else Stub()
    monkeypatch.setattr(included, 'adapter', adapter)
    if cause == 'budget':
        with Session(engine) as db:
            spend(db, user_id, 50_000_000, days_ago=45)
    elif cause == 'monthly':
        settings.free_ai_global_monthly_budget_usd = '0'
    elif cause == 'expired':
        settings.azure_budget_end = settings.azure_budget_start + timedelta(days=1)
    response = generate(client, headers, project)
    attempted = ['azure'] if cause == 'saturated' else []
    assert seen == attempted + (['gemini'] if fallback else [])
    assert response.status_code == (201 if fallback else 503), response.text


def test_invalid_answers_and_user_quota_never_fall_back(client, settings, monkeypatch):
    headers, project, _ = account(client)
    with_gemini(settings)
    seen = []
    monkeypatch.setattr(included, 'adapter', lambda plan: seen.append(plan.provider) or Stub(text='not JSON'))
    assert generate(client, headers, project).status_code == 502
    settings.free_ai_monthly_credits = 0
    assert generate(client, headers, project).status_code == 429
    assert seen == ['azure']


def azure(handler, settings):
    plan = included.route('azure')
    provider = included.adapter(plan)
    provider.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return plan, provider


def test_request_shape_and_stream_with_empty_first_choices(settings):
    settings.azure_reasoning_effort = 'minimal'

    def handler(request):
        assert str(request.url) == URL + '/chat/completions'
        assert request.headers['api-key'] == KEY and 'Authorization' not in request.headers
        payload = json.loads(request.content)
        assert payload['model'] == 'educrea-text' and payload['reasoning_effort'] == 'minimal'
        assert payload['max_completion_tokens'] == settings.free_ai_max_output_tokens
        assert not {'max_tokens', 'temperature', 'thinking'} & set(payload)
        events = [{'choices': [], 'prompt_filter_results': []}, {'choices': [{'delta': {'content': '{}'}}]},
                  {'choices': [{'delta': {}, 'finish_reason': 'stop'}]},
                  {'choices': [], 'usage': {'prompt_tokens': 7, 'completion_tokens': 3}}]
        return httpx.Response(200, text=''.join(f'data: {json.dumps(e)}\n\n' for e in events) + 'data: [DONE]\n\n')

    async def run():
        plan, provider = azure(handler, settings)
        async with provider.client:
            chunks = [c async for c in provider.stream(plan.key, plan.model, 'Produce JSON')]
        assert ''.join(c.text for c in chunks) == '{}'
        assert chunks[-1].usage == {'input_tokens': 7, 'output_tokens': 3}
        assert KEY not in repr(plan)
    asyncio.run(run())


def test_other_providers_keep_bearer_header():
    assert CompatibleProvider('openai')._headers('k') == {'Authorization': 'Bearer k'}


@pytest.mark.parametrize('stage', ['prompt', 'answer'])
@pytest.mark.parametrize('streaming', [True, False])
def test_content_filter_asks_to_rephrase(client, settings, stage, streaming, monkeypatch):
    _, _, user_id = account(client)
    with_gemini(settings)

    def handler(_request):
        if stage == 'prompt':
            return httpx.Response(400, json={'error': {'code': 'content_filter', 'message': 'private detail'}})
        choice = {'finish_reason': 'content_filter', 'delta': {}, 'message': {'content': ''}}
        body = {'choices': [choice], 'usage': {'prompt_tokens': 10, 'completion_tokens': 0}}
        return httpx.Response(200, text=f'data: {json.dumps(body)}\n\n') if streaming else httpx.Response(200, json=body)

    async def run():
        _, provider = azure(handler, settings)
        monkeypatch.setattr(included, 'adapter', lambda plan: provider)
        async with provider.client:
            with Session(engine) as db:
                with pytest.raises(HTTPException) as error:
                    async for _ in included.run(db, user_id, 'qwen', 'JSON', lambda *a: None, streaming=streaming):
                        pass
                assert (error.value.status_code, error.value.detail) == (422, included.FILTERED)
                rows = list(db.scalars(select(AiUsage)))
                assert [(r.provider, r.status, r.actual_credits) for r in rows] == [('azure', 'failed', 0)]
                assert rows[0].actual_cost_microusd == (0 if stage == 'prompt' else 10)
    asyncio.run(run())


def test_public_notice_only_while_azure_is_the_active_primary(client, settings):
    settings.included_ai_credit_va = ' Frase de prova. '
    notice = client.get('/api/ai/included/notice')
    assert notice.status_code == 200  # no session needed
    assert notice.json() == {'provider': 'azure', 'gemini_fallback': False,
                             'credit': {'es': '', 'va': 'Frase de prova.', 'en': ''}}
    assert KEY not in notice.text and 'educrea-text' not in notice.text
    settings.free_ai_azure_fallback_to_gemini = True  # declared, but Gemini is not configured
    assert client.get('/api/ai/included/notice').json()['gemini_fallback'] is False
    with_gemini(settings)
    assert client.get('/api/ai/included/notice').json()['gemini_fallback'] is True
    settings.free_ai_primary_provider = 'gemini'
    assert client.get('/api/ai/included/notice').json() is None
    settings.free_ai_primary_provider = 'azure'
    settings.azure_budget_end = datetime.now(timezone.utc).date()
    assert client.get('/api/ai/included/notice').json() is None


@pytest.mark.parametrize('effort,error,calls', [
    ('high', ProviderError('cut', 502, truncated=True, usage={'input_tokens': 10, 'output_tokens': 16000}), [None, 'low']),
    ('high', ProviderError('late', 504, consumed_unknown=True), [None, 'low']),
    ('high', ProviderError('bad', 502), [None]), ('high', ProviderError('busy', 429), [None]),
    ('', ProviderError('late', 504, consumed_unknown=True), [None]),
])
def test_answers_lost_to_long_reasoning_are_asked_again_once_with_little(client, settings, monkeypatch, effort, error, calls):
    headers, project, _ = account(client)
    settings.azure_reasoning_effort = effort
    efforts = []

    class Failing(Stub):
        async def generate(self, *args):
            raise error

    def adapter(plan):
        efforts.append(plan.reasoning_effort)
        return Failing() if len(efforts) == 1 else Stub()
    monkeypatch.setattr(included, 'adapter', adapter)
    response = generate(client, headers, project)
    assert efforts == calls
    assert (response.status_code == 201) == (len(calls) == 2), response.text
    with Session(engine) as db:
        rows = list(db.scalars(select(AiUsage)))
        assert len({row.request_id for row in rows}) == 1 and len(rows) == len(calls)
        assert not any(row.actual_credits for row in rows if row.status == 'failed')


@pytest.mark.parametrize('gemini', [False, True])
def test_no_budget_is_reported_or_served_by_the_fallback_also_with_much_reasoning(client, settings, monkeypatch, gemini):
    headers, project, user_id = account(client)
    settings.azure_reasoning_effort = 'high'
    if gemini:
        with_gemini(settings)
    with Session(engine) as db:
        spend(db, user_id, 50_000_000, days_ago=40)
    used = []
    monkeypatch.setattr(included, 'adapter', lambda plan: used.append(plan.provider) or Stub())
    response = generate(client, headers, project)
    assert (response.status_code, used) == ((201, ['gemini']) if gemini else (503, []))
