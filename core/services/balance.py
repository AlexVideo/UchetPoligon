from __future__ import annotations

from collections import deque
from decimal import Decimal, ROUND_HALF_UP
import math

from core.db.dao import Database, ValidationError
from core.models.balance import BalanceLink, BalanceScenarioResult, BalanceWell


INFLUENCE_MODELS = {
    "linear": "Линейная",
    "inverse_square": "Обратно-квадратичная",
    "smoothstep": "Плавная S-образная",
}

ACCEPTABLE_TOTAL_DEVIATION_M3H = 0.5
ACCEPTABLE_WELL_DEVIATION_M3H = 0.2
ACCEPTABLE_MIN_COVERAGE_PERCENT = 97.5


def _units(value: float | int | Decimal) -> int:
    return int(
        (Decimal(str(value)) * Decimal("10")).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )


def _value(units: int) -> float:
    return units / 10.0


def _well_label(well: BalanceWell) -> str:
    return (
        f"{well.block_no} / {well.well_no}"
        if well.block_no else well.well_no
    )


def _balanced_units(debit_units: int, coefficient: float) -> int:
    value = Decimal(debit_units) * Decimal(str(coefficient))
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def influence_weight(distance_m: float, radius_m: float, model: str) -> float:
    if radius_m <= 0 or distance_m > radius_m:
        return 0.0
    ratio = max(0.0, min(1.0, distance_m / radius_m))
    if model == "linear":
        return max(0.0, 1.0 - ratio)
    if model == "inverse_square":
        # Смещение 10 % радиуса исключает сингулярность в одной точке.
        offset = max(radius_m * 0.10, 0.1)
        raw = 1.0 / ((distance_m + offset) ** 2)
        edge = 1.0 / ((radius_m + offset) ** 2)
        return max(0.0, raw - edge)
    if model == "smoothstep":
        return max(0.0, 1.0 - 3.0 * ratio**2 + 2.0 * ratio**3)
    raise ValidationError(f"Неизвестная модель влияния: {model}")


def build_links(
    pumps: list[BalanceWell],
    injectors: list[BalanceWell],
    radius_m: float,
    model: str,
) -> list[BalanceLink]:
    links: list[BalanceLink] = []
    for injector in injectors:
        for pump in pumps:
            distance = math.hypot(injector.x - pump.x, injector.y - pump.y)
            weight = influence_weight(distance, radius_m, model)
            if weight > 0:
                links.append(
                    BalanceLink(
                        injector_id=injector.id,
                        pump_id=pump.id,
                        distance_m=distance,
                        weight=weight,
                    )
                )
    return links


def _apply_acceptable_tolerance(result: BalanceScenarioResult) -> None:
    if result.status != "infeasible" or not result.pumps:
        return
    maximum_well_deviation = max(
        abs(row["required_injection_m3h"] - row["supplied_m3h"])
        for row in result.pumps
    )
    minimum_coverage = min(
        float(row["coverage_percent"]) for row in result.pumps
    )
    if (
        result.deficit_m3h <= ACCEPTABLE_TOTAL_DEVIATION_M3H + 1e-9
        and result.unused_injection_m3h
        <= ACCEPTABLE_TOTAL_DEVIATION_M3H + 1e-9
        and maximum_well_deviation
        <= ACCEPTABLE_WELL_DEVIATION_M3H + 1e-9
        and minimum_coverage >= ACCEPTABLE_MIN_COVERAGE_PERCENT
    ):
        result.status = "acceptable"
        result.message = (
            "Расчёт выполнен: баланс находится в допустимом отклонении "
            f"(дефицит {result.deficit_m3h:.1f} м³/ч, минимальная "
            f"обеспеченность {minimum_coverage:.1f} %)"
        )


def _append_volume_risk(result: BalanceScenarioResult) -> None:
    """Показать физический небаланс закачки и откачки, даже при 100 % покрытия."""
    difference = round(result.total_injection_m3h - result.total_pump_m3h, 1)
    if difference > ACCEPTABLE_WELL_DEVIATION_M3H:
        result.warnings.append(
            f"Закачка выше откачки на {difference:.1f} м³/ч: возможен выход "
            "раствора за контур и вынос металла"
        )
    elif difference < -ACCEPTABLE_WELL_DEVIATION_M3H:
        result.warnings.append(
            f"Откачка выше закачки на {abs(difference):.1f} м³/ч: возможен "
            "подток воды из-за контура и разубоживание раствора"
        )


def _weighted_split(total: int, weighted_ids: list[tuple[int, float]]) -> dict[int, int]:
    if total <= 0 or not weighted_ids:
        return {item_id: 0 for item_id, _weight in weighted_ids}
    weight_sum = sum(max(weight, 0.0) for _item_id, weight in weighted_ids)
    if weight_sum <= 0:
        return {item_id: 0 for item_id, _weight in weighted_ids}
    exact = [
        (item_id, total * max(weight, 0.0) / weight_sum, weight)
        for item_id, weight in weighted_ids
    ]
    result = {item_id: int(amount) for item_id, amount, _weight in exact}
    remainder = total - sum(result.values())
    order = sorted(
        exact,
        key=lambda row: (row[1] - int(row[1]), row[2], -row[0]),
        reverse=True,
    )
    for item_id, _amount, _weight in order[:remainder]:
        result[item_id] += 1
    return result


class _FlowEdge:
    __slots__ = ("to", "reverse", "capacity", "original")

    def __init__(self, to: int, reverse: int, capacity: int):
        self.to = to
        self.reverse = reverse
        self.capacity = capacity
        self.original = capacity


class _Dinic:
    def __init__(self, size: int):
        self.graph: list[list[_FlowEdge]] = [[] for _ in range(size)]

    def add_edge(self, source: int, target: int, capacity: int) -> _FlowEdge:
        forward = _FlowEdge(target, len(self.graph[target]), capacity)
        backward = _FlowEdge(source, len(self.graph[source]), 0)
        self.graph[source].append(forward)
        self.graph[target].append(backward)
        return forward

    def max_flow(self, source: int, sink: int) -> int:
        total = 0
        while True:
            level = [-1] * len(self.graph)
            level[source] = 0
            queue = deque([source])
            while queue:
                node = queue.popleft()
                for edge in self.graph[node]:
                    if edge.capacity > 0 and level[edge.to] < 0:
                        level[edge.to] = level[node] + 1
                        queue.append(edge.to)
            if level[sink] < 0:
                return total
            position = [0] * len(self.graph)

            def send(node: int, amount: int) -> int:
                if node == sink:
                    return amount
                while position[node] < len(self.graph[node]):
                    edge = self.graph[node][position[node]]
                    if edge.capacity > 0 and level[edge.to] == level[node] + 1:
                        moved = send(edge.to, min(amount, edge.capacity))
                        if moved:
                            edge.capacity -= moved
                            self.graph[edge.to][edge.reverse].capacity += moved
                            return moved
                    position[node] += 1
                return 0

            while True:
                moved = send(source, 10**12)
                if not moved:
                    break
                total += moved


def _flow_allocate(
    injector_caps: dict[int, int],
    pump_demands: dict[int, int],
    links: list[BalanceLink],
) -> tuple[int, dict[tuple[int, int], int]]:
    injector_ids = sorted(injector_caps)
    pump_ids = sorted(pump_demands)
    source = 0
    injector_node = {item_id: index + 1 for index, item_id in enumerate(injector_ids)}
    pump_offset = 1 + len(injector_ids)
    pump_node = {item_id: pump_offset + index for index, item_id in enumerate(pump_ids)}
    sink = pump_offset + len(pump_ids)
    network = _Dinic(sink + 1)
    for injector_id in injector_ids:
        network.add_edge(source, injector_node[injector_id], injector_caps[injector_id])
    link_edges: dict[tuple[int, int], _FlowEdge] = {}
    by_injector: dict[int, list[BalanceLink]] = {}
    for link in links:
        by_injector.setdefault(link.injector_id, []).append(link)
    total_demand = sum(pump_demands.values())
    for injector_id in injector_ids:
        for link in sorted(
            by_injector.get(injector_id, []),
            key=lambda item: (item.weight, -item.distance_m),
            reverse=True,
        ):
            link_edges[(link.injector_id, link.pump_id)] = network.add_edge(
                injector_node[link.injector_id],
                pump_node[link.pump_id],
                total_demand,
            )
    for pump_id in pump_ids:
        network.add_edge(pump_node[pump_id], sink, pump_demands[pump_id])
    moved = network.max_flow(source, sink)
    allocation = {
        key: edge.original - edge.capacity
        for key, edge in link_edges.items()
        if edge.original != edge.capacity
    }
    return moved, allocation


def _reverse_exact_debits(
    desired_supply: dict[int, int],
    total_available: int,
    coefficient: float,
    max_debits: dict[int, int | None] | None = None,
) -> tuple[dict[int, int], dict[int, int]] | None:
    """Подобрать десятые дебита, сумма потребностей которых точна.

    Небольшая динамическая программа нужна из-за ROUND_HALF_UP: иногда
    уменьшение одного дебита на 0,1 меняет потребность сразу на 0,2, а
    комбинация увеличения одной и уменьшения другой скважины даёт точную сумму.
    """

    pump_ids = sorted(desired_supply)
    initial_debits: dict[int, int] = {}
    initial_needs: dict[int, int] = {}
    for pump_id in pump_ids:
        debit = int(
            (
                Decimal(desired_supply[pump_id]) / Decimal(str(coefficient))
            ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        )
        maximum = (max_debits or {}).get(pump_id)
        if maximum is not None:
            debit = min(debit, maximum)
        initial_debits[pump_id] = debit
        initial_needs[pump_id] = _balanced_units(debit, coefficient)

    target_change = total_available - sum(initial_needs.values())
    if target_change == 0:
        return initial_debits, initial_needs

    # Ищем только небольшие поправки относительно ближайшего дебита.
    # Размер пространства теперь зависит от ошибки округления, а не от общего
    # расхода полигона, поэтому алгоритм одинаково работает для 10 и 600 скважин.
    for debit_window, extra_bound in ((3, 12), (10, 40)):
        bound = abs(target_change) + extra_bound
        costs: dict[int, int] = {0: 0}
        parents: list[dict[int, tuple[int, int, int]]] = []
        for pump_id in pump_ids:
            initial_debit = initial_debits[pump_id]
            initial_need = initial_needs[pump_id]
            maximum = (max_debits or {}).get(pump_id)
            upper = initial_debit + debit_window
            if maximum is not None:
                upper = min(upper, maximum)
            options: dict[int, tuple[int, int]] = {}
            for debit in range(
                max(0, initial_debit - debit_window),
                upper + 1,
            ):
                need = _balanced_units(debit, coefficient)
                change = need - initial_need
                option_cost = (need - desired_supply[pump_id]) ** 2
                previous = options.get(change)
                if previous is None or option_cost < previous[1]:
                    options[change] = (debit, option_cost)
            next_costs: dict[int, int] = {}
            parent: dict[int, tuple[int, int, int]] = {}
            for accumulated, cost in costs.items():
                for change, (debit, option_cost) in options.items():
                    new_change = accumulated + change
                    if abs(new_change) > bound:
                        continue
                    new_cost = cost + option_cost
                    if (
                        new_change not in next_costs
                        or new_cost < next_costs[new_change]
                    ):
                        next_costs[new_change] = new_cost
                        parent[new_change] = (accumulated, debit, initial_need + change)
            costs = next_costs
            parents.append(parent)
            if not costs:
                break
        if target_change not in costs:
            continue
        selected_debits: dict[int, int] = {}
        selected_needs: dict[int, int] = {}
        change = target_change
        for index in range(len(pump_ids) - 1, -1, -1):
            previous_change, debit, need = parents[index][change]
            pump_id = pump_ids[index]
            selected_debits[pump_id] = debit
            selected_needs[pump_id] = need
            change = previous_change
        return selected_debits, selected_needs
    return None


def _proportional_forward_allocation(
    injector_caps: dict[int, int],
    pump_demands: dict[int, int],
    links: list[BalanceLink],
) -> dict[tuple[int, int], int] | None:
    by_pump: dict[int, list[BalanceLink]] = {}
    for link in links:
        by_pump.setdefault(link.pump_id, []).append(link)
    if any(
        demand > 0 and not by_pump.get(pump_id)
        for pump_id, demand in pump_demands.items()
    ):
        return None
    allocation: dict[tuple[int, int], int] = {}
    for pump_id, demand in pump_demands.items():
        split = _weighted_split(
            demand,
            [
                (link.injector_id, link.weight)
                for link in by_pump.get(pump_id, [])
            ],
        )
        for injector_id, amount in split.items():
            allocation[(injector_id, pump_id)] = amount
    totals = {
        injector_id: sum(
            amount
            for (current_id, _pump_id), amount in allocation.items()
            if current_id == injector_id
        )
        for injector_id in injector_caps
    }
    if all(totals[item_id] <= injector_caps[item_id] for item_id in injector_caps):
        return allocation

    # При ограничениях распределяем десятые циклически. Критерий
    # weight/(already_allocated+1) сохраняет пропорции влияния, а скважины
    # с меньшим числом доступных связей обслуживаются первыми.
    allocation = {}
    remaining_demand = dict(pump_demands)
    remaining_cap = dict(injector_caps)
    while any(value > 0 for value in remaining_demand.values()):
        active_pumps = [
            pump_id for pump_id, amount in remaining_demand.items() if amount > 0
        ]
        active_pumps.sort(
            key=lambda pump_id: (
                sum(
                    1
                    for link in by_pump.get(pump_id, [])
                    if remaining_cap.get(link.injector_id, 0) > 0
                ),
                pump_id,
            )
        )
        progress = False
        for pump_id in active_pumps:
            candidates = [
                link
                for link in by_pump.get(pump_id, [])
                if remaining_cap.get(link.injector_id, 0) > 0
            ]
            if not candidates:
                continue
            selected = max(
                candidates,
                key=lambda link: (
                    link.weight
                    / (allocation.get((link.injector_id, pump_id), 0) + 1),
                    link.weight,
                    -link.injector_id,
                ),
            )
            key = (selected.injector_id, pump_id)
            allocation[key] = allocation.get(key, 0) + 1
            remaining_demand[pump_id] -= 1
            remaining_cap[selected.injector_id] -= 1
            progress = True
        if not progress:
            return None
    return allocation


def allocate_weighted_limited(
    injector_caps: dict[int, int],
    pump_demands: dict[int, int],
    links: list[BalanceLink],
) -> tuple[int, dict[tuple[int, int], int]]:
    """Распределить фактическую закачку по весам, не превышая потребности ПР."""
    by_pump: dict[int, list[BalanceLink]] = {}
    for link in links:
        by_pump.setdefault(link.pump_id, []).append(link)
    allocation: dict[tuple[int, int], int] = {}
    remaining_demand = dict(pump_demands)
    remaining_cap = dict(injector_caps)
    while any(value > 0 for value in remaining_demand.values()):
        active_pumps = [
            pump_id for pump_id, amount in remaining_demand.items() if amount > 0
        ]
        active_pumps.sort(
            key=lambda pump_id: (
                sum(
                    1
                    for link in by_pump.get(pump_id, [])
                    if remaining_cap.get(link.injector_id, 0) > 0
                ),
                pump_id,
            )
        )
        progress = False
        for pump_id in active_pumps:
            candidates = [
                link
                for link in by_pump.get(pump_id, [])
                if remaining_cap.get(link.injector_id, 0) > 0
            ]
            if not candidates:
                continue
            selected = max(
                candidates,
                key=lambda link: (
                    link.weight
                    / (allocation.get((link.injector_id, pump_id), 0) + 1),
                    link.weight,
                    -link.injector_id,
                ),
            )
            key = (selected.injector_id, pump_id)
            allocation[key] = allocation.get(key, 0) + 1
            remaining_demand[pump_id] -= 1
            remaining_cap[selected.injector_id] -= 1
            progress = True
        if not progress:
            break
    return sum(allocation.values()), allocation


class BalanceCalculator:
    def __init__(
        self,
        pumps: list[BalanceWell],
        injectors: list[BalanceWell],
        radius_m: float,
        balance_coefficient: float,
    ):
        if radius_m <= 0:
            raise ValidationError("Радиус влияния должен быть больше нуля")
        if balance_coefficient <= 0:
            raise ValidationError("Коэффициент баланса должен быть больше нуля")
        self.pumps = pumps
        self.injectors = injectors
        self.radius_m = float(radius_m)
        self.balance_coefficient = float(balance_coefficient)

    def all_scenarios(self, uniform_debit_m3h: float) -> list[BalanceScenarioResult]:
        results = []
        for model in INFLUENCE_MODELS:
            results.append(self.forward(model, uniform_debit_m3h=None))
        for model in INFLUENCE_MODELS:
            results.append(self.reverse(model))
        for model in INFLUENCE_MODELS:
            results.append(self.forward(model, uniform_debit_m3h=uniform_debit_m3h))
        return results

    def forward(
        self, model: str, uniform_debit_m3h: float | None
    ) -> BalanceScenarioResult:
        uniform = uniform_debit_m3h is not None
        direction = "uniform" if uniform else "forward"
        title_prefix = "Единый дебит" if uniform else "Закачные по откачным"
        result = BalanceScenarioResult(
            key=f"{direction}_{model}",
            title=f"{title_prefix} — {INFLUENCE_MODELS[model]}",
            direction=direction,
            influence_model=model,
            status="ok",
            message="Все откачные обеспечены на 100 %",
        )
        links = build_links(self.pumps, self.injectors, self.radius_m, model)
        pump_debits = {
            pump.id: min(
                _units(uniform_debit_m3h if uniform else pump.fact_m3h),
                (
                    _units(pump.max_current_m3h)
                    if pump.max_current_m3h is not None
                    else _units(uniform_debit_m3h if uniform else pump.fact_m3h)
                ),
            )
            for pump in self.pumps
        }
        demands = {
            pump_id: _balanced_units(debit, self.balance_coefficient)
            for pump_id, debit in pump_debits.items()
        }
        total_demand = sum(demands.values())
        caps = {
            injector.id: (
                _units(injector.max_current_m3h)
                if injector.max_current_m3h is not None
                else total_demand
            )
            for injector in self.injectors
        }
        allocation = _proportional_forward_allocation(caps, demands, links)
        moved = total_demand
        if allocation is None:
            moved, allocation = _flow_allocate(caps, demands, links)
        supplied = {
            pump.id: sum(
                amount
                for (injector_id, pump_id), amount in allocation.items()
                if pump_id == pump.id
            )
            for pump in self.pumps
        }
        injector_values = {
            injector.id: sum(
                amount
                for (injector_id, _pump_id), amount in allocation.items()
                if injector_id == injector.id
            )
            for injector in self.injectors
        }
        deficit = total_demand - moved
        if deficit:
            result.status = "infeasible"
            result.message = (
                f"Точный баланс невозможен: не хватает {_value(deficit):.1f} м³/ч"
            )
        link_lookup = {(link.injector_id, link.pump_id): link for link in links}
        result.links = [
            {
                "injector_id": injector_id,
                "pump_id": pump_id,
                "flow_m3h": _value(amount),
                "distance_m": round(link_lookup[(injector_id, pump_id)].distance_m, 1),
                "weight": link_lookup[(injector_id, pump_id)].weight,
            }
            for (injector_id, pump_id), amount in sorted(allocation.items())
            if amount
        ]
        for pump in self.pumps:
            demand = demands[pump.id]
            actual = supplied[pump.id]
            result.pumps.append(
                {
                    "id": pump.id,
                    "well_no": pump.well_no,
                    "block_no": pump.block_no,
                    "fact_m3h": round(pump.fact_m3h, 1),
                    "max_current_m3h": (
                        round(pump.max_current_m3h, 1)
                        if pump.max_current_m3h is not None else None
                    ),
                    "debit_m3h": _value(pump_debits[pump.id]),
                    "required_injection_m3h": _value(demand),
                    "supplied_m3h": _value(actual),
                    "coverage_percent": 100.0 if actual == demand else (
                        round(actual / demand * 100, 1) if demand else 100.0
                    ),
                    "deficit_m3h": _value(max(0, demand - actual)),
                    "at_limit": bool(
                        pump.max_current_m3h is not None
                        and pump_debits[pump.id] >= _units(pump.max_current_m3h)
                    ),
                }
            )
            base_debit = _units(uniform_debit_m3h if uniform else pump.fact_m3h)
            if pump_debits[pump.id] < base_debit:
                result.warnings.append(
                    f"ПР {_well_label(pump)}: дебит ограничен до "
                    f"{_value(pump_debits[pump.id]):.1f} м³/ч"
                )
            if demand and not any(link.pump_id == pump.id for link in links):
                result.warnings.append(
                    f"ПР {_well_label(pump)}: нет закачных в радиусе влияния"
                )
        for injector in self.injectors:
            current = injector_values[injector.id]
            limit = (
                _units(injector.max_current_m3h)
                if injector.max_current_m3h is not None else None
            )
            result.injectors.append(
                {
                    "id": injector.id,
                    "well_no": injector.well_no,
                    "block_no": injector.block_no,
                    "fact_m3h": round(injector.fact_m3h, 1),
                    "regulation_m3h": (
                        round(injector.regulation_m3h, 1)
                        if injector.regulation_m3h is not None else None
                    ),
                    "max_current_m3h": (
                        _value(limit) if limit is not None else None
                    ),
                    "calculated_m3h": _value(current),
                    "at_limit": bool(limit is not None and current >= limit),
                }
            )
        result.total_pump_m3h = _value(sum(pump_debits.values()))
        result.total_required_injection_m3h = _value(total_demand)
        result.total_injection_m3h = _value(sum(injector_values.values()))
        result.deficit_m3h = _value(deficit)
        _append_volume_risk(result)
        _apply_acceptable_tolerance(result)
        return result

    def reverse(self, model: str) -> BalanceScenarioResult:
        result = BalanceScenarioResult(
            key=f"reverse_{model}",
            title=f"Откачные по закачным — {INFLUENCE_MODELS[model]}",
            direction="reverse",
            influence_model=model,
            status="ok",
            message="Дебиты рассчитаны с обеспеченностью 100 %",
        )
        links = build_links(self.pumps, self.injectors, self.radius_m, model)
        by_injector: dict[int, list[BalanceLink]] = {}
        for link in links:
            by_injector.setdefault(link.injector_id, []).append(link)
        proportional_allocation: dict[tuple[int, int], int] = {}
        unused = 0
        injector_units = {
            item.id: min(
                _units(item.fact_m3h),
                (
                    _units(item.max_current_m3h)
                    if item.max_current_m3h is not None else _units(item.fact_m3h)
                ),
            )
            for item in self.injectors
        }
        for injector in self.injectors:
            related = by_injector.get(injector.id, [])
            if not related:
                unused += injector_units[injector.id]
                if injector_units[injector.id]:
                    result.warnings.append(
                        f"ВР {_well_label(injector)}: "
                        "нет откачных в радиусе влияния"
                    )
                continue
            split = _weighted_split(
                injector_units[injector.id],
                [(link.pump_id, link.weight) for link in related],
            )
            for pump_id, amount in split.items():
                proportional_allocation[(injector.id, pump_id)] = amount
        desired_supply = {
            pump.id: sum(
                amount
                for (_injector_id, pump_id), amount in proportional_allocation.items()
                if pump_id == pump.id
            )
            for pump in self.pumps
        }
        total_available = sum(injector_units.values()) - unused
        max_debits = {
            pump.id: (
                _units(pump.max_current_m3h)
                if pump.max_current_m3h is not None else None
            )
            for pump in self.pumps
        }
        exact = _reverse_exact_debits(
            desired_supply, total_available, self.balance_coefficient, max_debits
        )
        if exact is None:
            pump_debits = {
                pump.id: min(
                    int(
                        (
                            Decimal(desired_supply[pump.id])
                            / Decimal(str(self.balance_coefficient))
                        ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
                    ),
                    (
                        max_debits[pump.id]
                        if max_debits[pump.id] is not None
                        else 10**12
                    ),
                )
                for pump in self.pumps
            }
            demands = {
                pump.id: _balanced_units(
                    pump_debits[pump.id], self.balance_coefficient
                )
                for pump in self.pumps
            }
        else:
            pump_debits, demands = exact
        moved, allocation = _flow_allocate(injector_units, demands, links)
        supplied = {
            pump.id: sum(
                amount
                for (_injector_id, pump_id), amount in allocation.items()
                if pump_id == pump.id
            )
            for pump in self.pumps
        }
        rounding_mismatch = abs(total_available - sum(demands.values()))
        topology_mismatch = max(0, sum(demands.values()) - moved)
        exact_mismatch = rounding_mismatch + topology_mismatch
        if exact_mismatch:
            result.status = "infeasible"
            result.message = (
                "Точный баланс невозможен при шаге 0,1 м³/ч и заданном "
                f"коэффициенте; расхождение {_value(exact_mismatch):.1f} м³/ч"
            )
        link_lookup = {(link.injector_id, link.pump_id): link for link in links}
        result.links = [
            {
                "injector_id": injector_id,
                "pump_id": pump_id,
                "flow_m3h": _value(amount),
                "distance_m": round(link_lookup[(injector_id, pump_id)].distance_m, 1),
                "weight": link_lookup[(injector_id, pump_id)].weight,
            }
            for (injector_id, pump_id), amount in sorted(allocation.items())
            if amount
        ]
        for pump in self.pumps:
            debit = pump_debits[pump.id]
            required = demands[pump.id]
            supply = supplied[pump.id]
            result.pumps.append(
                {
                    "id": pump.id,
                    "well_no": pump.well_no,
                    "block_no": pump.block_no,
                    "fact_m3h": round(pump.fact_m3h, 1),
                    "max_current_m3h": (
                        round(pump.max_current_m3h, 1)
                        if pump.max_current_m3h is not None else None
                    ),
                    "debit_m3h": _value(debit),
                    "required_injection_m3h": _value(required),
                    "supplied_m3h": _value(supply),
                    "coverage_percent": 100.0 if supply == required else (
                        round(supply / required * 100, 1) if required else 100.0
                    ),
                    "deficit_m3h": _value(max(0, required - supply)),
                    "at_limit": bool(
                        pump.max_current_m3h is not None
                        and debit >= _units(pump.max_current_m3h)
                    ),
                }
            )
        for injector in self.injectors:
            result.injectors.append(
                {
                    "id": injector.id,
                    "well_no": injector.well_no,
                    "block_no": injector.block_no,
                    "fact_m3h": round(injector.fact_m3h, 1),
                    "regulation_m3h": (
                        round(injector.regulation_m3h, 1)
                        if injector.regulation_m3h is not None else None
                    ),
                    "max_current_m3h": (
                        round(injector.max_current_m3h, 1)
                        if injector.max_current_m3h is not None else None
                    ),
                    "calculated_m3h": _value(injector_units[injector.id]),
                    "at_limit": False,
                }
            )
        result.total_pump_m3h = _value(sum(pump_debits.values()))
        result.total_required_injection_m3h = _value(
            sum(_balanced_units(value, self.balance_coefficient) for value in pump_debits.values())
        )
        result.total_injection_m3h = _value(moved)
        result.unused_injection_m3h = _value(
            sum(injector_units.values()) - moved
        )
        result.deficit_m3h = _value(topology_mismatch)
        _append_volume_risk(result)
        _apply_acceptable_tolerance(result)
        return result


class BalanceService:
    def __init__(self, db: Database):
        self.db = db

    def latest_closed_date(self) -> str | None:
        with self.db.connect() as con:
            row = con.execute(
                """
                SELECT MAX(date) AS date
                FROM daily_summaries
                WHERE status='approved'
                """
            ).fetchone()
        return row["date"] if row and row["date"] else None

    def load_wells(self, day: str | None = None) -> dict:
        day = day or self.latest_closed_date()
        if not day:
            return {
                "date": None, "pumps": [], "injectors": [],
                "missing_coordinates": [], "missing_readings": [],
            }
        with self.db.connect() as con:
            rows = list(con.execute(
                """
                SELECT w.id,w.well_no,w.coord_x,w.coord_y,b.block_no,
                       COALESCE(
                         (SELECT h.mode FROM well_mode_history h
                          WHERE h.well_id=w.id AND h.date_from<=?
                            AND (h.date_to IS NULL OR h.date_to>=?)
                          ORDER BY h.date_from DESC,h.id DESC LIMIT 1),
                         NULLIF(w.current_mode,''),w.type
                       ) AS mode,
                       dr.daily_pr_debit_m3h,
                       dr.daily_vr_injectivity_m3h,
                       CASE
                         WHEN COALESCE(dr.pr_hours,0)-COALESCE(dr.pr_downtime_h,0)>0
                         THEN MAX(COALESCE(dr.pr_counter_curr,0)
                                  -COALESCE(dr.pr_counter_prev_eff,0),0)
                              /(COALESCE(dr.pr_hours,0)-COALESCE(dr.pr_downtime_h,0))
                       END AS calculated_pr,
                       CASE
                         WHEN COALESCE(dr.vr_hours,0)-COALESCE(dr.vr_downtime_h,0)>0
                         THEN COALESCE(dr.vr_volume_m3,0)
                              /(COALESCE(dr.vr_hours,0)-COALESCE(dr.vr_downtime_h,0))
                       END AS calculated_vr,
                       dwr.target_m3h AS regulation_m3h,
                       limits.max_injectivity_m3h,
                       pump_limits.max_debit_m3h
                FROM wells w
                JOIN blocks b ON b.id=w.block_id
                LEFT JOIN daily_readings dr ON dr.well_id=w.id AND dr.date=?
                LEFT JOIN daily_well_regulations dwr
                  ON dwr.well_id=w.id AND dwr.date=?
                LEFT JOIN injector_capacity_limits limits ON limits.well_id=w.id
                LEFT JOIN pump_capacity_limits pump_limits
                  ON pump_limits.well_id=w.id
                WHERE w.status='active'
                ORDER BY b.dashboard_order,b.block_no,w.well_no
                """,
                (day, day, day, day),
            ))
        pumps: list[BalanceWell] = []
        injectors: list[BalanceWell] = []
        missing_coordinates = []
        missing_readings = []
        for row in rows:
            if row["mode"] not in ("PR", "VR"):
                continue
            if row["coord_x"] is None or row["coord_y"] is None:
                missing_coordinates.append(
                    f"{row['block_no']} / {row['well_no']} ({row['mode']})"
                )
                continue
            if row["mode"] == "PR":
                fact = (
                    row["daily_pr_debit_m3h"]
                    if row["daily_pr_debit_m3h"] is not None
                    else row["calculated_pr"]
                )
            else:
                fact = (
                    row["daily_vr_injectivity_m3h"]
                    if row["daily_vr_injectivity_m3h"] is not None
                    else row["calculated_vr"]
                )
            if fact is None:
                missing_readings.append(
                    f"{row['block_no']} / {row['well_no']} ({row['mode']})"
                )
                continue
            item = BalanceWell(
                id=int(row["id"]),
                well_no=row["well_no"],
                kind=row["mode"],
                x=float(row["coord_x"]),
                y=float(row["coord_y"]),
                fact_m3h=_value(_units(fact)),
                block_no=row["block_no"],
                regulation_m3h=(
                    float(row["regulation_m3h"])
                    if row["regulation_m3h"] is not None else None
                ),
                max_current_m3h=(
                    float(
                        row["max_debit_m3h"]
                        if row["mode"] == "PR"
                        else row["max_injectivity_m3h"]
                    )
                    if (
                        row["max_debit_m3h"]
                        if row["mode"] == "PR"
                        else row["max_injectivity_m3h"]
                    ) is not None else None
                ),
            )
            (pumps if row["mode"] == "PR" else injectors).append(item)
        return {
            "date": day,
            "pumps": pumps,
            "injectors": injectors,
            "missing_coordinates": missing_coordinates,
            "missing_readings": missing_readings,
        }

    def calculate_all(
        self, radius_m: float, balance_coefficient: float, uniform_debit_m3h: float
    ) -> tuple[dict, list[BalanceScenarioResult]]:
        data = self.load_wells()
        if not data["date"]:
            raise ValidationError("Нет закрытых суток со статусом «Утверждено»")
        if not data["pumps"]:
            raise ValidationError("Нет откачных скважин с координатами и суточным дебитом")
        if not data["injectors"]:
            raise ValidationError("Нет закачных скважин с координатами и приемистостью")
        calculator = BalanceCalculator(
            data["pumps"], data["injectors"], radius_m, balance_coefficient
        )
        return data, calculator.all_scenarios(uniform_debit_m3h)

    def calculate_one(
        self,
        scenario_key: str,
        radius_m: float,
        balance_coefficient: float,
        uniform_debit_m3h: float,
    ) -> tuple[dict, BalanceScenarioResult]:
        data = self.load_wells()
        if not data["date"]:
            raise ValidationError("Нет закрытых суток со статусом «Утверждено»")
        if not data["pumps"]:
            raise ValidationError("Нет откачных скважин с координатами и суточным дебитом")
        if not data["injectors"]:
            raise ValidationError("Нет закачных скважин с координатами и приемистостью")
        try:
            direction, model = scenario_key.split("_", 1)
        except ValueError as error:
            raise ValidationError("Неизвестный сценарий расчёта") from error
        if model not in INFLUENCE_MODELS:
            raise ValidationError("Неизвестная модель влияния")
        calculator = BalanceCalculator(
            data["pumps"], data["injectors"], radius_m, balance_coefficient
        )
        if direction == "forward":
            result = calculator.forward(model, uniform_debit_m3h=None)
        elif direction == "reverse":
            result = calculator.reverse(model)
        elif direction == "uniform":
            result = calculator.forward(model, uniform_debit_m3h=uniform_debit_m3h)
        else:
            raise ValidationError("Неизвестное направление расчёта")
        return data, result

    def save_limit(self, well_id: int, max_injectivity_m3h: float | None) -> None:
        with self.db.connect() as con:
            well = con.execute(
                """
                SELECT COALESCE(NULLIF(current_mode,''),type) AS mode
                FROM wells WHERE id=? AND status='active'
                """,
                (well_id,),
            ).fetchone()
            if not well or well["mode"] != "VR":
                raise ValidationError("Ограничение можно задать только действующей ВР")
            if max_injectivity_m3h is None:
                con.execute(
                    "DELETE FROM injector_capacity_limits WHERE well_id=?", (well_id,)
                )
                return
            value = _value(_units(max_injectivity_m3h))
            if value < 0:
                raise ValidationError("Максимальная приемистость не может быть отрицательной")
            con.execute(
                """
                INSERT INTO injector_capacity_limits(
                    well_id,max_injectivity_m3h,updated_at
                ) VALUES (?,?,CURRENT_TIMESTAMP)
                ON CONFLICT(well_id) DO UPDATE SET
                    max_injectivity_m3h=excluded.max_injectivity_m3h,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (well_id, value),
            )

    def save_pump_limit(self, well_id: int, max_debit_m3h: float | None) -> None:
        with self.db.connect() as con:
            well = con.execute(
                """
                SELECT COALESCE(NULLIF(current_mode,''),type) AS mode
                FROM wells WHERE id=? AND status='active'
                """,
                (well_id,),
            ).fetchone()
            if not well or well["mode"] != "PR":
                raise ValidationError("Ограничение можно задать только действующей ПР")
            if max_debit_m3h is None:
                con.execute(
                    "DELETE FROM pump_capacity_limits WHERE well_id=?", (well_id,)
                )
                return
            value = _value(_units(max_debit_m3h))
            if value < 0:
                raise ValidationError("Максимальный дебит не может быть отрицательным")
            con.execute(
                """
                INSERT INTO pump_capacity_limits(
                    well_id,max_debit_m3h,updated_at
                ) VALUES (?,?,CURRENT_TIMESTAMP)
                ON CONFLICT(well_id) DO UPDATE SET
                    max_debit_m3h=excluded.max_debit_m3h,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (well_id, value),
            )
