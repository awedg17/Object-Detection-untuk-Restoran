"""Review never uses the order in which photos happen to be loaded."""
import unittest


class Selection(unittest.TestCase):
    def test_selects_high_confidence_fp_and_a_missed_gt(self):
        if __package__:
            from .review_val import examples
        else:
            from review_val import examples
        gt={'a':[[0,0,0,.2,.2]],'b':[[0,.3,.3,.5,.5]]}
        raw={'a':[[0,.3,.6,.6,.8,.8],[0,.92,.6,.6,.9,.9]],'b':[]}
        rows=[{'id':'b','per_class':{'cup':{'fp_indices':[],'fn_indices':[0]}}},
              {'id':'a','per_class':{'cup':{'fp_indices':[0,1],'fn_indices':[0]}}}]
        result=examples(rows,gt,raw)
        self.assertEqual([(r['kind'],r['id'],r['index']) for r in result],[('FP','a',1),('FN','b',0)])
        self.assertEqual(result[0]['score'],.92)


if __name__=='__main__': unittest.main()
