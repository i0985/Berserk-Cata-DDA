"""Audit each shared OMT border without detours through third sectors."""
import json
import unittest
from pathlib import Path
from itertools import groupby

ROOT = Path(__file__).resolve().parents[1] / 'mods/Berserk'
def load(path):
    return json.loads((ROOT / (path+'.json')).read_text())

def main_component(cells):
    groups=[]
    while cells:
        q=[cells.pop()]
        for x,y in q:
            for n in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                if n in cells:
                    q.append(n)
                    cells.remove(n)
        groups.append(set(q))
    return max(groups,key=len)

def audit(field):
    data={o['om_terrain'][0]:o['object'] for o in load('mapgen/'+field) if 'om_terrain' in o}
    tiles=next(o['overmaps'] for o in load('overmap/'+field) if o['type']=='overmap_special')
    rooms={}
    for t in tiles:
        obj=data[t['overmap']]
        blocked={(f['x'],f['y']) for f in obj.get('place_furniture',[]) if f['furn'].endswith(('heap_high','bone_spur','cart_wreck','shield_barricade','shortcut_block'))}
        free={(x,y) for y,row in enumerate(obj['rows']) for x,c in enumerate(row) if c not in '#%&@pBDPC' and (x,y) not in blocked}
        rooms[tuple(t['point'])]=main_component(free)
    for (x,y,z),src in rooms.items():
        for dx,dy in [(1,0),(0,1)]:
            dest=rooms.get((x+dx,y+dy,z))
            if not dest:continue
            lanes=[all((dx*(23-j)+dy*i,dy*(23-j)+dx*i) in src and (dx*j+dy*i,dy*j+dx*i) in dest for j in range(2)) for i in range(24)]
            yield (x,y,'E' if dx else 'S'),[list(col for col,_ in g) for k,g in groupby(enumerate(lanes),key=lambda p:p[1]) if k]

class Borders(unittest.TestCase):
    def test_connections(self):
        for field in ('eclipse_expanded','apostol_eclipse'):
            borders=dict(audit(field))
            self.assertEqual(len(borders),17)
            for edge,lanes in borders.items():
                with self.subTest(field=field,edge=edge):
                    self.assertTrue(any(len(run)>=2 for run in lanes),lanes)

    def test_wall_glow(self):
        palette={o['id']:o for o in load('mapgen/eclipse_palettes')}
        wall=palette['t_berserk_eclipse_ridge']
        self.assertEqual(wall['copy-from'],'t_concrete_wall_flesh')
        self.assertGreater(wall['light_emitted'],palette['t_berserk_eclipse_open_flesh']['light_emitted'])
        self.assertLess(wall['light_emitted'],palette['t_berserk_eclipse_dim_vein']['light_emitted'])
        for suffix in ('body_boundary','face_boundary','godhand_presence'):
            self.assertEqual(palette['t_berserk_eclipse_'+suffix]['copy-from'],wall['id'])

    def test_supply_and_torn_routes(self):
        for field in ('eclipse_expanded','apostol_eclipse'):
            for entry in load('mapgen/'+field):
                sector=entry.get('om_terrain',[''])[0].split('_')[-1]
                if sector not in ('cache','torn'):continue
                obj=entry['object']
                occupied={(o['x'],o['y']) for o in obj['place_furniture']}
                cells={(x,y) for y,row in enumerate(obj['rows']) for x,c in enumerate(row)
                       if c not in '#%&@pBDPC' and (x,y) not in occupied}
                reachable=main_component(cells)
                targets={'cache':[(0,12),(17,10),(16,11),(17,11),(17,23)],
                         'torn':[(11,0),(23,9),(10,17),(14,23)]}[sector]
                with self.subTest(field=field,sector=sector):
                    self.assertTrue(set(targets)<=reachable,set(targets)-reachable)
                    for o in obj.get('place_monster',[]):
                        self.assertIn((o['x'],o['y']),reachable)

    def test_crossroads_feast(self):
        for field in ('eclipse_expanded','apostol_eclipse'):
            for entry in load('mapgen/'+field):
                sector=entry.get('om_terrain',[''])[0].split('_')[-1]
                if sector not in ('crossroads','feast'):continue
                obj=entry['object']
                occupied={(o['x'],o['y']) for o in obj.get('place_furniture',[])}
                free={(x,y) for y,row in enumerate(obj['rows']) for x,c in enumerate(row)
                      if c not in '#%&@pBDPC' and (x,y) not in occupied}
                reached=main_component(free)
                points={'crossroads':[(10,0),(0,9),(9,23),(23,11)],
                        'feast':[(17,0),(0,11),(14,23),(11,11),(13,17),(7,21),
                                 (12,13),(13,13),(14,13)]}[sector]
                points.extend((o['x'],o['y']) for o in obj['place_monster'])
                with self.subTest(field=field,sector=sector):
                    self.assertFalse(set(points)-reached,set(points)-reached)

    def test_hunt_ravine_shortcut(self):
        for field in ('eclipse_expanded','apostol_eclipse'):
            sections={o['om_terrain'][0].split('_')[-1]:o['object'] for o in load('mapgen/'+field) if 'om_terrain' in o}
            free=set()
            for dx,name in [(0,'hunt'),(24,'ravine')]:
                obj=sections[name]
                decor={(o['x'],o['y']) for o in obj['place_furniture']}
                free.update((x+dx,y) for y,row in enumerate(obj['rows']) for x,c in enumerate(row)
                            if c not in '#%&pBDPC' and (x,y) not in decor)
            for y in (3,4,5):
                self.assertTrue(all((x,y) in free for x in range(20,29)))
            def distances(start):
                dist={start:0}
                queue=[start]
                for x,y in queue:
                    for p in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                        if p in free and p not in dist:
                            queue.append(p)
                            dist[p]=dist[x,y]+1
                return dist
            a=sections['ravine']['rows']
            self.assertEqual(a[13][15:17],'OB')
            start,end=(39,13),(41,13)
            closed=distances(start)
            self.assertTrue({(15,0),(14,9),(14,10),(12,23),(33,0),(36,23),(47,13),end}<=closed.keys())
            self.assertNotIn((40,13),free)
            free.add((40,13))
            self.assertEqual(distances(start)[end],2)
            self.assertGreater(closed[end],2)

    def test_approach_and_laststand(self):
        for field in ('eclipse_expanded','apostol_eclipse'):
            for entry in load('mapgen/'+field):
                name=entry.get('om_terrain',[''])[0].split('_')[-1]
                if name not in ('approach','laststand'):continue
                obj=entry['object']
                decor={(o['x'],o['y']) for o in obj['place_furniture']}
                walk=main_component({(x,y) for y,r in enumerate(obj['rows']) for x,c in enumerate(r)
                                     if c not in '#%&pBDPC' and (x,y) not in decor})
                goals={'approach':[(14,0),(0,13),(11,23),(17,8)],
                       'laststand':[(12,0),(23,16),(11,12),(11,11)]}[name]
                goals.extend((o['x'],o['y']) for o in obj['place_monster'])
                with self.subTest(field=field,name=name):
                    self.assertTrue(set(goals)<=walk,set(goals)-walk)
                    for o in obj.get('place_loot',[])+obj.get('place_item',[]):
                        self.assertTrue(any(abs(x-o['x'])+abs(y-o['y'])==1 for x,y in walk))

    def test_arrival_to_finale(self):
        for field in ('eclipse_expanded','apostol_eclipse'):
            data={o['om_terrain'][0]:o['object'] for o in load('mapgen/'+field) if 'om_terrain' in o}
            tiles=next(o['overmaps'] for o in load('overmap/'+field) if o['type']=='overmap_special')
            free=set()
            goals={}
            for tile in tiles:
                sx,sy,z=tile['point']
                obj=data[tile['overmap']]
                occupied={(o['x'],o['y']) for o in obj.get('place_furniture',[])}
                for y,row in enumerate(obj['rows']):
                    for x,c in enumerate(row):
                        p=(sx*24+x,sy*24+y)
                        if c in 'SW!R':goals[c]=p
                        if c not in '#%&pBDPC@ENQZ' and (x,y) not in occupied:
                            free.add(p)
            self.assertEqual(set(goals),set('SW!R'))
            todo=[goals['S']]
            visited=set(todo)
            for x,y in todo:
                for q in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                    if q in free and q not in visited:
                        todo.append(q)
                        visited.add(q)
            self.assertTrue(set(goals.values())<=visited,field)
            self.assertEqual(len({(x//24,y//24) for x,y in visited}),12)
            self.assertIn((48+15,72+17),visited)
            self.assertIn((24+6,72+5),visited)
