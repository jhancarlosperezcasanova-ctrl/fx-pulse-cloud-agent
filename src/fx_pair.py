"""Standard FX pair resolution and plain-Spanish action translation."""

from dataclasses import dataclass
from typing import Tuple

FX_QUOTE_PRIORITY = ["EUR", "GBP", "AUD", "NZD", "USD", "CAD", "CHF", "JPY"]
MAJOR_CURRENCIES = {"USD", "EUR", "GBP", "JPY", "CHF", "AUD", "CAD", "NZD"}


@dataclass(frozen=True)
class FXOrderPlan:
    pair_symbol: str
    base_currency: str
    quote_currency: str
    side: str          # "BUY" or "SELL"
    side_es: str       # "COMPRAR" or "VENDER"
    is_major_or_liquid: bool
    human_summary: str


def resolve_fx_order_plan(origen: str, destino: str) -> FXOrderPlan:
    """
    Translates a directional rotation (origen -> destino) into the exact broker
    symbol (e.g. 'EUR/USD' or 'USD/JPY') and side ('BUY'/'SELL').
    """
    if origen == destino:
        raise ValueError("La divisa origen y destino no pueden ser iguales.")

    def _rank(curr: str) -> Tuple[int, str]:
        if curr in FX_QUOTE_PRIORITY:
            return (FX_QUOTE_PRIORITY.index(curr), curr)
        return (len(FX_QUOTE_PRIORITY), curr)

    if _rank(destino) < _rank(origen):
        base, quote = destino, origen
        side, side_es = "BUY", "COMPRAR"
        explanation = (
            f"Presionar {side_es} ({side}) en {base}/{quote} para apostar a que "
            f"{destino} sube frente a {origen}."
        )
    else:
        base, quote = origen, destino
        side, side_es = "SELL", "VENDER"
        explanation = (
            f"Presionar {side_es} ({side}) en {base}/{quote} porque el par cotiza al revés "
            f"y ganas cuando {destino} se fortalece frente a {origen}."
        )

    symbol = f"{base}/{quote}"
    liquid = origen in MAJOR_CURRENCIES and destino in MAJOR_CURRENCIES
    return FXOrderPlan(
        pair_symbol=symbol,
        base_currency=base,
        quote_currency=quote,
        side=side,
        side_es=side_es,
        is_major_or_liquid=liquid,
        human_summary=explanation,
    )
