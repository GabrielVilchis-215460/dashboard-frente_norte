"""Referencia geográfica que comparten el mapa y la ficha pública."""

import re
import unicodedata

from app.api.events.schemas import EventoResponse, EventoMapPoint, ReferenciaMapa


def _normalizar(texto: str | None) -> str:
    texto = unicodedata.normalize("NFKD", (texto or "").casefold())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(texto.split()).strip(" .")


# En ubicación se aceptan etiquetas completas. En texto libre se exige
# una expresión de modalidad para distinguirla de un simple registro online.
_PLATAFORMA = r"(?:zoom|google meet|microsoft teams|webex)"
_REMOTO = r"(?:virtual|on[- ]?line|en linea|remot[oa]|remote|a distancia)"
_ACTIVIDAD = r"(?:training|workshop|session|course|class|event|meeting|seminar|conference)"
_ACTIVIDAD_ES = r"(?:capacitacion|taller|sesion|curso|clase|evento|reunion|seminario|conferencia)"
_UBICACION_VIRTUAL = re.compile(
    rf"(?:(?:via|por|on) )?{_PLATAFORMA}|"
    rf"(?:(?:100 ?%|fully|modalidad) )?{_REMOTO}(?: only)?"
    rf"(?:[ ,(-]+(?:(?:via|por|on) )?{_PLATAFORMA}\)?)?"
)
_PRESENCIAL = re.compile(r"\b(?:hibrid[oa]|hybrid|presencial|in[- ]person|on[- ]?site)\b")
_INICIO_VIRTUAL = re.compile(
    rf"(?:(?:join us for|join|attend|this is|te invitamos a) )?"
    rf"(?:(?:an?|our|the|un|una|el|la|este|esta) )?"
    rf"(?:(?:free|live|fully|100 ?%) )?"
    rf"(?:webinar|{_REMOTO} {_ACTIVIDAD}|{_ACTIVIDAD_ES} (?:en modalidad )?{_REMOTO})"
    r"\b(?! (?:materials|registration|resources|platform|tools)\b)"
)
_MODALIDAD_EXPLICITA = re.compile(
    rf"\b(?:will be held|will take place|se impartira|se realizara|se llevara a cabo) "
    rf"(?:(?:entirely|exclusivamente|en modalidad) )?(?:{_REMOTO}|(?:via|por|on) {_PLATAFORMA})\b"
    rf"|\b(?:modalidad|format|delivery|location) *: *{_REMOTO}\b"
)


def es_virtual(evento: EventoResponse) -> bool:
    ubicacion = _normalizar(evento.ubicacion)
    textos = (_normalizar(evento.nombre), _normalizar(evento.descripcion))
    if any(_PRESENCIAL.search(t) for t in (ubicacion, *textos)):
        return False
    if _UBICACION_VIRTUAL.fullmatch(ubicacion) or _INICIO_VIRTUAL.fullmatch(ubicacion):
        return True
    # Una dirección explícita tiene prioridad frente a inferencias de texto.
    if ubicacion and ubicacion not in {"ciudad juarez", "ciudad juarez, chihuahua, mexico", "por definir", "tbd"}:
        return False
    return any(_INICIO_VIRTUAL.match(t) or _MODALIDAD_EXPLICITA.search(t) for t in textos)


def referencia_mapa(evento: EventoResponse) -> ReferenciaMapa | None:
    if es_virtual(evento):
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
