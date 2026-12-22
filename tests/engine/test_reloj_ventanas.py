"""Pruebas de la asignación de tiempo sin depender de nombres de bancos."""
from copy import deepcopy
import unittest
from unittest.mock import patch
from time import perf_counter

from lattimex import native
from lattimex.policy import options
native.configure()
import adaptativo as ad
from test_seleccion import data


class LoadBudget(unittest.TestCase):
    def setUp(self):
        self.req,self.plan,self.ids=data(True)
        self.rs=[[1,3],[2,4]]
        self.flags=self.plan.geo.meta["enabled"]

    def fraction(self, pending=(), search=True):
        return ad.initial_budget(self.plan,self.req,self.ids,self.rs,pending,search)[0]

    def test_default(self):
        self.assertTrue(options()["load_first"])
        with self.assertRaises(ValueError):
            options({"load_first":1})
        self.assertEqual(self.fraction(),1.)

    def test_switch(self):
        self.flags["load_first"]=False
        self.assertEqual(self.fraction(),.45)
        self.assertEqual(self.fraction(search=False),1.)

    def test_heterogeneous(self):
        self.plan.geo.meta["mixed"]=True
        self.assertEqual(self.fraction(),.45)

    def test_unassigned(self):
        self.assertEqual(self.fraction([1]),.45)
        self.rs[0].pop()
        self.assertEqual(self.fraction(),.45)

    def test_exact(self):
        self.rs=[self.ids,[]]
        self.assertEqual(self.fraction(),.45)

    def test_all_long(self):
        self.req,self.plan,self.ids=data(False)
        self.assertEqual(self.fraction(),.45)

    def test_mixed_experiment(self):
        self.flags["mixed_reinsert"]=True
        self.flags["defer_mixed"]=False                  # 2.1: diferida por omisión
        self.assertEqual(self.fraction(),.45)

    def test_deadline_kept(self):
        self.flags["mixed_reinsert"]=False               # 2.1: aquí se prueba el plazo, no la reinserción
        stop=self.plan.deadline
        calls=[]
        def fn(routes):
            calls.append(self.plan.deadline)
            return [],[],[],self.ids
        with patch.object(self.plan,"load",side_effect=fn), patch.object(ad,"alternatives",return_value=[]):
            a=deepcopy(self.rs)
            out=ad.select(self.plan,self.req,self.ids,self.rs,[])
            self.assertEqual(self.rs,a)
            self.assertEqual(out[-1],self.ids)
        self.assertEqual(calls,[stop])
        self.assertEqual(self.plan.deadline,stop)

    def test_no_time(self):
        self.plan.deadline=perf_counter()-1
        stop=self.plan.deadline
        with patch.object(self.plan,"trial",wraps=self.plan.trial):
            vs,rs,reps,left=ad.select(self.plan,self.req,self.ids,self.rs,[])
        self.assertEqual(sorted(left),self.ids)
        self.assertEqual(self.plan.deadline,stop)
        self.assertFalse(vs)

    def test_restored_on_error(self):
        stop=self.plan.deadline
        self.flags["load_first"]=False
        with patch.object(self.plan,"load",side_effect=RuntimeError("interrumpida")):
            with self.assertRaises(RuntimeError):
                ad.select(self.plan,self.req,self.ids,self.rs,[])
        self.assertEqual(self.plan.deadline,stop)
