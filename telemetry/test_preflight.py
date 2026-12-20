from pathlib import Path
import sys
import re
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"backend"))
import main
from sim_preflight import RESTRICTED, screen, touches_zone

BOX = ((0,0),(1,0),(1,1),(0,1))


@pytest.mark.parametrize("a,b,blocked", [
    ((-1,.5),(2,.5),True), ((-1,-1),(0,0),True),
    ((0,.2),(0,.8),True), ((.2,.3),(.4,.7),True),
    ((-1,.1),(.1,-1),False), ((2,0),(2,2),False)])
def test_closed_zone(a,b,blocked):
    assert touches_zone(a,b,BOX) is blocked
    assert touches_zone(b,a,BOX) is blocked


def test_energy_boundary():
    def check(b):
        return screen((0,0),(0,.1),5000,b,41.67,.125,15)
    assert check(45) == {"required_pct":45, "reasons":[]}
    assert check(44.99)["reasons"] == ["INSUFFICIENT_BATTERY"]
    assert check(float("nan"))["reasons"] == ["INVALID_INPUT"]
    assert screen((0,0),(0,.1),5001,45,41.67,.125,15)["required_pct"] == 45.25


def test_fixture_matches_map():
    src=(Path(__file__).resolve().parents[1]/'frontend/src/components/DemoSimulation.js').read_text()
    block=src.split('export const GEOFENCE_RESTRICTED = [')[1].split('];')[0]
    assert tuple((float(x),float(y)) for x,y in re.findall(r'\[([\d.]+), ([\d.]+)\]',block)) == RESTRICTED


def test_server_fleet():
    fleet=list(main.drone_states.values())[:10]
    assert sum("RESTRICTED_ZONE" in d["preflight"]["reasons"] for d in fleet)==7
    for d in fleet:
        if d["preflight"]["reasons"]:
            assert d["state"]=="HOLD" and d["altitude"]==d["speed_mps"]==0
            assert d["target_lat"] is None and d["target_lng"] is None
        else:
            assert d["state"]=="EN_ROUTE" and d["battery"]>=d["preflight"]["required_pct"]
