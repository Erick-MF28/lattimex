"""El modo mixto no debe restar tiempo a la primera carga."""
from unittest import TestCase
from unittest.mock import patch
from time import perf_counter
from test_seleccion import data, adaptativo as ad, rp, options

def setup(short=True):
    q,p,c=data(short)
    p.geo.meta['enabled'].update(mixed_reinsert=True,defer_mixed=True)
    return q,p,c

class Deferred(TestCase):
    def test_options(self):
        # 2.1: la reinserción mixta diferida es la predeterminada; el reloj compartido no.
        self.assertTrue(options()['defer_mixed'] and options()['mixed_reinsert'])
        self.assertFalse(options()['shared_mixed'])
        self.assertFalse(options({'mixed_reinsert':False})['mixed_reinsert'])
        with self.assertRaises(ValueError):options({'defer_mixed':1})

    def test_match_g(self):
        for short in (True,False):
            q,p,c=setup(short)
            flags=p.geo.meta['enabled']
            for mixed in (True,False):
                p.geo.meta['mixed']=mixed
                for rs,pending in [([[1,3],[2,4]],[]),([[1,3],[2]],[4]),([c,[]],[])]:
                    for search in (True,False):
                        flags.update(defer_mixed=False,mixed_reinsert=False)
                        normal=ad.initial_budget(p,q,c,rs,pending,search)
                        flags.update(defer_mixed=True,mixed_reinsert=True)
                        self.assertEqual(ad.initial_budget(p,q,c,rs,pending,search),normal)

    def test_prior_switch(self):
        q,p,c=setup()
        flags=p.geo.meta['enabled']
        args=(p,q,c,[[1,3],[2,4]],[],True)
        self.assertEqual(ad.initial_budget(*args),(1.,'verificar-asignacion'))
        flags['defer_mixed']=False
        self.assertEqual(ad.initial_budget(*args),(.45,'politica-mixta'))

    def test_long(self):
        q,p,c=setup(False)
        self.assertEqual(ad.initial_budget(p,q,c,[[1,3],[2,4]],[],True),(.45,'piezas-longitudinales'))

    def test_complete(self):
        q,p,c=setup()
        with patch.object(rp,'propose',side_effect=AssertionError('plan ya completo')):
            vs,rs,reps,left=ad.select(p,q,c,[[1,3],[2,4]],[])
        self.assertFalse(left)
        self.assertEqual(p.geo.meta['initial_pending'],0)
        self.assertEqual(p.geo.meta['load_budget']['fraction'],1.)
        self.assertTrue(all(p.accessible(v,r,a)for v,r,a in zip(vs,rs,reps)))

    def test_incomplete_uses_remainder(self):
        q,p,c=setup()
        stop=p.deadline
        limits=[]
        def failed(routes):
            limits.append(p.deadline)
            return [],[],[],c
        with patch.object(p,'load',side_effect=failed),patch.object(ad,'alternatives',return_value=[]):
            vs,rs,reps,left=ad.select(p,q,c,[[1,3],[2,4]],[])
        self.assertEqual(limits,[stop])
        self.assertEqual(p.deadline,stop)
        self.assertFalse(left)
        self.assertEqual(sorted(b['guideId']for a in reps for b in a['placements']),list('1234'))
        v=p.geo.meta['reinsert']['verification']
        self.assertFalse(v['shared'])
        self.assertTrue(all(item['limit_ms']<=25 for item in v['checks']))
        self.assertEqual(p.geo.meta['initial_pending'],4)

    def test_expired(self):
        q,p,c=setup()
        p.deadline=perf_counter()-1
        with patch.object(rp,'propose',side_effect=AssertionError('plazo vencido')):
            left=ad.select(p,q,c,[[1,3],[2,4]],[])[-1]
        self.assertEqual(sorted(left),c)

    def test_partial_not_selected(self):
        q,p,c=setup()
        with patch.object(ad,'alternatives',return_value=[]),patch.object(p,'accessible',return_value=False):
            left=ad.select(p,q,c,[[],[]],c)[-1]
        self.assertEqual(sorted(left),c)
        self.assertNotEqual(p.geo.meta['selected'],'reinsercion-mixta')

    def test_no_insertion(self):
        q,p,c=setup()
        p.geo.meta['enabled']['reinsert']=False
        with patch.object(ad,'alternatives',return_value=[]),patch.object(rp,'propose',side_effect=AssertionError):
            self.assertEqual(ad.select(p,q,c,[[],[]],c)[-1],c)

    def test_preserve_partial(self):
        q,p,c=setup()
        initial=p.trial(0,[1,3])
        self.assertTrue(initial)
        with patch.object(p,'load',return_value=([0],[[1,3]],[initial],[2,4])),patch.object(ad,'alternatives',return_value=[]),patch.object(rp,'propose',return_value=None):
            vs,rs,reps,left=ad.select(p,q,c,[[1,3],[2,4]],[])
        self.assertEqual((vs,rs,reps,left),([0],[[1,3]],[initial],[2,4]))
