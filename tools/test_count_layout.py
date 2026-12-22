import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'mods/Berserk'

class CountLayout(unittest.TestCase):
    def setUp(self):
        def read(name):
            return json.loads((ROOT / name).read_text(encoding='utf-8'))
        sections = {m['om_terrain'][0]: m['object'] for m in read('mapgen/apostle_count.json') if 'om_terrain' in m}
        palette = read('mapgen/apostle_count_palettes.json')[0]
        self.tiles, self.furniture = {}, {}
        special = next(m for m in read('overmap/apostle_count.json') if 'overmaps' in m)
        for block in special['overmaps']:
            x0,y0,z = block['point']
            obj = sections[block['overmap']]
            terrain = {**palette['terrain'], **obj.get('terrain',{})}
            def point(x,y):
                return x0*24+x,y0*24+y,z
            for y,row in enumerate(obj['rows']):
                for x,ch in enumerate(row):
                    self.tiles[point(x,y)] = terrain[ch]
                    if ch in palette['furniture']:
                        self.furniture[point(x,y)] = palette['furniture'][ch]
            for f in obj.get('place_furniture',[]):
                pos = point(f['x'],f['y'])
                self.assertNotIn(pos,self.furniture)
                self.furniture[pos] = f['furn']
            for r in obj.get('set',[]):
                if r.get('point')=='terrain':
                    self.tiles[point(r['x'],r['y'])] = r['id']

    def test_paired_stairs(self):
        for level,direction in [(0,'down'),(-1,'up')]:
            stairs = [p for p,t in self.tiles.items() if t=='t_stairs_'+direction]
            self.assertEqual(stairs,[(36,20,level)])
            self.assertNotIn(stairs[0],self.furniture)

    def test_clear_openings(self):
        for (x,y,z),t in self.tiles.items():
            if 'door' in t or 'gate' in t or t=='t_bars':
                for dx,dy in [(0,0),(-1,0),(1,0),(0,1),(0,-1)]:
                    self.assertNotIn((x+dx,y+dy,z),self.furniture)
