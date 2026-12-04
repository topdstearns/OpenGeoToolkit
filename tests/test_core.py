import tempfile
import unittest
from pathlib import Path
from opengeotoolkit.routes import compare, resample
from opengeotoolkit.manifest import create, verify


class RouteTests(unittest.TestCase):
    def test_translation_scale(self):
        self.assertAlmostEqual(compare([[0,0],[1,0],[1,1]],[[5,3],[7,3],[7,5]])['best_cost'],0)
    def test_different_shape(self):
        self.assertGreater(compare([[0,0],[1,0],[1,1]],[[0,0],[0,1],[0,2]])['best_cost'],0)
    def test_reverse(self):
        a=[[0,0],[1,0],[1,1]]
        self.assertEqual(compare(a,a[::-1],allow_reverse=True)['best_direction'],'reverse')
    def test_resampling_duplicates(self):
        self.assertEqual(resample([[0,0],[0,0],[2,0]],3)[0],[(0.,0.),(1.,0.),(2.,0.)])
    def test_invalid_route(self):
        for points in ([],[[0,0]],[[0,0],[0,0]],[[0,0],[float('nan'),1]]):
            with self.assertRaises(ValueError): resample(points)
    def test_orientation_not_removed(self):
        self.assertGreater(compare([[0,0],[1,0]],[[0,0],[0,1]])['best_cost'],0)


class ManifestTests(unittest.TestCase):
    def test_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'a.txt'; p.write_text('original')
            m=create(tmp,['a.txt']); self.assertTrue(verify(tmp,m)['ok'])
            p.write_text('changed'); self.assertEqual(verify(tmp,m)['files']['a.txt'],'changed')
            p.unlink(); self.assertEqual(verify(tmp,m)['files']['a.txt'],'missing')
    def test_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ('../x','/x','C:/x','a/../x','./x','a\\b'):
                with self.assertRaises(ValueError): create(tmp,[name])
    def test_invalid_manifest(self):
        with self.assertRaises(ValueError): verify('.',{'version':1,'algorithm':'sha256','files':{}})
