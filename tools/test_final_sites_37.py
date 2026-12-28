import unittest
from test_eclipse_edges_37 import main_component,load

def grid(name,n):
    tiles=load('mapgen/'+name)[:n*n]
    cells={}
    furniture={}
    for i,tile in enumerate(tiles):
        o=tile['object']
        def pos(x,y):return (x+i%n*24,y+i//n*24)
        for y,row in enumerate(o['rows']):
            assert len(row)==24
            for x,ch in enumerate(row):cells[pos(x,y)]=ch
        for f in o.get('place_furniture',[]):
            p=pos(f['x'],f['y'])
            assert p not in furniture and cells[p] not in '#WTBYsouG+', (p,f)
            furniture[p]=f['furn']
    return cells,furniture

class Sites(unittest.TestCase):
    def test_oak(self):
        c,f=grid('behelit_sites',1)
        route=main_component({p for p,v in c.items() if v in '.dR'}-set(f))
        for p in [(4,23),(12,13),(12,9),(0,5),(21,19),(3,3),(23,6)]:
            self.assertIn(p,route)
        for (x,y),v in c.items():
            if v in 'ACFW' or (x,y) in [(6,16),(6,21)]:self.assertTrue(any((x+i,y+j) in route for i,j in [(0,1),(1,0),(-1,0),(0,-1)]))
    def test_manor(self):
        c,f=grid('flora_manor',2)
        route=main_component({p for p,v in c.items() if v not in '#WTBYsouG'}-set(f))
        for p in [(10,14),(24,28),(15,12),(24,47),(0,14),(47,18),(14,0),(34,26),(23,37),(25,37)]:
            self.assertTrue(p in route,p)
        for (x,y),v in c.items():
            if v=='+':
                self.assertTrue((x,y) in route and any((x+i,y+j) in route and (x-i,y-j) in route for i,j in [(1,0),(0,1)]),(x,y))
            if v=='W':
                self.assertFalse(any((x+i,y+j) in f for i,j in [(1,0),(-1,0),(0,1),(0,-1)]),(x,y))
        for x,y in [(6,13),(25,27),(38,20),(8,32),(26,30),(21,22),(32,24),(34,24),(39,7)]:
            self.assertTrue(any((x+i,y+j) in route for i,j in [(0,1),(1,0),(-1,0),(0,-1)]),(x,y))
    def test_entrance(self):
        for i in [0,1]:
            self.assertEqual(load('mapgen/apostol_eclipse')[i]['object']['rows'],load('mapgen/eclipse_expanded')[i]['object']['rows'])
