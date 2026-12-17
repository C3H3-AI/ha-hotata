"""A/B pole lamps and motors must use the DoublePoleControl service (issue #25).

Hotata P5 (firmware V3.1.5, integration v4.2.9) exposes ApoleLightSwitch /
BpoleLightSwitch and ApoleMotorControlMode / BpoleMotorControlMode as
entities, but writing those properties is acked by the cloud (code:200) and
never actuates the device.  The device works through the DoublePoleControl
service:

    Type 0 = A pole motor   (Mode 0=stop, 1=up, 2=down)
    Type 1 = B pole motor   (Mode 0=stop, 1=up, 2=down)
    Type 2 = A pole light   (Mode 0=off, 1=on)
    Type 3 = B pole light   (Mode 0=off, 1=on)
    RunningTime = 0

These tests pin that the pole entities call the service with those arguments
(and keep the direction-inversion translation), while unrelated entities keep
the property-based path.

Run from anywhere:  python3 tests/test_double_pole_control.py
"""
import asyncio
import sys
import types
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent
sys.path.insert(0, str(TESTS_DIR))

import ha_stub  # noqa: E402

PKG = REPO_ROOT / "custom_components"
sys.path.insert(0, str(PKG))
_pkg = types.ModuleType("hotata")
_pkg.__path__ = [str(PKG / "hotata")]
sys.modules.setdefault("hotata", _pkg)

HotataDevice = __import__("hotata.models", fromlist=["HotataDevice"]).HotataDevice
light_mod = __import__("hotata.light", fromlist=["HotataOnOffLight"])
cover_mod = __import__("hotata.cover", fromlist=["HotataRailCover"])


class Results:
    def __init__(self):
        self.passed = 0
        self.failed = []

    def check(self, label, got, want):
        if got == want:
            self.passed += 1
        else:
            self.failed.append(f"{label}: got {got!r}, want {want!r}")

    def report(self, title):
        print(f"\n{title}: {self.passed} passed, {len(self.failed)} failed")
        for line in self.failed:
            print(f"  FAIL {line}")
        return 0 if not self.failed else 1


R = Results()


class FakeApi:
    """Records property writes and service invocations."""

    def __init__(self):
        self.property_calls = []
        self.service_calls = []

    async def async_set_property(self, iot_id, identifier, value):
        self.property_calls.append((iot_id, identifier, value))

    async def async_set_properties(self, iot_id, items):
        for key, value in items.items():
            self.property_calls.append((iot_id, key, value))

    async def async_invoke_service(self, iot_id, identifier, args):
        self.service_calls.append((iot_id, identifier, args))
        return {}


class FakeAccount:
    def __init__(self):
        self.api = FakeApi()
        self.bumped = 0

    def bump_active_window(self):
        self.bumped += 1


class FakeCoordinator:
    def __init__(self, device, inverted=False):
        self.hass = types.SimpleNamespace()
        self.device = device
        self.data = {device.iot_id: device}
        self.account = FakeAccount()
        self.refreshes = 0
        self._runtime = types.SimpleNamespace(invert_direction=inverted)

    def runtime(self, iot_id):
        return self._runtime

    async def async_request_refresh(self):
        self.refreshes += 1


def make_device(properties):
    return HotataDevice(
        iot_id="p5-airer",
        name="晾衣架",
        product_key="PK_P5",
        device_name="p5",
        online=True,
        raw={},
        properties={k: {"value": v} for k, v in properties.items()},
        thing_model={"properties": [{"identifier": k} for k in properties]},
    )


PROPERTIES = {
    "ApoleLightSwitch": 0,
    "BpoleLightSwitch": 0,
    "ApoleMotorControlMode": 0,
    "BpoleMotorControlMode": 0,
    "NightLightSwitch": 0,
    "LightSwitch": 0,
    "MotorControlMode": 0,
}


def make_light(identifier, inverted=False):
    device = make_device(PROPERTIES)
    coordinator = FakeCoordinator(device, inverted)
    entity = light_mod.HotataOnOffLight(coordinator, device, identifier, identifier)
    return coordinator, entity


def make_rail(identifier, inverted=False):
    device = make_device(PROPERTIES)
    coordinator = FakeCoordinator(device, inverted)
    entity = cover_mod.HotataRailCover(coordinator, device, identifier, identifier)
    return coordinator, entity


# ---- lights ----------------------------------------------------------------

def test_a_pole_light_calls_double_pole_control():
    for identifier, pole_type, mode in (
        ("ApoleLightSwitch", 2, 1),
        ("ApoleLightSwitch", 2, 0),
        ("BpoleLightSwitch", 3, 1),
        ("BpoleLightSwitch", 3, 0),
    ):
        coordinator, entity = make_light(identifier)
        api = coordinator.account.api
        if mode == 1:
            asyncio.run(entity.async_turn_on())
        else:
            asyncio.run(entity.async_turn_off())
        R.check(
            f"{identifier} mode {mode} -> DoublePoleControl Type {pole_type}",
            api.service_calls,
            [("p5-airer", "DoublePoleControl",
              {"Type": pole_type, "Mode": mode, "RunningTime": 0})],
        )
        R.check(f"{identifier} calls no property write", api.property_calls, [])


def test_other_lights_keep_property_writes():
    for identifier in ("NightLightSwitch", "LightSwitch"):
        coordinator, entity = make_light(identifier)
        api = coordinator.account.api
        asyncio.run(entity.async_turn_on())
        R.check(
            f"{identifier} on still writes the property",
            api.property_calls,
            [("p5-airer", identifier, 1)],
        )
        R.check(f"{identifier} calls no service", api.service_calls, [])


# ---- rail covers -----------------------------------------------------------

def test_pole_motors_call_double_pole_control():
    for identifier, pole_type in (
        ("ApoleMotorControlMode", 0),
        ("BpoleMotorControlMode", 1),
    ):
        for action in ("open", "close", "stop"):
            coordinator, entity = make_rail(identifier)
            api = coordinator.account.api
            if action == "open":
                asyncio.run(entity.async_open_cover())
            elif action == "close":
                asyncio.run(entity.async_close_cover())
            else:
                asyncio.run(entity.async_stop_cover())
            # Default direction: open sends 下降 (2), close sends 上升 (1).
            expected_mode = {"open": 2, "close": 1, "stop": 0}[action]
            R.check(
                f"{identifier} {action} -> Type {pole_type} Mode {expected_mode}",
                api.service_calls,
                [("p5-airer", "DoublePoleControl",
                  {"Type": pole_type, "Mode": expected_mode,
                   "RunningTime": 0})],
            )
            R.check(f"{identifier} {action} writes no property", api.property_calls, [])


def test_pole_motor_direction_inversion_preserved():
    coordinator, entity = make_rail("ApoleMotorControlMode", inverted=True)
    api = coordinator.account.api
    asyncio.run(entity.async_open_cover())
    R.check(
        "reversed open raises the A rail",
        api.service_calls,
        [("p5-airer", "DoublePoleControl",
          {"Type": 0, "Mode": 1, "RunningTime": 0})],
    )

    coordinator, entity = make_rail("BpoleMotorControlMode", inverted=True)
    api = coordinator.account.api
    asyncio.run(entity.async_close_cover())
    R.check(
        "reversed close lowers the B rail",
        api.service_calls,
        [("p5-airer", "DoublePoleControl",
          {"Type": 1, "Mode": 2, "RunningTime": 0})],
    )


def main():
    test_a_pole_light_calls_double_pole_control()
    test_other_lights_keep_property_writes()
    test_pole_motors_call_double_pole_control()
    test_pole_motor_direction_inversion_preserved()
    return R.report("DoublePoleControl for A/B poles (issue #25)")


if __name__ == "__main__":
    sys.exit(main())
