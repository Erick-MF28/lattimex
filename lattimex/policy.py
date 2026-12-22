"""Opciones de diagnóstico de 2.1. El reloj y los validadores siempre se aplican."""
SWITCHES = ("width", "lateral", "reassign", "warm_start", "local_shift", "reinsert", "mixed_reinsert", "load_first", "shared_mixed", "defer_mixed",
            "turn", "closing", "persist", "shift_core", "relieve")
# El reloj compartido entre unidades sigue apagado: retrasaba el primer acomodo sin ganar despachos.
APAGADAS = ("shared_mixed",)


def options(value=None):
    if value is None:
        value = {}
    if not isinstance(value, dict) or set(value) - set(SWITCHES) or any(type(v) is not bool for v in value.values()):
        raise ValueError("adaptive admite sólo opciones booleanas de " + ", ".join(SWITCHES))
    return {name: value.get(name, name not in APAGADAS) for name in SWITCHES}
