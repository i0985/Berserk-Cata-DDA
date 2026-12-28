import unittest, json
from pathlib import Path
root = Path(__file__).resolve().parents[1] / 'mods/Berserk'
doc = json.loads((root / 'mapgen/local_breach.json').read_text())
site = doc[0]['object']
class Breach(unittest.TestCase):
    def test_radius(self):
        seal, = doc[1]['object']['set']
        eoc = next(e for e in json.loads((root/'effects/hunt_site_detail_eocs.json').read_text()) if e['id']=='EOC_BERSERK_FIRST_BREACH_COOL')
        radius = eoc['effect'][0]['u_transform_radius']
        points = [(x,y) for y,r in enumerate(site['rows']) for x,c in enumerate(r) if site['terrain'][c].startswith('t_berserk_breach_wound_')]
        self.assertEqual(len(points),26)
        effects=json.loads((root/'effects/hunt_site_detail_eocs.json').read_text())
        transform=next(e for e in effects if e['id']=='berserk_first_breach_ground_cooled')
        pairs={t['valid_terrain'][0]:t['result'] for t in transform['terrain']}
        tiles={t['id'] for t in json.loads((root/'fissure_tileset.json').read_text())[0]['tiles-new'][0]['tiles']}
        for x,y in points:
            hot=site['terrain'][site['rows'][y][x]]
            self.assertIn(hot,tiles)
            self.assertEqual(pairs[hot],hot.replace('_wound_', '_scar_'))
            self.assertIn(pairs[hot],tiles)
        for x,y in points:
            self.assertLessEqual((x-seal['x'])**2+(y-seal['y'])**2,radius**2)
    def test_access(self):
        furniture = {(f['x'],f['y']) for f in site['place_furniture']}
        self.assertEqual(len(furniture),len(site['place_furniture']))
        parents={t['id']:t['copy-from'] for t in json.loads((root/'furniture/hunt_site_surfaces.json').read_text())}
        self.assertEqual(sum(parents.get(t)=='t_berserk_breach_wound' for t in site['terrain'].values()),9)
        clear={(x,y) for y,r in enumerate(site['rows']) for x,c in enumerate(r) if (c in '.ads' or parents.get(site['terrain'][c])=='t_berserk_breach_rock')}-furniture
        q=[(8,23)]
        self.assertIn(q[0],clear)
        for x,y in q:
            for p in [(x-1,y),(x+1,y),(x,y-1),(x,y+1)]:
                if p in clear and p not in q:q.append(p)
        for x,y in [(11,11),(3,14),(2,17),(8,20),(6,19),(3,11),(4,11),(12,12)]:
            self.assertTrue(any(abs(x-a)+abs(y-b)==1 for a,b in q))
        for m in site['place_monster']:self.assertIn((m['x'],m['y']),q)
