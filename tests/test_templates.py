import json
from dataclasses import replace

import pytest

from dotlab import api, fonts, layers, protocol, render, spec, templates

ALL = pytest.mark.parametrize("template", templates.TEMPLATES, ids=lambda t: t.key)


def _layers(template):
    return layers.parse(template.label.layers)


def test_keys_and_titles_are_unique_and_groups_are_kept_together():
    assert len({t.key for t in templates.TEMPLATES}) == len({t.title for t in templates.TEMPLATES}) == len(templates.TEMPLATES)
    groups = [t.group for t in templates.TEMPLATES]
    assert groups == sorted(groups, key=groups.index)


@ALL
def test_a_template_is_a_label_as_the_engine_would_write_it(template):
    stored = json.loads(template.label.layers)
    placed = _layers(template)
    assert len(placed) == len(stored) >= 1 and layers.encode(placed) == template.label.layers  # nothing dropped or corrected
    assert spec.has_content(template.label) and template.label.copies == 1 and template.label.density == -1
    for layer in placed:
        assert 0 <= layer.x and 0 <= layer.y and layer.x + layer.w <= spec.W and layer.y + layer.h <= spec.SH, layer
        if layer.t == "text":
            assert fonts.bundled_font(layer.font), layer.font
        assert not layer.path  # a path would point at a file only this computer has


@ALL
def test_the_layers_of_a_template_do_not_run_into_each_other(template):
    """Each layer's ink, drawn alone, keeps clear of the others' (tilted stickers and pictures included)."""
    seen = []
    for layer in _layers(replace(template, label=templates.thumbnail(template.key))):
        ink = render.render(spec.LabelSpec(layers=layers.encode([layer]))).point(lambda v: 255 if v < 255 else 0).getbbox()
        assert ink and ink[3] <= spec.SH, layer
        for name, other in seen:
            apart = ink[2] <= other[0] or other[2] <= ink[0] or ink[3] <= other[1] or other[3] <= ink[1]
            assert apart, (layer.text or layer.name or layer.t, name)
        seen.append((layer.text or layer.name or layer.t, ink))


@ALL
def test_a_template_opens_with_the_layer_to_change_on_top(template):
    placed = _layers(template)
    kinds = [layer.t for layer in placed]
    assert placed[-1].t == ("image" if "image" in kinds else "qr" if "qr" in kinds else "text")


def test_the_wifi_details_are_only_in_the_qr_code():
    """Written out as text too, they could be changed there and leave the code pointing at another network."""
    for layer in _layers(templates.get("wifi")):
        assert layer.t == "qr" or not ("MyNetwork" in layer.text or "password" in layer.text)


@ALL
def test_a_thumbnail_draws_and_only_differs_where_a_picture_goes(template):
    shown = api.template_thumbnail(template.key)
    assert len(api.preview_pixels(shown)) == spec.W * spec.H
    same = api.preview_pixels(shown) == api.preview_pixels(api.label_to_json(template.label))
    assert same != template.wants_picture
    assert protocol.tspl(template.label).startswith(b"SIZE ")


def test_the_sample_picture_comes_back_when_the_temporary_folder_was_emptied():
    import os
    key = next(t.key for t in templates.TEMPLATES if t.wants_picture)
    before = api.preview_pixels(api.template_thumbnail(key))
    os.remove(templates._sample())
    assert api.preview_pixels(api.template_thumbnail(key)) == before


def test_clients_get_every_template_with_its_label():
    told = json.loads(api.options())["templates"]
    assert [t["key"] for t in told] == [t.key for t in templates.TEMPLATES]
    for given, template in zip(told, templates.TEMPLATES):
        assert api.label_from_json(given["label"]) == template.label and given["wants_picture"] == template.wants_picture
