import itertools
import unittest
from copy import deepcopy
from time import perf_counter
from unittest.mock import patch

from lattimex import native
native.configure()
import engine_runtime as er
import jornada_local as loc
import ventanas


def initial(routes, times, kg=50, starts=None):
    n=len(times)
    v=dict(cargo_cm=[160,100,100],max_weight_kg=kg,doors=["rear"])
    q=dict(matrix_m=[[x*10 for x in row] for row in times],matrix_sec=times,
           fleet_count=len(routes),fleet_mode="exact",fleet=[v.copy() for r in routes],
           strict_lifo=True,constraints=dict(lifo=True,fragility=True,support=True),
           packages=[dict(node=i,id=str(i),dims_cm=[15,10,10],weight_kg=5,
                     keep_upright=True,stackable=True,fragile=False) for i in range(1,n)],
           schedule=dict(depart_min=480,return_min=490,service_min=2,speed_kmh=25,
                         vehicle_start_min=starts or [480]*len(routes)))
    q["_adaptive"]=er.adaptativo.policy(q)
    q["_deadline"]=perf_counter()+4
    result=dict(routes=[dict(sequence=r,vehicle_index=i,placements=[]) for i,r in enumerate(routes)],
                metrics={},feasible=True,lifo_estricto=True,advertencias=[])
    build=loc.Repair(q,result,er,ventanas,perf_counter()+3)
    result["routes"]=[build.materialize(i,r) for i,r in enumerate(routes)]
    result["total_distance_m"]=round(sum(r["distance_m"] for r in result["routes"]),1)
    return q,result


T=[[0,220,220,40,20],[220,0,200,40,220],[220,200,0,40,220],
   [40,40,40,0,40],[20,220,220,40,0]]


class Jornada(unittest.TestCase):
    def test_traslado(self):
        q,d=initial([[1,2],[3],[4]],T)
        old=deepcopy(d)
        self.assertEqual(ventanas.excede_jornada(q,d),[0])
        out=er._ajustar_a_jornada(q,d,ventanas)
        self.assertEqual(d,old)
        self.assertEqual(q["_adaptive"]["local_shift"]["moves"][0]["method"],"traslado")
        self.assertEqual(out["routes"][2],old["routes"][2])
        self.assertFalse(ventanas.excede_jornada(q,out))
        self.assertTrue(er._estado_despacho(q,out)["despachable"])
        self.assertEqual(sorted(p["guideId"] for r in out["routes"]for p in r["placements"]),list("1234"))

    def test_asimetria_tiempo_separado(self):
        q,d=initial([[1,2]],[[0,240,20],[20,0,240],[240,20,0]])
        q["matrix_m"]=[[0,1,1000],[1000,0,1],[1,1000,0]]
        out=er._ajustar_a_jornada(q,d,ventanas)
        self.assertEqual(out["routes"][0]["sequence"],[2,1])
        self.assertEqual(out["total_distance_m"],3000)
        self.assertEqual(q["_adaptive"]["local_shift"]["moves"][0]["method"],"orden")
        self.assertFalse(ventanas.excede_jornada(q,out))

    def test_intercambio(self):
        q,d=initial([[1,2],[3,4]],[[0,100,100,40,40],[100,0,200,30,30],
                        [100,200,0,30,30],[40,30,30,0,40],[40,30,30,40,0]],kg=10)
        out,stats=loc.repair(q,d,er,ventanas,[0])
        self.assertEqual(stats["moves"][0]["method"],"intercambio")
        self.assertTrue(er._estado_despacho(q,out)["despachable"])

    def test_no_acepta_segunda_ruta_tardia(self):
        q,d=initial([[1,2],[3],[4]],T,starts=[480,486,486])
        out,stats=loc.repair(q,d,er,ventanas,[0])
        self.assertIsNone(out)
        self.assertFalse(stats["accepted"])

    def test_presupuesto_vencido(self):
        q,d=initial([[1,2],[3],[4]],T)
        q["_deadline"]=perf_counter()-1
        with patch.object(loc.Repair,"fix",side_effect=AssertionError),patch.object(ventanas,"solve_tw",side_effect=AssertionError):
            out=er._ajustar_a_jornada(q,d,ventanas)
        self.assertFalse(er._estado_despacho(q,out)["despachable"])

    def test_plan_incompleto(self):
        q,d=initial([[1,2],[3],[4]],T)
        d["routes"][1]["packing_feasible"]=False
        self.assertIsNone(loc.repair(q,d,er,ventanas,[0])[0])

    def test_no_actua_con_ventanas(self):
        q,d=initial([[1,2],[3],[4]],T)
        q["time_windows"]=[None]+[[480,490]]*4
        self.assertIsNone(loc.repair(q,d,er,ventanas,[0])[0])

    def test_rechazo_preserva_entrada(self):
        q,d=initial([[1,2],[3],[4]],T)
        old=deepcopy(d)
        with patch.object(loc.Repair,"materialize",return_value=None):
            self.assertIsNone(loc.repair(q,d,er,ventanas,[0])[0])
        self.assertEqual(old,d)

    def test_no_toca_jornada_valida(self):
        q,d=initial([[1],[2],[3],[4]],T)
        with patch.object(loc,"repair",side_effect=AssertionError):
            self.assertIs(er._ajustar_a_jornada(q,d,ventanas),d)

    def test_apagado(self):
        q,d=initial([[1,2],[3],[4]],T)
        q["_adaptive"]["enabled"]["local_shift"]=False
        with patch.object(loc,"repair",side_effect=AssertionError),patch.object(ventanas,"_lib",return_value=None):
            self.assertIs(er._ajustar_a_jornada(q,d,ventanas),d)
