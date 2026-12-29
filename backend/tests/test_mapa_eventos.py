from datetime import date

import pytest

from app.api.events.mapa import agrupar_eventos, referencia_mapa
from app.api.events.schemas import EventoResponse, OrganizacionBasica


def crear_evento(id=1, coords=(31.70, -106.40), sede=(31.69012, -106.42817), ubicacion=None):
    org = None if sede is None else OrganizacionBasica(
        id=42, nombre="Museo", latitud=sede[0], longitud=sede[1],
    )
    return EventoResponse(
        id=id, nombre=f"Taller {id}", fecha=date.today(), activo=True,
        latitud=coords[0], longitud=coords[1], organizacion=org, ubicacion=ubicacion,
    )


@pytest.mark.parametrize("sede,estimacion", [
    ((31.69012, -106.42817), (31.70, -106.40)),
    ((31.67446, -106.42417), (31.73, -106.48)),
])
def test_sede_prevalece_sin_alterar_datos_crudos(sede, estimacion):
    ev = crear_evento(sede=sede, coords=estimacion)
    antes = ev.model_dump()
    ref = referencia_mapa(ev)
    assert ref.origen == "organizacion"
    assert (ref.latitud, ref.longitud) == sede
    assert ev.model_dump() == antes


@pytest.mark.parametrize("orden", [(0, 1, 2, 3), (3, 2, 1, 0)])
def test_cuatro_eventos_no_dependen_del_primero(orden):
    eventos = [crear_evento(i, coords=(31.7 + i * 0.01, -106.40)) for i in orden]
    grupo, = agrupar_eventos(eventos)
    assert grupo.total_eventos == 4
    assert [ev.id for ev in grupo.eventos] == list(orden)
    for ev in grupo.eventos:
        ref = referencia_mapa(ev)
        assert (grupo.latitud, grupo.longitud) == (ref.latitud, ref.longitud)


@pytest.mark.parametrize("ubicacion", ["Virtual", "  EN   LÍNEA ", "online", "100% virtual", "Zoom"])
def test_virtual_sin_marcador_aunque_tenga_coordenadas(ubicacion):
    ev = crear_evento(ubicacion=ubicacion)
    assert referencia_mapa(ev) is None
    assert agrupar_eventos([ev, crear_evento(2)])[0].total_eventos == 1


def test_no_excluir_hibridos():
    assert referencia_mapa(crear_evento(ubicacion="Presencial y en línea"))


@pytest.mark.parametrize("sede", [None, (None, None), (None, -106), (91, 20), (0, 0)])
def test_respaldo_de_evento_completo(sede):
    ev = crear_evento(sede=sede)
    ref = referencia_mapa(ev)
    assert ref.origen == "evento"
    grupo, = agrupar_eventos([ev])
    assert (grupo.latitud, grupo.longitud) == (ev.latitud, ev.longitud)
    assert grupo.organizacion_id == (None if sede is None else 42)


@pytest.mark.parametrize("coords", [(31, None), (None, None), (float("nan"), -106), (31, 181)])
def test_sin_par_valido_no_mezclar_fuentes(coords):
    assert agrupar_eventos([crear_evento(coords=coords, sede=(None, -106))]) == []


def test_dos_lugares_sin_sede_y_distintos_eventos_sin_organizacion():
    eventos = [
        crear_evento(1, sede=(None, None)), crear_evento(2, coords=(31.72, -106.45), sede=(None, None)),
        crear_evento(3, sede=None), crear_evento(4, sede=None),
    ]
    assert len(agrupar_eventos(eventos)) == 4


def test_el_paso_online_training_en_descripcion_sin_ubicacion():
    ev = crear_evento(169, coords=(None, None), sede=(31.75532, -106.49314))
    ev.nombre = "Pricing Strategies for SMEs"
    ev.descripcion = (
        "Online training focused on helping local suppliers make more informed "
        "pricing decisions, evaluate different pricing models, and confidently "
        "defend their prices in bids and negotiations."
    )
    assert referencia_mapa(ev) is None
    assert agrupar_eventos([ev]) == []
    assert agrupar_eventos([ev, crear_evento(167)])[0].total_eventos == 1


@pytest.mark.parametrize("campo,texto", [
    ("ubicacion", "Online Event"),
    ("ubicacion", "VIA ZOOM"),
    ("ubicacion", "Virtual Workshop"),
    ("ubicacion", "Online (Microsoft Teams)"),
    ("nombre", "ONLINE TRAINING — Pricing"),
    ("nombre", "Virtual workshop: Science"),
    ("descripcion", "  oNlInE   TrAiNiNg for small businesses."),
    ("descripcion", "Join us for an online workshop on pricing."),
    ("descripcion", "This event will be held online."),
    ("descripcion", "This session will take place via Zoom."),
    ("descripcion", "Webinar on science education."),
    ("descripcion", "Capacitación en línea para docentes."),
    ("descripcion", "El taller se impartirá en modalidad virtual."),
    ("nombre", "Taller virtual de robótica"),
])
def test_modalidad_virtual_en_ambos_idiomas(campo, texto):
    ev = crear_evento()
    setattr(ev, campo, texto)
    assert referencia_mapa(ev) is None
    assert agrupar_eventos([ev]) == []


@pytest.mark.parametrize("ubicacion,nombre,descripcion", [
    (None, "Pricing Strategies for SMEs", "Training for small businesses."),
    (None, "Workshop", "Online registration required. Register online today."),
    (None, "Taller", "Registro en línea. Compra boletos online."),
    (None, "Taller de realidad virtual", "Virtual reality workshop."),
    (None, "Online safety", "Training on online fraud prevention."),
    (None, "Hybrid event", "Join our online training or attend in person."),
    ("Híbrido", "Taller", "Taller virtual con opción presencial."),
    ("Presencial y virtual", "Online training", None),
    ("Museo", "Taller", "Aprende a crear un curso en línea."),
    ("Auditorio", "Seminario", "Online training materials are available."),
    (None, "Training", "This is not an online event."),
    (None, "Charla", "El evento no será virtual."),
    (None, "Taller", "Prerrequisito: completar un curso en línea."),
    (None, "Robotics", "Online training materials are available."),
])
def test_presencial_hibrido_o_sin_evidencia_conserva_mapa(ubicacion, nombre, descripcion):
    ev = crear_evento(ubicacion=ubicacion)
    ev.nombre, ev.descripcion = nombre, descripcion
    assert referencia_mapa(ev) is not None
    assert len(agrupar_eventos([ev])) == 1
