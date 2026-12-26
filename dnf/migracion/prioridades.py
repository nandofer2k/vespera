"""Recupera solo marcas de prioridad; no importa instrucciones ni propuestas."""
import json


def clave(original):
    if not isinstance(original, dict) or not isinstance(original.get("nombre"), str):
        raise ValueError("Registro de aplicación inválido.")
    return json.dumps(original, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def recuperar(plan_actual, guardado):
    """Unión de prioridades con coincidencia exacta del registro original completo."""
    if not isinstance(guardado, dict) or guardado.get("version") != "0.1-plan" or guardado.get("modo") != "solo_plan_sin_transferencia":
        raise ValueError("Selecciona el plan.json guardado desde las propuestas de aplicaciones.")
    apps = guardado.get("aplicaciones")
    if not isinstance(apps, list) or len(apps) > 10000:
        raise ValueError("Lista de aplicaciones inválida.")
    selected = set()
    for app in apps:
        if not isinstance(app, dict) or type(app.get("prioritaria")) is not bool:
            raise ValueError("Marca de prioridad inválida.")
        key = clave(app.get("original"))
        if app["prioritaria"]:
            selected.add(key)
    current = {clave(app["original"]) for app in plan_actual["aplicaciones"]}
    # Valida toda la entrada antes de modificar una sola marca.
    added = 0
    for app in plan_actual["aplicaciones"]:
        if clave(app["original"]) in selected and not app["prioritaria"]:
            app["prioritaria"] = True
            added += 1
    return {"agregadas": added, "coincidentes": len(current & selected),
            "sin_coincidencia": len(selected - current)}
