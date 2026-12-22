from copy import deepcopy
from types import SimpleNamespace
from time import perf_counter
from unittest import TestCase
from unittest.mock import patch
from lattimex import native
from lattimex.policy import options

native.configure()
import engine_runtime as er
import adaptativo
import reinsert3d as rp
import r3l
import ventanas
from plan_fisico import PlanFisico


def data(short=False):
    fleet = [dict(cargo_cm=[200,100,100], max_weight_kg=20, doors=["rear"]) for _ in range(2)]
    packages = [dict(id=str(c),node=c,dims_cm=[160,65,45],weight_kg=10,
                     keep_upright=True,stackable=c>2,fragile=c<=2) for c in range(1,5)]
    if short:
        packages[0]["dims_cm"] = [80,50,40]
    t = [[0 if i==j else 10 for j in range(5)]for i in range(5)]
    t[0][2] = 50
    req=dict(matrix_m=[[x*10 for x in row]for row in t],matrix_sec=t, fleet=fleet, fleet_count=2,
             constraints=dict(support=True,fragility=True,lifo=True),strict_lifo=True, fleet_mode="exact",
             packages=packages,seed=27)
    req["_adaptive"]=adaptativo.policy(req)
    inst=ventanas.Inst(t,[0]*5,[0]*5,[300,20,120,300,300],[0]*5,20,300)
    sources=[er._normalized_source(dict(req,vehicle=v),1) for v in fleet]
    plan=PlanFisico(req,er,inst,fleet,sources,[0,60],er._variant(req["constraints"]),"fast",perf_counter()+1)
    return req,plan,[1,2,3,4]


class Selection(TestCase):
    def test_options(self):
        for switch in ["reinsert",]:
            self.assertTrue(options()[switch])
            self.assertFalse(options({switch:False})[switch])
            with self.assertRaises(ValueError):
                options({switch:1})

    def test_decode(self):
        self.assertEqual(rp.decode([1,2,0,0],2,[1,2],False),[[1,2],[]])
        for words in ([1,0,1,0],[1,0,0,2],[1,2,0,0],[1,0,3,0],[2,0]):
            self.assertIsNone(rp.decode(words,2,[1,2],True))

    def test_forced(self):
        q,p,c=data()
        self.assertTrue(rp.eligible(q,p,c))
        q["packages"][0]["keep_upright"]=False
        self.assertFalse(rp.eligible(q,p,c))
        q["packages"][0].update(keep_upright=True,dims_cm=[100,65,45])
        self.assertFalse(rp.eligible(q,p,c))

    def test_missing_and_doors(self):
        q,p,c=data()
        self.assertFalse(rp.eligible(q,p,c[:-1]))
        q["fleet"][0]["doors"].append("left")
        self.assertFalse(rp.eligible(q,p,c))

    def test_native_verified(self):
        q,p,c=data()
        before=deepcopy(q)
        rs=rp.propose(q,p,c,perf_counter()+.4,{})
        self.assertEqual(q,before)
        self.assertEqual(rs[0][0],1)
        self.assertEqual(rs[1][0],2)
        for v,r in enumerate(rs):
            self.assertTrue(p.valid(v,r))
            z=p.trial(v,r)
            self.assertTrue(p.accessible(v,r,z))
            self.assertTrue(z["lifo_respetado"])

    def test_disallowed_load(self):
        q,p,c=data()
        for b in q["packages"]: b["stackable"]=False
        self.assertIsNone(rp.propose(q,p,c,perf_counter()+.04,{}))

    def test_asymmetry(self):
        q,p,c=data()
        p.I.t[3][0]=301
        p.I.t[4][0]=301
        self.assertIsNone(rp.propose(q,p,c,perf_counter()+.04,{}))

    def test_expired_and_no_binary(self):
        q,p,c=data()
        with patch.object(rp,"library",return_value=None):
            log={}
            self.assertIsNone(rp.propose(q,p,c,perf_counter()+.25,log))
            self.assertEqual(log["status"],"sin-biblioteca")
        with patch.object(rp,"library",return_value=SimpleNamespace()):
            self.assertIsNone(rp.propose(q,p,c,perf_counter()-.01,{}))

    def test_revalidate_proposal(self):
        q,p,c=data()
        with patch.object(adaptativo,"alternatives",return_value=[]), patch.object(rp,"propose",return_value=[[1,2],[3,4]]):
            _,_,_,left=adaptativo.select(p,q,c,[[],[]],c)
            self.assertEqual(left,c)
            self.assertFalse(q["_adaptive"]["reinsert"].get("accepted"))

    def test_recover(self):
        q,p,c=data()
        with patch.object(adaptativo,"alternatives",return_value=[]):
            vs,rs,reps,left=adaptativo.select(p,q,c,[[],[]],c)
        self.assertFalse(left)
        self.assertEqual(vs,[0,1])
        self.assertTrue(q["_adaptive"]["reinsert"]["accepted"])
        self.assertTrue(all(p.accessible(v,r,a) for v,r,a in zip(vs,rs,reps)))


    def test_mixture_off(self):
        q,p,c=data(True)
        p.geo.meta["enabled"]["mixed_reinsert"]=False     # 2.1: activa por omisión
        self.assertEqual(len(rp.long_items(q,p,c)),3)
        self.assertFalse(rp.eligible(q,p,c))
        self.assertIsNone(rp.propose(q,p,c,perf_counter()+.25,{}))

    def test_mixture_on(self):
        q,p,c=data(True)
        p.geo.meta["enabled"]["mixed_reinsert"]=True
        with patch.object(adaptativo,"alternatives",return_value=[]):
            vs,rs,reps,left=adaptativo.select(p,q,c,[[],[]],c)
        self.assertEqual(q["_adaptive"]["selected"],"reinsercion-mixta")
        self.assertFalse(left)
        self.assertEqual(sorted(i for r in rs for i in r),c)
        self.assertEqual(sorted(b["guideId"] for a in reps for b in a["placements"]),list("1234"))
        self.assertTrue(all(p.accessible(v,r,a) for v,r,a in zip(vs,rs,reps)))
        self.assertNotIn("_include_short",q["_adaptive"])

    def test_short_weight_preserved(self):
        q,p,c=data(True)
        p.geo.meta["enabled"]["mixed_reinsert"]=True
        p.weight[1]=21
        self.assertIsNone(rp.propose(q,p,c,perf_counter()+.03,{}))

    def test_no_long(self):
        q,p,c=data(True)
        p.geo.meta["enabled"]["mixed_reinsert"]=True
        for b in q["packages"]: b["dims_cm"]=[40,30,20]
        with patch.object(rp,"library",side_effect=AssertionError):
            self.assertIsNone(rp.propose(q,p,c,perf_counter()+.1,{}))

    def test_no_partial_authorization(self):
        q,p,c=data(True)
        p.geo.meta["enabled"]["mixed_reinsert"]=True
        with patch.object(adaptativo,"alternatives",return_value=[]), patch.object(p.er,"_pack_route",return_value={"status":"heuristic-unresolved"}):
            vs,rs,reps,left=adaptativo.select(p,q,c,[[],[]],c)
        self.assertEqual(left,c)
        self.assertFalse(q["_adaptive"]["reinsert"].get("accepted"))

    def test_explicit_options(self):
        self.assertTrue(options({"mixed_reinsert":True})["mixed_reinsert"])
        with self.assertRaises(ValueError):
            options({"mixed_reinsert":1})

    def test_projection_keeps_all_nodes(self):
        q,p,c=data(True)
        p.geo.meta["enabled"]["mixed_reinsert"]=True
        solver=rp.library()
        def full_failed(n,k,count,*args):
            return 0 if count==4 else solver(n,k,count,*args)
        stats={}
        with patch.object(rp,"library",return_value=full_failed):
            rs=rp.propose(q,p,c,perf_counter()+.2,stats)
        self.assertTrue(stats["projection"])
        self.assertEqual(sorted(i for r in rs for i in r),c)
