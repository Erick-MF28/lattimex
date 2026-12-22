"""La verificación compartida es optativa y no sustituye los controles físicos."""
from time import perf_counter
from unittest import TestCase
from unittest.mock import patch
from test_seleccion import data, adaptativo as ad, rp, options


def setup(shared=True,short=True):
    q,p,c=data(short)
    p.geo.meta["enabled"].update(mixed_reinsert=True,shared_mixed=shared,persist=False)  # 2.1: sin reintentos, se mide el reloj compartido
    return q,p,c


def run_case(q,p,c):
    with patch.object(ad,"alternatives",return_value=[]):
        return ad.select(p,q,c,[[],[]],c)


class Shared(TestCase):
    def test_off(self):
        self.assertFalse(options()["shared_mixed"])
        self.assertFalse(options({"mixed_reinsert":True})["shared_mixed"])
        with self.assertRaises(ValueError):options({"shared_mixed":1})

    def test_only_mixed(self):
        q,p,c=setup(short=False)
        self.assertFalse(run_case(q,p,c)[-1])
        self.assertNotIn("verification",p.geo.meta["reinsert"])

    def test_shared_alone_is_inert(self):
        q,p,c=setup()
        p.geo.meta["enabled"]["mixed_reinsert"]=False
        self.assertEqual(run_case(q,p,c)[-1],c)
        self.assertNotIn("verification",p.geo.meta["reinsert"])

    def test_cap(self):
        _,p,_=setup()
        t=p.geo.meta
        t["reinsert"]={}
        stop,r=ad.mixed_window(t,[[1],[2]],21.,20.)
        self.assertAlmostEqual(stop,20.8)
        self.assertEqual(r["limit_ms"],800.)

    def test_shorter_outer_deadline(self):
        _,p,_=setup()
        t=p.geo.meta
        t["reinsert"]={}
        stop,r=ad.mixed_window(t,[[1],[2]],20.2,20.)
        self.assertEqual(stop,20.2)
        self.assertEqual(r["limit_ms"],200.)

    def test_same_clock(self):
        q,p,c=setup()
        end=p.deadline
        with patch.object(p.er,"_pack_route",wraps=p.er._pack_route)as pack:
            vs,rs,reps,left=run_case(q,p,c)
        self.assertEqual(left,[])
        self.assertEqual(p.deadline,end)
        self.assertEqual(len({call.kwargs["deadline"] for call in pack.call_args_list}),1)
        self.assertEqual(p.geo.meta["reinsert"]["verification"]["outcome"],"completa")
        self.assertTrue(all(p.accessible(v,r,a) for v,r,a in zip(vs,rs,reps)))
        self.assertEqual(sorted(b["guideId"]for rep in reps for b in rep["placements"]),list("1234"))

    def test_old_clock(self):
        q,p,c=setup(False)
        self.assertFalse(run_case(q,p,c)[-1])
        v=p.geo.meta["reinsert"]["verification"]
        self.assertFalse(v["shared"])
        self.assertEqual([d["limit_ms"]for d in v["checks"]],[25.,25.])

    def test_no_access(self):
        q,p,c=setup()
        with patch.object(p,"accessible",return_value=False):
            self.assertEqual(run_case(q,p,c)[-1],c)
        self.assertFalse(p.geo.meta["reinsert"].get("accepted"))
        self.assertEqual(p.geo.meta["reinsert"]["verification"]["outcome"],"acceso")

    def test_no_geometry(self):
        q,p,c=setup()
        with patch.object(p.er,"_pack_route",return_value={"status":"heuristic-unresolved"}):
            self.assertEqual(run_case(q,p,c)[-1],c)
        self.assertFalse(p.geo.meta["reinsert"].get("accepted"))
        self.assertEqual(p.geo.meta["reinsert"]["verification"]["outcome"],"sin-acomodo")

    def test_return_to_25ms(self):
        q,p,c=setup()
        limits=[]
        def capture(*a,**kw):
            limits.append(kw["deadline"]-perf_counter())
            return {"status":"heuristic-unresolved"}
        with patch.object(ad,"alternatives",return_value=[[[1,4],[2,3]],[[1,3],[2,4]]]),patch.object(p.er,"_pack_route",side_effect=capture):
            ad.select(p,q,c,[[],[]],c)
        v=p.geo.meta["reinsert"]["verification"]
        self.assertGreater(v["alternatives"],0)
        self.assertGreater(limits[0],.025)
        self.assertLessEqual(limits[-1],.025)

    def test_reject_after_shared_cutoff(self):
        q,p,c=setup()
        # El validador concluye tras el vencimiento mientras queda margen global.
        original=p.er._pack_route
        tick=[1.]
        p.deadline=3.
        def slow(*args,**kw):
            kw["deadline"]=perf_counter()+1
            result=original(*args,**kw)
            tick[0]+= .41
            return result
        def propose(req,plan,clients,stop,stats):
            stats.update(mixed=True)
            return [[1,3],[2,4]]
        with patch.object(ad,"perf_counter",side_effect=lambda:tick[0]),patch.object(rp,"propose",side_effect=propose),patch.object(p.er,"_pack_route",side_effect=slow):
            self.assertEqual(run_case(q,p,c)[-1],c)
        self.assertEqual(p.geo.meta["reinsert"]["verification"]["outcome"],"fuera-de-tiempo")
        self.assertFalse(p.geo.meta["reinsert"].get("accepted"))
        self.assertEqual(p.deadline,3.)

    def test_restore(self):
        q,p,c=setup()
        end=p.deadline
        with patch.object(p.er,"_pack_route",side_effect=RuntimeError("interrumpida")),self.assertRaises(RuntimeError):
            run_case(q,p,c)
        self.assertEqual(p.deadline,end)
