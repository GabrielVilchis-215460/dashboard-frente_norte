"""Referencia geográfica que comparten el mapa y la ficha pública."""

from app.api.events.schemas import EventoResponse, EventoMapPoint, ReferenciaMapa


# Comparación completa para no excluir una actividad híbrida o una sede física.
_VIRTUALES = {
    "virtual", "online", "en línea", "en linea", "remoto", "a distancia",
    "100% virtual", "100% online", "100% en línea", "100% en linea",
    "modalidad virtual", "virtual (zoom)", "zoom", "google meet", "microsoft teams",
}


def referencia_mapa(evento: EventoResponse) -> ReferenciaMapa | None:
    ubicacion = " ".join((evento.ubicacion or "").casefold().split()).strip(" .")
    if ubicacion in _VIRTUALES:
        return None

    # El ETL puede inferir coordenadas. La sede registrada es la referencia
    # preferente mientras el modelo no distinga sedes de evento verificadas.
    for origen, fuente in (("organizacion", evento.organizacion), ("evento", evento)):
        if fuente is None:
            continue
        lat, lng = fuente.latitud, fuente.longitud
        if lat is None or lng is None or (lat == 0 and lng == 0):
            continue
        if -90 <= lat <= 90 and -180 <= lng <= 180:
            return ReferenciaMapa(latitud=lat, longitud=lng, origen=origen)
    return None


def agrupar_eventos(eventos: list[EventoResponse]) -> list[EventoMapPoint]:
    grupos: dict[tuple[int, float, float], EventoMapPoint] = {}
    for ev in eventos:
        punto = referencia_mapa(ev)
        if punto is None:
            continue
        org = ev.organizacion
        # Sin sede registrada puede haber varias ubicaciones para una misma org.
        clave = (org.id if org else -ev.id, punto.latitud, punto.longitud)
        if clave not in grupos:
            grupos[clave] = EventoMapPoint(
                organizacion_id=org.id if org else None,
                organizacion_nombre=org.nombre if org else ev.nombre,
                latitud=punto.latitud,
                longitud=punto.longitud,
                total_eventos=0,
                eventos=[],
            )
        grupo = grupos[clave]
        grupo.eventos.append(ev)
        grupo.total_eventos += 1
    return list(grupos.values())
