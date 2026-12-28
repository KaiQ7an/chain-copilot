"""Independent historical DataCo ablation. No server or legacy evaluator mutation."""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import time
from pathlib import Path

import numpy as np

from src.reasoning import cvar_ablation_support as cv
from src.reasoning import isolation_ablation_support as iso
from src.reasoning import remediation_ablation_support as rem

POLICIES = {
    'A': 'no intervention; no reservations',
    'B': 'arrival-order business rule A,B,D,E,C,F; no reservations',
    'C': 'global descending marginal objective savings greedy; no reservations',
    'D': 'CP-SAT daily assignment; no reservations',
    'E': 'train-only historical-mean demand forecast; deterministic reservation MILP; CP-SAT recourse',
    'F': '64 train scenarios risk-neutral two-stage stochastic MILP; CP-SAT recourse',
    'G': 'same 64 scenarios mean/CVaR MILP; validation-selected alpha; CP-SAT recourse',
}


def usage(queue, chosen):
    slots = {a: 0 for a in rem.ACTION_CODES}
    reserved = {a: 0 for a in rem.ACTION_CODES}
    budget = kg = reskg = 0.0
    sup = mgr = 0
    for order, opt in zip(queue, chosen, strict=True):
        if opt is None:
            continue
        ac = opt['action_code']
        slots[ac] += 1
        is_res = opt['option_id'].endswith('_RESERVED')
        reserved[ac] += int(is_res)
        budget += float(opt['extra_cost_usd'])
        sup += opt['approval_authority'] == 'Shift Supervisor'
        mgr += opt['approval_authority'] == 'Regional Ops Manager'
        if ac == 'F':
            kg += float(order['chargeable_weight_kg'])
            if is_res:
                reskg += float(order['chargeable_weight_kg'])
    return slots, reserved, budget, kg, reskg, sup, mgr


def feasible(queue, chosen, pools):
    slots, reserved, budget, kg, reskg, sup, mgr = usage(queue, chosen)
    return (all(slots[a] <= pools['total_slots'][a] for a in slots)
            and all(reserved[a] <= pools['reserved_slots'][a] for a in slots)
            and all(slots[a] - reserved[a] <= pools['unreserved_slots'][a] for a in ('C', 'F'))
            and budget <= pools['daily_remediation_budget_usd'] + 1e-7
            and kg <= pools['total_air_kg_cap'] + 1e-7
            and reskg <= pools['reserved_air_kg_cap'] + 1e-7
            and sup <= pools['max_supervisor_approvals']
            and mgr <= pools['max_manager_approvals'])


def heuristic(queue, options, pools, *, business=False):
    chosen = [None] * len(queue)
    if business:
        rank = {a: i for i, a in enumerate(('A', 'B', 'D', 'E', 'C', 'F'))}
        candidates = [(i, opt) for i in sorted(range(len(queue)), key=lambda i: (
            queue[i]['order_hour'], str(queue[i]['order_id'])))
            for opt in sorted(options[i], key=lambda o: (rank[o['action_code']], o['option_id']))]
    else:
        candidates = []
        for i, opts in enumerate(options):
            unfulfilled = (queue[i]['selling_rate'] * rem.UNFULFILLED_PENALTY_FACTOR[
                queue[i]['customer_priority']] + 50.0)
            candidates.extend((i, o) for o in opts if o['solver_obj_cost_usd'] < unfulfilled)
        candidates.sort(key=lambda pair: (
            pair[1]['solver_obj_cost_usd'] - (queue[pair[0]]['selling_rate'] *
                rem.UNFULFILLED_PENALTY_FACTOR[queue[pair[0]]['customer_priority']] + 50.0),
            str(queue[pair[0]]['order_id']), pair[1]['option_id']))
    for i, opt in candidates:
        if chosen[i] is not None:
            continue
        chosen[i] = opt
        if not feasible(queue, chosen, pools):
            chosen[i] = None
    assert feasible(queue, chosen, pools)
    return chosen, 'BUSINESS_RULE' if business else 'GREEDY_MARGINAL_SAVINGS'


def mean_forecast(ensemble):
    """A single deterministic expected-value scenario, estimated from train only.

    No learned-model claim: intercept-only historical mean of nominal training
    scenario demands and class costs; future demand is never read.
    """
    rows = [s for s in ensemble if s['regime'] == 'nominal']
    if not rows:
        raise ValueError('No nominal training observations')
    out = dict(rows[0])
    for key, value in out.items():
        if key in ('sm', 'lg'):
            out[key] = np.mean([s[key] for s in rows], axis=0).tolist()
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            out[key] = float(np.mean([s[key] for s in rows]))
    out.update(scenario_idx=0, day='train-only-mean-forecast', cancelled=False)
    return [out]


def check_result(result):
    actions = result['remediation_actions']
    pools = result['carrier_capacity']['remediation_pools']
    chosen = [{'action_code': a['action_code'], 'option_id': a['action_code'] + ('_RESERVED' if a['used_prebooked_buffer'] and a['action_code'] in ('C', 'F') else ''),
               'extra_cost_usd': a['extra_cost_usd'], 'approval_authority': a['approval_authority']}
              for a in actions]
    # Records retain reserved option IDs; reject missing ones when reservations exist.
    assert feasible(actions, chosen, pools), result['day']
    capacity = result['carrier_capacity']
    assert all(v >= 0 for v in capacity['remaining_slots'].values())
    assert all(v >= -1e-7 for v in capacity['remaining_cbm'].values())
    acc = result['accounting']
    assert acc['total_orders'] == acc['normal_count'] + acc['remediated_count'] + acc['unresolved_count']
    assert abs(acc['total_cost_usd'] - sum(acc[k] for k in (
        'total_buying_cost_usd', 'total_remediation_cost_usd', 'total_sla_penalty_usd',
        'total_unresolved_penalty_usd', 'reservation_cost_usd'))) < .011
    ids = [o['order_id'] for group in ('normal_allocation', 'remediation_actions', 'unresolved_orders')
           for o in result[group]]
    assert len(ids) == len(set(ids))


def evaluate(orders, shocks, scenario, policy, opt=None):
    rows = []
    started = time.perf_counter()
    original = rem._solve_exceptions_heuristic
    if policy in ('B', 'C'):
        rem._solve_exceptions_heuristic = lambda q, o, p: heuristic(q, o, p, business=policy == 'B')
    try:
        for day, day_orders in sorted(orders.items()):
            result = rem.solve_day_remediation(
                day, day_orders, policy_mode='no_remediation' if policy == 'A' else (
                    'heuristic' if policy in ('B', 'C') else 'optimal'), solver_backend='cp_sat',
                prebooked_buffers=opt['optimal_buffers'] if opt else None,
                reservation_cost_usd=opt['upfront_reservation_cost_per_day_usd'] if opt else 0,
                **cv._day_shock_kwargs(scenario, shocks[day]))
            check_result(result)
            rows.append({'day': day, 'status': result['solver_status'], **result['accounting']})
    finally:
        rem._solve_exceptions_heuristic = original
    costs = [r['total_cost_usd'] for r in rows]
    revenue = sum(r['total_selling_revenue_usd'] for r in rows)
    total = sum(costs)
    n = sum(r['total_orders'] for r in rows)
    return {'daily': rows, 'total_cost_usd': round(total, 2),
            **cv.compute_tail_risk_metrics(costs),
            'daily_loss_cvar95_usd': cv.compute_discrete_cvar95(costs),
            'fulfilled_order_ratio': 1 - sum(r['unresolved_count'] for r in rows) / n,
            'net_gross_profit_usd': round(revenue - total, 2),
            'net_gross_margin_pct': (revenue - total) / revenue * 100,
            'evaluation_seconds': time.perf_counter() - started,
            'prebooked_buffers': opt['optimal_buffers'] if opt else {},
            'constraints_checked_days': len(rows)}


def paired(matrix):
    out = {}
    for left, right in itertools.combinations(POLICIES, 2):
        a, b = matrix[left]['daily'], matrix[right]['daily']
        assert [r['day'] for r in a] == [r['day'] for r in b]
        for x, y in zip(a, b, strict=True):
            assert x['total_orders'] == y['total_orders']
            assert x['total_selling_revenue_usd'] == y['total_selling_revenue_usd']
        delta = np.array([y['total_cost_usd'] - x['total_cost_usd'] for x, y in zip(a, b, strict=True)])
        out[f'{right}-{left}'] = {
            'mean_daily_cost_delta_usd': float(delta.mean()),
            'total_cost_delta_usd': round(float(delta.sum()), 2),
            'days_lower_cost': int((delta < -.005).sum()),
            'days_equal_cost': int((abs(delta) <= .005).sum()),
            'days_higher_cost': int((delta > .005).sum()),
            'fulfillment_delta_pp': (matrix[right]['fulfilled_order_ratio'] - matrix[left]['fulfilled_order_ratio']) * 100,
            'margin_delta_pp': matrix[right]['net_gross_margin_pct'] - matrix[left]['net_gross_margin_pct'],
            'daily_loss_cvar95_delta_usd': matrix[right]['daily_loss_cvar95_usd'] - matrix[left]['daily_loss_cvar95_usd'],
            'cost_delta_by_day': dict(zip([r['day'] for r in a], delta.tolist(), strict=True))}
    return out


def lock_ablation(root, raw):
    lock = iso.lock_policy(root, raw, n_scenarios=64, backend='cp_sat')
    forecast_ensemble = mean_forecast(lock['ensemble'])
    forecast = cv.optimize_cvar_buffers(alpha=0, scenario_ensemble=forecast_ensemble, seed=2026)
    return lock, forecast_ensemble, forecast


def run(root, raw):
    started = time.perf_counter()
    lock, forecast_ensemble, forecast = lock_ablation(root, raw)
    prepare_seconds = time.perf_counter() - started
    # All bookings, forecast and alpha locked before first test access.
    test = iso.interior(iso.read_split(root, 'test'))
    for frame in (lock['train'], lock['validation_frame']):
        iso.check_separation(frame, test)
    orders = iso.panel(test, lock['rates'])
    shocks = iso.stress_draws(list(orders), 2028)
    options = {'E': forecast, 'F': lock['candidates'][0], 'G': lock['selected']}
    matrix = {}
    for scenario in cv.STRESS_SCENARIOS:
        matrix[scenario] = {p: evaluate(orders, shocks, scenario, p, options.get(p)) for p in POLICIES}
        print(scenario, {p: round(c['mean_total_cost_usd'], 2) for p, c in matrix[scenario].items()}, flush=True)
    return {'base_commit': '95a77d0', 'scope': 'public DataCo retrospective reanalysis',
            'policies': POLICIES, 'seeds': iso.SEEDS, 'alpha_grid': iso.ALPHAS,
            'selection_criterion': iso.CRITERION, 'selected_alpha': lock['selected']['alpha'],
            'splits': {'train': iso.split_summary(lock['train']),
                       'validation': iso.split_summary(lock['validation_frame']), 'test': iso.split_summary(test)},
            'source_sha256': {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                              for p in [raw, *(root / f'{n}.csv' for n in ('train', 'val', 'test'))]},
            'optimization_source_days': sorted({s['day'] for s in lock['ensemble']}),
            'ensemble_sha256': hashlib.sha256(json.dumps(lock['ensemble'], sort_keys=True).encode()).hexdigest(),
            'forecast_ensemble': forecast_ensemble, 'bookings': options,
            'validation': lock['validation'], 'test_shocks': shocks,
            'preparation_seconds': prepare_seconds, 'runtime_seconds': time.perf_counter() - started,
            'matrix': matrix, 'paired_differences': {s: paired(m) for s, m in matrix.items()},
            'limitations': ['Synthetic business costs and capacities, not enterprise results',
                           'daily batch decisions know all same-day orders, not an online arrival experiment',
                           'daily loss means total operating cost, not negative profit',
                           'E uses a historical mean forecast, not a fitted external ML model',
                           'F/G stage-one class-aggregate MILP differs from detailed CP-SAT recourse',
                           'E/F/G buy extra capacity with reported fees; D has zero bookings; not a pure solver comparison',
                           'cross-scenario volume differs; no cross-scenario paired inference',
                           'CP-SAT deterministic time limit .25 and .5% gap; feasible does not mean proven optimal',
                           'descriptive paired differences, no causal or significance claim']}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--processed', type=Path, required=True)
    p.add_argument('--raw', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args()
    report = run(args.processed, args.raw)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
