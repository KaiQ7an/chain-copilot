"""Behavioral tests of independent policy algorithms and replay invariants."""
import copy

import pytest

from eval import policy_ablation as ab


def fixtures():
    queue = [{'order_id': str(i), 'order_hour': i, 'selling_rate': sale,
              'customer_priority': 'P3_STANDARD', 'chargeable_weight_kg': 1}
             for i, sale in enumerate((10, 1000))]
    pools = {'total_slots': dict.fromkeys('ABCDEF', 0),
             'reserved_slots': dict.fromkeys('ABCDEF', 0),
             'unreserved_slots': dict.fromkeys('ABCDEF', 0),
             'daily_remediation_budget_usd': 10, 'total_air_kg_cap': 0,
             'reserved_air_kg_cap': 0, 'max_supervisor_approvals': 0,
             'max_manager_approvals': 0}
    pools['total_slots']['A'] = pools['unreserved_slots']['A'] = 1
    option = {'action_code': 'A', 'option_id': 'A', 'extra_cost_usd': 1,
              'solver_obj_cost_usd': 1, 'approval_authority': 'Ops Specialist (Auto)'}
    return queue, [[dict(option)], [dict(option)]], pools


def test_business_and_greedy_are_distinct_algorithms():
    q, o, p = fixtures()
    business, _ = ab.heuristic(q, o, p, business=True)
    greedy, _ = ab.heuristic(q, o, p)
    assert business[0] and business[1] is None
    assert greedy[0] is None and greedy[1]
    assert ab.feasible(q, business, p) and ab.feasible(q, greedy, p)


def test_constraints_reject_budget_and_capacity():
    q, o, p = fixtures()
    assert not ab.feasible(q, [o[0][0], o[1][0]], p)
    p['daily_remediation_budget_usd'] = 0
    assert ab.heuristic(q, o, p)[0] == [None, None]


def test_forecast_is_train_mean_and_never_mutates_source():
    rows = [{'regime': 'nominal', 'n_small': 2, 'cancelled': False, 'sm': [2, 4]},
            {'regime': 'nominal', 'n_small': 6, 'cancelled': False, 'sm': [4, 8]},
            {'regime': 'tail', 'n_small': 100, 'cancelled': True, 'sm': [100, 100]}]
    before = copy.deepcopy(rows)
    f = ab.mean_forecast(rows)[0]
    assert f['n_small'] == 4 and f['sm'] == [3, 6]
    assert rows == before


def test_cp_sat_replay_and_constraints():
    q, o, p = fixtures()
    for opt in o:
        opt[0]['sla_penalty_usd'] = 0
    a = ab.rem._solve_exceptions_cp_sat(q, o, p)
    b = ab.rem._solve_exceptions_cp_sat(q, o, p)
    assert a == b
    assert a[0][0] is None and a[0][1]
    assert ab.feasible(q, a[0], p)


def test_paired_rejects_mismatched_days():
    matrix = {p: {'daily': [{'day': 'x'}]} for p in ab.POLICIES}
    matrix['B']['daily'][0]['day'] = 'y'
    with pytest.raises(AssertionError):
        ab.paired(matrix)


def test_enrichment_ignores_post_order_labels():
    import os
    from pathlib import Path

    from src.reasoning import isolation_ablation_support as iso

    root, raw = os.environ.get('CVAR_PUBLIC_PROCESSED'), os.environ.get('CVAR_PUBLIC_RAW')
    if not root or not raw:
        pytest.skip('Existing public DataCo paths required')
    train = iso.interior(iso.read_split(Path(root), 'train'))
    rates = iso.fit_rates(train, Path(raw))
    row = train.iloc[0].to_dict()
    before = ab.rem.enrich_order(row, rates)
    for key in ('Days for shipping (real)', 'Delivery Status', 'Late_delivery_risk',
                'shipping_date', 'delay_days', 'late', 'target', 'Order Profit Per Order'):
        row[key] = 'forbidden-future-label'
    assert ab.rem.enrich_order(row, rates) == before
