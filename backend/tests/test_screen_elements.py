import pytest

from mcps import devices as tools
from services import screen_elements
from services.devices import DeviceError

DUMP = (
    b"<?xml version='1.0' encoding='UTF-8' standalone='yes' ?><hierarchy rotation=\"0\">"
    b'<node text="" resource-id="" class="android.widget.FrameLayout" content-desc="" clickable="false" enabled="true" bounds="[0,0][1080,2340]">'
    b'<node text="" resource-id="com.example:id/save" class="android.widget.Button" content-desc="Save" clickable="true" enabled="true" bounds="[100,200][300,300]">'
    b'<node text="Keep it" resource-id="" class="android.widget.TextView" content-desc="" clickable="false" enabled="true" bounds="[120,220][280,280]" />'
    b"</node>"
    b'<node text="" resource-id="" class="android.view.View" content-desc="" clickable="false" enabled="true" bounds="[0,400][1080,500]" />'
    b'<node text="Wi-Fi" resource-id="" class="android.widget.Switch" content-desc="" checkable="true" checked="true" clickable="true" enabled="false" bounds="[0,600][1080,700]" />'
    b'<node text="Hidden" resource-id="" class="android.widget.TextView" content-desc="" clickable="false" enabled="true" bounds="[0,0][0,0]" />'
    b"</node></hierarchy>UI hierchary dumped to: /dev/tty"
)


def test_a_dump_keeps_what_a_person_sees_or_touches():
    found = screen_elements._android(DUMP)
    assert [(element.kind, element.text, element.desc, element.short_id, element.depth) for element in found] == [
        ("Button", "", "Save", "save", 0),
        ("TextView", "Keep it", "", "", 1),
        ("Switch", "Wi-Fi", "", "", 0),
    ]
    assert found[0].centre == (200, 250)
    assert found[2].states == ("checked", "clickable", "disabled")


def test_a_dump_without_a_screen_says_what_uiautomator_said():
    with pytest.raises(DeviceError) as failed:
        screen_elements._android(b"Killed\n")
    assert failed.value.detail == "Killed"


def test_a_target_takes_the_exact_name_first():
    found = screen_elements._android(DUMP)
    assert [element.text for element in screen_elements.matching(found, "keep it")] == ["Keep it"]
    assert [element.short_id for element in screen_elements.matching(found, "SAVE")] == ["save"]
    assert [element.text for element in screen_elements.matching(found, "wi")] == ["Wi-Fi"]
    assert screen_elements.matching(found, "nothing") == []


def test_the_text_claude_reads_is_one_line_per_element():
    lines = tools._ui_text(screen_elements._android(DUMP)).splitlines()
    assert lines == [
        'Button desc="Save" id=save at 200,250 200x100 clickable',
        '  TextView "Keep it" at 200,250 160x60',
        'Switch "Wi-Fi" at 540,650 1080x100 checked clickable disabled',
    ]
    assert tools._ui_text(screen_elements._android(DUMP), "wi-fi") == lines[2]
    assert "touch one by its x and y" in tools._answering("a", screen_elements._android(DUMP)[:2])


def test_an_iphone_source_is_read_in_pixels():
    source = {
        "type": "Application",
        "rect": {"x": 0, "y": 0, "width": 390, "height": 844},
        "children": [
            {"type": "Button", "label": "Done", "name": "done", "isEnabled": "1", "rect": {"x": 10, "y": 20, "width": 50, "height": 30}},
            {"type": "TextField", "label": "Name", "value": "Ana", "rect": {"x": 0, "y": 100, "width": 200, "height": 40}, "isEnabled": "0"},
            {"type": "Other", "rect": {"x": 0, "y": 0, "width": 390, "height": 844}},
            {"type": "StaticText", "label": "Gone", "value": "Gone", "rect": {"x": 0, "y": 900, "width": 50, "height": 20}, "isVisible": "0"},
        ],
    }
    found = screen_elements._iphone(source, 3.0)
    assert [(element.kind, element.text, element.desc, element.id) for element in found] == [
        ("Button", "Done", "", "done"),
        ("TextField", "Ana", "Name", ""),
    ]
    assert found[0].centre == (105, 105)
    assert found[1].states == ("disabled",)


@pytest.mark.parametrize(("fields", "line"), [
    ({"type": "Switch", "value": "1", "traits": "Button, Toggle"}, 'Switch "Wi-Fi" at 50,25 100x50 checked'),
    ({"type": "Switch", "value": "0", "traits": "Button, Toggle"}, 'Switch "Wi-Fi" at 50,25 100x50'),
    ({"type": "Button", "value": "1", "traits": "Button, Selected"}, 'Button "Wi-Fi" at 50,25 100x50 selected'),
    ({"type": "Cell", "value": "Home", "traits": "Selected"}, 'Cell "Home" desc="Wi-Fi" at 50,25 100x50 selected'),
    ({"type": "SearchField", "value": "Wi-Fi", "isFocused": "1"}, 'SearchField "Wi-Fi" at 50,25 100x50 focused'),
])
def test_an_iphone_says_what_is_on_as_a_state(fields, line):
    node = {"label": "Wi-Fi", "name": "Wi-Fi", "rect": {"x": 0, "y": 0, "width": 100, "height": 50}, "isEnabled": "1", "isVisible": "1", **fields}
    assert tools._ui_text(screen_elements._iphone(node, 1.0)) == line
