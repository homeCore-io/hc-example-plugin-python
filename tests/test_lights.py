from hc_example_python.lights import SCHEMA, Light, apply, lights_from


def test_two_lights_when_the_config_names_none():
    assert lights_from({"homecore": {}}) == (
        [("light_1", "Example light 1"), ("light_2", "Example light 2")],
        [],
    )


def test_the_lights_the_config_names_and_why_one_was_left_out():
    lights, refused = lights_from(
        {"example": {"devices": [{"id": "desk", "name": "Desk"}, {"id": "Bad Id"}, {"id": "desk"}, {"id": "hall"}]}}
    )
    assert lights == [("desk", "Desk"), ("hall", "hall")]
    assert len(refused) == 2
    assert "entry 2" in refused[0]
    assert "repeats the id desk" in refused[1]


def test_an_empty_list_is_no_lights_not_the_two_defaults():
    assert lights_from({"example": {"devices": []}}) == ([], [])


def test_off_reports_zero_and_on_restores_the_last_level():
    light = Light("L")
    assert light.state() == {"on": False, "brightness_pct": 0}
    assert apply(light, {"brightness_pct": 40}) is None
    assert light.state() == {"on": True, "brightness_pct": 40}
    assert apply(light, {"on": False}) is None
    assert light.state() == {"on": False, "brightness_pct": 0}
    assert apply(light, {"on": True}) is None
    assert light.state() == {"on": True, "brightness_pct": 40}


def test_zero_turns_it_off_and_keeps_the_level_and_toggle_flips_it():
    light = Light("L")
    apply(light, {"brightness_pct": 70})
    assert apply(light, {"brightness_pct": 0}) is None
    assert light.state() == {"on": False, "brightness_pct": 0}
    assert apply(light, {"action": "toggle"}) is None
    assert light.state() == {"on": True, "brightness_pct": 70}


def test_a_command_it_cannot_take_is_refused_and_changes_nothing():
    light = Light("L")
    for bad in ({"action": "blink"}, {"color": "red"}, {}, {"on": "yes"},
                {"brightness_pct": 101}, {"brightness_pct": "40"}, {"brightness_pct": True}):
        assert isinstance(apply(light, bad), str), bad
        assert light.state() == {"on": False, "brightness_pct": 0}


def test_every_declared_write_and_action_is_one_the_light_takes():
    light = Light("L")
    for name, attr in SCHEMA["attributes"].items():
        if attr["writable"]:
            assert apply(light, {name: True if attr["kind"] == "bool" else 50}) is None, name
    for action in SCHEMA["actions"]:
        assert apply(light, {"action": action["id"]}) is None, action["id"]
