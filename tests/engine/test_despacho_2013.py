"""Regresiones 2.0.13 de asignación, ventanas, carga y clausura vial."""
import pickle
from types import SimpleNamespace
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from lattimex import maps, native
from lattimex.server import Engine, validate_solve
from lattimex.network import RoadNetwork

native.configure()
import engine_runtime as er
import ventanas
from map_preparation import MapPreparation


def unidad(caja, kg):
    return dict(cargo_cm=caja, max_weight_kg=kg, doors=["rear"])


def paquete(n, medidas, kg):
    return dict(id=f"P{n}", node=n, dims_cm=medidas, weight_kg=kg, keep_upright=True)


def request(flota, paquetes, modo="up_to", ventanas_dia=None, metros=None):
    n = len(paquetes)
    dist = metros or [1000 * i for i in range(n + 1)]
    base = validate_solve(dict(
        points=[dict(lat=20.6, lng=-100.4 + x / 100000) for x in dist],
        fleet=flota, packages=paquetes, fleet_mode=modo,
        time_windows=ventanas_dia or [None] + [[480, 1080] for _ in paquetes],
        constraints=dict(support=True, fragility=False, lifo=False),
        schedule=dict(depart_min=480, speed_kmh=25, return_min=1200, service_min=5),
        budget_sec=1,
    ))
    base["matrix_m"] = [[abs(x-y) for y in dist] for x in dist]
    return base


A = unidad([300, 180, 180], 850)
B = unidad([210, 155, 150], 1500)
C = unidad([200, 160, 160], 1000)
chicos = [paquete(i, [30, 30, 30], 10) for i in (1, 2)]


class Despacho(unittest.TestCase):
    def test_agregar_vehiculo_no_pierde_carga(self):
        for n in (2, 6):
            pk = [paquete(1, [100, 80, 60], 950)] + [paquete(i, [30]*3, 10) for i in range(2, n+1)]
            for fleet in ([B], [A,B], [B,A]):
                with self.subTest(n=n, fleet=fleet):
                    sol = er.solve(request(fleet, pk))
                    self.assertTrue(sol["despachable"])
                    self.assertEqual(sol["cobertura"]["verificadas"], n)
                    self.assertEqual(next(r for r in sol["routes"] if 1 in r["sequence"])["vehicle_index"], fleet.index(B))

    def test_segunda_unidad_y_cubos(self):
        cubes = [paquete(i, [105]*3, 50) for i in (1, 2)]
        for p in cubes:
            self.assertTrue(er.solve(request([C], [dict(p, node=1)]))["despachable"])
        for pk in (cubes, cubes + [paquete(3, [20]*3, 5)]):
            res = er.solve(request([C, C], pk))
            self.assertTrue(res["despachable"])
            self.assertEqual(res["vehicles"], 2)
            self.assertEqual(res["cobertura"]["verificadas"], len(pk))
            self.assertTrue(all(r["packing_feasible"] and r["operational_feasible"] for r in res["routes"]))
            self.assertEqual({r["vehicle_index"] for r in res["routes"]}, {0, 1})

    def test_flota_fija_y_maxima(self):
        self.assertEqual(er.solve(request([C,C], chicos, "exact"))["vehicles"], 2)
        self.assertEqual(er.solve(request([C,C], chicos))["vehicles"], 1)
        for windows in (True, False):
            req = request([A,B], [paquete(1, [40]*3, 950)])
            if not windows:
                req["time_windows"] = None
            res = er.solve(req)
            self.assertTrue(res["despachable"])
            self.assertEqual(res["routes"][0]["vehicle_index"], 1)

    def test_sin_rutas_y_bulto_largo(self):
        for req in (request([C], chicos, ventanas_dia=[None, [480,481], [480,481]]),
                    request([C], [paquete(1, [310,20,20], 25)])):
            sol = er.solve(req)
            self.assertFalse(sol["feasible"])
            self.assertFalse(sol["completo"])
            self.assertFalse(sol["despachable"])
            self.assertEqual(sol["estado_despacho"], "sin-rutas")
            self.assertEqual(len(sol["sin_asignar"]), len(req["packages"]))

    def test_parcial_y_biblioteca_ausente(self):
        req = request([C], chicos, ventanas_dia=[None, [480,485], [480,1080]], metros=[0,5000,6000])
        sol = er.solve(req)
        self.assertEqual(sol["estado_despacho"], "parcial")
        self.assertEqual(sol["sin_asignar"][0]["node"], 1)
        self.assertFalse(sol["despachable"])
        with patch.object(ventanas, "_lib", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "SENDA-TW"):
                er.solve(req)

    def test_hora_de_salida_restringe_rescate(self):
        req = request([C,C], [paquete(i, [105]*3, 50) for i in (1,2)],
                      ventanas_dia=[None, [480,540], [480,540]])
        req["schedule"]["vehicle_start_min"] = [480,600]
        res = er.solve(req)
        self.assertEqual(res["cobertura"]["pendientes"], 1)
        self.assertEqual([r["vehicle_index"] for r in res["routes"]], [0])

    def test_api_matriz_y_semilla(self):
        data = dict(points=[dict(lat=20, lng=-100)] * 2, fleet=[C], packages=[chicos[0]],
                    seed=51, matrix_sec=[[0, 20], [71, 0]])
        self.assertEqual(validate_solve(data)["matrix_sec"][1][0], 71)
        self.assertEqual(validate_solve(data)["seed"], 51)
        for bad in ([[0]], [[1, 2], [3, 0]], [[0, -1], [2, 0]], [[0, 10], [True, 0]]):
            with self.assertRaises(ValueError):
                validate_solve(dict(data, matrix_sec=bad))
        with self.assertRaises(ValueError):
            validate_solve(dict(data, seed=False))

    def test_no_despachar_bulto_perdido(self):
        req = request([C], chicos)
        result = er.solve(req)
        result["routes"][0]["placements"].pop()
        with self.assertRaisesRegex(ValueError, "bultos"):
            er._estado_despacho(req, result)

    def test_tiempos_independientes_de_distancias(self):
        req = request([C], chicos, ventanas_dia=[None, [480,485], [480,1080]])
        req["matrix_sec"] = [[0,600,750],[600,0,150],[750,150,0]]
        self.assertEqual(er.solve(req)["sin_asignar"][0]["codigo"], "ventana-inalcanzable")


# A, B, C y D forman un rectángulo. A -> B es de sentido único.
xml = """<osm version="0.6">
<node id="1" lat="20.5900" lon="-100.3900" />
<node id="2" lat="20.5900" lon="-100.3890" />
<node id="3" lat="20.5910" lon="-100.3890" />
<node id="4" lat="20.5910" lon="-100.3900" />
<way id="10"><nd ref="1"/><nd ref="2"/><tag k="highway" v="residential"/>
<tag k="oneway" v="yes"/></way>
<way id="11"><nd ref="2"/><nd ref="3"/><nd ref="4"/><nd ref="1"/>
<tag k="highway" v="residential"/></way></osm>"""


class RedDirigida(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.pts = [dict(lat=a, lng=b) for a,b in [(20.59,-100.390), (20.59,-100.389),
                                                  (20.591,-100.389), (20.591,-100.390)]]

    def build(self, content):
        src = self.root / "grid.osm"
        src.write_text(content, encoding="utf-8")
        maps.build_map(src, "grid", self.root)
        return self.root / "grid.gpickle"

    def test_clausura_y_expansion(self):
        path = self.build(xml)
        net = MapPreparation(path)
        d, points = net.prepare(self.pts)
        self.assertGreater(d[1][0], d[0][1]*2)
        self.assertAlmostEqual(d[1][0], d[1][2]+d[2][3]+d[3][0], delta=.002)
        self.assertEqual(d, RoadNetwork(path).metric_closure(self.pts)["matrix"])
        self.assertEqual(len(net.route_geometries(points, [[1,0]])["geometries"][0]), 4)
        self.assertAlmostEqual(net.check_routes(points, d, [{"sequence":[1]}]), d[0][1]+d[1][0], delta=.1)
        d[1][0] = d[0][1]
        with self.assertRaises(ValueError):
            net.check_routes(points, d, [{"sequence":[1]}])

    def test_sentido_contrario_y_excepciones(self):
        d, _ = RoadNetwork(self.build(xml.replace('v="yes"', 'v="-1"'))).prepare(self.pts)
        self.assertGreater(d[0][1], d[1][0])
        self.assertEqual(maps._direction(dict(junction="roundabout")), 1)
        self.assertEqual(maps._direction(dict(highway="motorway", oneway="no")), 0)
        self.assertEqual(maps._direction({"oneway":"yes", "oneway:motor_vehicle":"no"}), 0)

    def test_trabajo_dirigido_con_y_sin_ventanas(self):
        engine = Engine(self.build(xml))
        d, snap = engine.prepare(self.pts)
        for tw in [None, [None] + [[480, 900]] * 3]:
            with self.subTest(ventanas=bool(tw)):
                req = validate_solve(dict(points=self.pts, fleet=[C], router="senda5", time_windows=tw,
                                          packages=[paquete(i, [20]*3, 2) for i in range(1, 4)], budget_sec=1))
                key = engine.submit(req)["id"]
                deadline = time.monotonic() + 45
                while time.monotonic() < deadline:
                    job = engine.job(key)
                    if job["status"] in ("done", "error"):
                        break
                    time.sleep(.05)
                self.assertEqual(job["status"], "done", job.get("error"))
                result = job["result"]
                self.assertTrue(result["despachable"])
                self.assertTrue(result["engine"]["directed"])
                self.assertEqual(result["metrics"]["nucleo"], "senda-tw2" if tw else "senda5")
                r = result["routes"][0]
                path = [0, *r["sequence"], 0]
                self.assertEqual(r["legs_m"], [round(d[a][b], 1) for a, b in zip(path, path[1:])])
                geometry = engine.maps.route_geometries(snap, [path])["geometries"][0]
                self.assertEqual(geometry[0], geometry[-1])
                self.assertNotIn([self.pts[1]["lng"], self.pts[0]["lng"]],
                                 [[round(a[1], 3), round(b[1], 3)] for a, b in zip(geometry, geometry[1:])
                                  if round(a[0], 3) == round(b[0], 3) == 20.59])

    def test_pbf_conserva_sentido(self):
        # Emular los objetos de entrada de pyosmium sin exigir la dependencia opcional.
        class Reader:
            def apply_file(self, path, locations):
                self.way(SimpleNamespace(tags={"highway": "primary", "oneway": "-1"},
                                         nodes=[SimpleNamespace(ref=i, lat=20.59, lon=-100.39 + i * .001)
                                                for i in (1, 2)]))
        with patch.dict("sys.modules", osmium=SimpleNamespace(SimpleHandler=Reader)):
            maps.build_map(self.root / "ejemplo.osm.pbf", "pbf", self.root)
        net = RoadNetwork(self.root / "pbf.gpickle")
        a, b = sorted(net.graph)
        self.assertTrue(net.graph.has_edge(b, a))
        self.assertFalse(net.graph.has_edge(a, b))

    def test_sin_retorno(self):
        path = self.build(xml.split('<way id="11"')[0]+"</osm>")
        with self.assertRaisesRegex(ValueError, "Sin conexión"):
            RoadNetwork(path).prepare(self.pts[:2])

    def test_mapa_anterior(self):
        path = self.build(xml)
        old = RoadNetwork(path).graph.to_undirected()
        path.write_bytes(pickle.dumps(old))
        net = RoadNetwork(path)
        self.assertFalse(net.metadata()["directed"])
        d, _ = net.prepare(self.pts)
        self.assertEqual(d[1][0], d[0][1])
