"""Regresiones mínimas del selector sin depender de bancos de desarrollo."""
import time
import unittest
from unittest.mock import patch
from copy import deepcopy

from lattimex import native
from lattimex.policy import options

native.configure()
import adaptativo as ad
import engine_runtime as er
import r3l


def box(i, size):
    return dict(id=str(i), node=i, dims_cm=size, keep_upright=True, stackable=True, fragile=False, weight_kg=5)


def vehicle(width):
    return dict(cargo_cm=[200, width, 100], doors=["rear"], max_weight_kg=100)


def job():
    return dict(matrix_m=[[0,350,1000],[700,0,400],[600,400,0]], fleet=[vehicle(90), vehicle(120)],
                fleet_count=2, fleet_mode="exact", packages=[box(1,[160,100,60]),box(2,[160,85,60])],
                constraints=dict(support=True, lifo=True, fragility=True), strict_lifo=True,
                time_windows=[None,[480,540],[480,560]], budget_sec=.15, max_wall_sec=.8,
                schedule=dict(depart_min=480, vehicle_start_min=[490,480], speed_kmh=25, return_min=700, service_min=1))


class Selector(unittest.TestCase):
    def test_shared_section(self):
        self.assertTrue(ad.overflow([(51,60),(51,60)], [200,100,100]))
        self.assertFalse(ad.overflow([(50,60),(50,60)], [200,100,100]))
        self.assertFalse(ad.overflow([(60,50),(60,50)], [200,100,100]))
        self.assertFalse(ad.overflow([(51,60),(51,60)], [200,102,100]))

    def test_rotations(self):
        self.assertIsNone(ad.section(box(1,[110,60,90]),[200,120,100]))
        self.assertIsNone(ad.section(dict(box(1,[140,70,60]),keep_upright=False),[200,100,160]))
        self.assertEqual(ad.section(box(1,[60,150,50]),[200,100,100]),(60,50))
        self.assertIsNone(ad.section(box(1,[100,80,90]),[200,95,100]))

    def test_layer_limit(self):
        self.assertFalse(ad.overflow([(30,40)]*6,[200,90,100]))
        self.assertTrue(ad.overflow([(30,40)]*7,[200,90,100]))

    def test_units(self):
        q = job()
        for _ in range(2):
            initial = deepcopy(q)
            result = er.solve(q)
            self.assertEqual(q, initial)
            self.assertTrue(result["despachable"])
            self.assertTrue(result["metrics"]["adaptive"]["directed"])
            self.assertEqual({q["fleet"][r["vehicle_index"]]["cargo_cm"][1]:r["sequence"] for r in result["routes"]},
                             {120:[1],90:[2]})
            for r in result["routes"]:
                self.assertEqual(r["horario"]["salida_min"], q["schedule"]["vehicle_start_min"][r["vehicle_index"]])
            q["fleet"].reverse()
            q["schedule"]["vehicle_start_min"].reverse()

    def test_disabled(self):
        q=job()
        q["adaptive"]={k:False for k in options()}
        x=er.solve(q)
        self.assertTrue(x["despachable"])
        self.assertEqual(x["metrics"]["adaptive"]["lateral_attempts"],0)
        self.assertEqual(x["metrics"]["adaptive"]["width_rejections"],0)
        for bad in [{"lateral":1},{"foreign":False},[]]:
            with self.assertRaises(ValueError):
                er.solve(dict(q,adaptive=bad))

    def test_unshippable(self):
        q=job()
        q["packages"][0]["weight_kg"]=102
        self.assertFalse(er.solve(q)["despachable"])

    def test_no_stacking(self):
        q=job()
        q.update(fleet=[vehicle(105)],fleet_count=1,packages=[box(1,[160,70,45]),box(2,[160,70,45])])
        q["schedule"].pop("vehicle_start_min")
        self.assertTrue(er.solve(q)["despachable"])
        for item in q["packages"]:
            item["stackable"]=False
        self.assertFalse(er.solve(q)["despachable"])

    def test_expiry(self):
        q=job()
        src=er._normalized_source(dict(q,vehicle=q["fleet"][1]),1)
        cache={}
        with patch.object(er.p3l_packer,"pack",side_effect=AssertionError), patch.object(er.h4_packer,"pack",side_effect=AssertionError):
            res=er._pack_route(src,[1],0,er._items_by_customer(src),"all-constraints",cache,deadline=time.perf_counter()-1)
        self.assertEqual(res["packer"],"sin-tiempo")
        self.assertFalse(cache)

    def test_asymmetric_two_opt(self):
        D=[[0,6,1,9],[9,0,1,1],[9,90,0,6],[1,9,9,0]]
        p=r3l.Problem(D,{},[1,1,1],1,"all-constraints",1)
        self.assertLessEqual(p.rdist(p.two_opt([1,2,3])),p.rdist([1,2,3]))

    def test_keep_completed(self):
        p=r3l.Problem([[0,1],[1,0]],{1:[dict(id="1",dims=[1,1,1],mass=1)]},[2,2,2],2,"all-constraints",1)
        p.warm_first=True
        with patch.object(r3l,"warm_solution",return_value=r3l.Solution([[1]],[])), patch.object(r3l,"recreate",side_effect=r3l.SearchExpired):
            x=r3l.solve(p,init_routes=[[1]])
        self.assertEqual(x["best"].routes,[[1]])
        self.assertEqual(x["stats"]["deadline_stage"],"cold")
