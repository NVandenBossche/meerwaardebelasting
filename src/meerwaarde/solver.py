"""Zoekt met OR-Tools (CP-SAT) welke verkoop-en-terugkoop het gezin het meeste oplevert.

Beslissing: hoeveel hele stuks verkoop je per positie, waarna je ze meteen terugkoopt.

Maximaliseer
    kans x 10% x (winst die je nu vastklikt)       belasting die je later uitspaart
  + kans x 10% x (extra vrijstelling volgend jaar)  vervalt als je dit jaar meer dan 1.000 euro gebruikt
  - 10% x (belastbaar deel dit jaar)
  - beurstaks, makelaarskosten en spread, telkens voor verkoop én terugkoop
  - een kleine drempel per order, zodat je geen vijf orders plaatst om één euro te besparen

Onder de voorwaarden
  - FIFO: een lot komt pas aan bod als alle oudere loten van die positie op zijn;
  - winst en verlies gaan naar de partner(s) die eigenaar zijn;
  - ook als de koers nog `margin` stijgt, blijft elke partner binnen de vrijstelling.

CP-SAT rekent met gehele getallen. Winst ronden we naar boven af, zodat een afronding nooit tot een plan boven de
vrijstelling leidt. Het resultaat wordt daarna exact herrekend met de
gewone belastingregels, los van de solver.
"""
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from itertools import accumulate

from ortools.sat.python import cp_model

from .ledger import Lot, consume
from .models import Ownership
from .tob import tob_amount
from .tax import YEAR_2026, Assessment, TaxYear, assess, next_year_supplement, shares

UNITS = 10_000  # stuks tot op 4 decimalen
MONEY = 10_000  # euro per stuk tot op 4 decimalen
WEIGHT = 10_000
CENT = Decimal("0.01")


@dataclass
class Candidate:
    account: str
    instrument: str
    ownership: Ownership
    price: Decimal  # huidige koers in euro
    lots: list[Lot]  # oudste eerst
    tob: Decimal
    fixed_fee: Decimal = Decimal(0)  # per order
    percent_fee: Decimal = Decimal(0)  # deel van het orderbedrag


@dataclass(frozen=True)
class Settings:
    likelihood: Decimal = Decimal("0.75")  # kans dat je deze winst later wél belast zou zien
    margin: Decimal = Decimal("0.005")  # koersstijging tot aan de uitvoering die we opvangen
    spread: Decimal = Decimal("0.0005")  # halve spread per verrichting
    effort: Decimal = Decimal(0)  # zoveel moet een extra order minstens opleveren, in euro
    on: date = date(2026, 12, 31)


@dataclass
class Order:
    account: str
    instrument: str
    quantity: int
    price: Decimal
    amount: Decimal
    gain: Decimal
    tob: Decimal  # beurstaks, één keer voor de verkoop en nog eens voor de terugkoop
    costs: Decimal
    parts: list[tuple[Lot, Decimal]]

    @property
    def locked(self) -> Decimal:
        """Winst die je later niet meer belast ziet; minder dan `gain` als een hogere historische prijs vervalt."""
        return sum((taken * lot.locked_per_unit(self.price) for lot, taken in self.parts), Decimal(0))


@dataclass
class Plan:
    orders: list[Order]
    before: tuple[Assessment, Assessment]
    after: tuple[Assessment, Assessment]
    costs: Decimal
    saving: Decimal  # belasting die je later uitspaart als deze winst anders belast zou zijn
    lost_supplement: Decimal  # waarde van de extra vrijstelling die je volgend jaar misloopt
    value: Decimal  # waarde van de doelfunctie
    break_even: Decimal | None  # kans vanaf waar de verrichting loont
    proven: bool  # False: de tijd was op voor bewezen was dat er niets beters bestaat


Realised = list[tuple[Ownership, Decimal]]


def optimise(candidates: list[Candidate], realised: Realised, settings: Settings = Settings(),
             year: TaxYear = YEAR_2026) -> Plan:
    candidates = [c for c in candidates if c.price > 0 and sum(lot.quantity for lot in c.lots) >= 1]
    quantities, proven = _solve(candidates, realised, settings, year) if candidates else ([], True)
    return _evaluate(candidates, quantities, realised, settings, year, proven)


def _solve(candidates, realised, settings, year) -> tuple[list[int], bool]:
    model = cp_model.CpModel()
    scale = UNITS * MONEY * 2  # alle bedragen in deze eenheid; x2 omdat een aandeel 1/2 kan zijn

    def money(amount: Decimal) -> int:
        return int((amount * scale).to_integral_value(ROUND_CEILING))

    net = [money(sum((shares(o)[p] * g for o, g in realised), Decimal(0))) for p in (0, 1)]
    ceiling = [max(money(year.exemption), value) for value in net]
    net, stressed, objective = [[n] for n in net], [[n] for n in net], []
    future = int(settings.likelihood * year.rate * WEIGHT)
    largest = money(sum((sum(l.quantity for l in c.lots) * c.price for c in candidates), Decimal(0))
                    + sum((abs(g) for _, g in realised), Decimal(0)) + year.exemption)
    quantities = []

    for index, c in enumerate(candidates):
        # Rond de grenzen tussen de loten af en niet elk lot: anders verdwijnt een heel stuk uit kleine restjes.
        exact = [end * UNITS for end in accumulate(lot.quantity for lot in c.lots)]
        ends = [int(end.to_integral_value(ROUND_FLOOR)) for end in exact]
        sizes = [end - start for start, end in zip([0, *ends], ends)]
        quantity = model.new_int_var(0, sum(sizes) // UNITS, f"aantal_{index}")
        used = model.new_bool_var(f"order_{index}")
        model.add(quantity <= (sum(sizes) // UNITS) * used)
        model.add(quantity >= used)
        previous, taken = None, []
        for number, size in enumerate(sizes):
            part = model.new_int_var(0, size, f"lot_{index}_{number}")
            if previous is not None:
                emptied = model.new_bool_var(f"leeg_{index}_{number}")
                model.add(previous[0] >= previous[1] * emptied)
                model.add(part <= size * emptied)
            previous = (part, size)
            taken.append(part)
        model.add(sum(taken) == quantity * UNITS)

        higher = c.price * (1 + settings.margin)
        gains = [lot.gain_per_unit(higher, settings.on) for lot in c.lots]
        missed = sum(((cut - end) / UNITS * max(Decimal(0), gain - following)
                      for cut, end, gain, following in zip(exact, ends, gains, gains[1:])), Decimal(0))
        for person, share in enumerate(shares(c.ownership)):
            if not share:
                continue
            for part, lot in zip(taken, c.lots):
                net[person].append(part * _per_unit(lot.gain_per_unit(c.price, settings.on), share))
                stressed[person].append(part * _per_unit(lot.gain_per_unit(higher, settings.on), share))
            stressed[person].append(used * money(missed * share))
        for part, lot in zip(taken, c.lots):
            objective.append(future * part * _per_unit(lot.locked_per_unit(c.price), Decimal(1)))
        variable = 2 * c.price * (c.tob + c.percent_fee + settings.spread)
        objective.append(-WEIGHT * (quantity * money(variable) + used * money(2 * c.fixed_fee + settings.effort)))
        quantities.append(quantity)

    for person in (0, 1):
        model.add(sum(stressed[person]) <= ceiling[person])
        taxable = model.new_int_var(0, largest, f"belastbaar_{person}")
        model.add(taxable >= sum(net[person]) - money(year.exemption))
        positive = model.new_int_var(0, largest, f"gebruikt_{person}")
        model.add_max_equality(positive, [0, sum(net[person])])
        supplement = model.new_int_var(0, money(year.supplement), f"extra_{person}")
        model.add_max_equality(supplement, [0, money(year.supplement) - positive])
        objective += [-int(year.rate * WEIGHT) * taxable, future * supplement]

    model.maximize(sum(objective))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 20
    solver.parameters.random_seed = 1
    status = solver.solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(f"De solver vond geen oplossing ({solver.status_name(status)}).")
    return [solver.value(q) for q in quantities], status == cp_model.OPTIMAL


def _per_unit(gain: Decimal, share: Decimal) -> int:
    return int((gain * share * MONEY * 2).to_integral_value(ROUND_CEILING))


def _evaluate(candidates, quantities, realised, settings, year, proven) -> Plan:
    orders, results = [], list(realised)
    for c, quantity in zip(candidates, quantities):
        if not quantity:
            continue
        lots = [Lot(lot.quantity, lot.cost, lot.acquired, lot.historical) for lot in c.lots]
        gain, parts = consume(lots, Decimal(quantity), c.price, settings.on)
        amount = quantity * c.price
        tob = tob_amount(amount, c.tob)  # met plafond; het model hierboven rekent zonder, dus hoogstens te voorzichtig
        costs = 2 * (tob + amount * (c.percent_fee + settings.spread) + c.fixed_fee)
        orders.append(Order(c.account, c.instrument, quantity, c.price, amount, gain, tob, costs.quantize(CENT), parts))
        results.append((c.ownership, gain))

    def people(items):
        return tuple(assess([shares(o)[p] * g for o, g in items if shares(o)[p]], year) for p in (0, 1))

    before, after = people(realised), people(results)
    supplement = [sum((next_year_supplement(a.exempt, year) for a in state), Decimal(0)) for state in (before, after)]
    costs = sum((o.costs for o in orders), Decimal(0))
    saving = sum((o.locked for o in orders), Decimal(0)) * year.rate
    lost = (supplement[0] - supplement[1]) * year.rate
    tax = sum(a.tax for a in after)
    extra_tax = tax - sum(a.tax for a in before)
    value = settings.likelihood * (saving + supplement[1] * year.rate) - costs - tax
    break_even = (costs + extra_tax) / (saving - lost) if orders and saving > lost else None
    return Plan(orders, before, after, costs, saving.quantize(CENT), lost.quantize(CENT), value, break_even, proven)
